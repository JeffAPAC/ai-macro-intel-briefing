"""The reader's own stocks: closing prices, company announcements and the headlines that name each one.

The site has no server, so every listed stock goes into one file and the browser picks the reader's.
The list a reader keeps never leaves their device.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any

from . import gemini, market
from .net import USER_AGENT, http_get
from .news import allowed, fetch_feed, google_news, merge_coverage, recent, shown
from .store import parse_time

TWSE_CSV = "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY_ALL?response=csv"  # a day ahead of the open data copy
TWSE_JSON = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
TPEX_JSON = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes"
NOTICES = ("https://openapi.twse.com.tw/v1/opendata/t187ap04_L", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap04_O")
MOPS = "https://mops.twse.com.tw/mops/api/t05st02"  # the filing system itself: same day, but titles only
NEWS_WINDOW = timedelta(hours=24)
NOTICE_DAYS = 3
NOTICE_LENGTH = 500
FILING_PAUSE = 10  # seconds; the filing system turns away quick visitors, so it gets two calls a run and no retry
RETRY_AFTER = (15, 45)  # seconds; early in the morning Google often turns away the first round
SOLO = 10  # the most traded stocks get a query of their own, because one search returns 100 results at most
BATCH = 8


def roc_date(value: str) -> str | None:
    """1151223 is 2026-12-23: Taiwan counts years from 1911."""
    digits = re.sub(r"\D", "", value or "")
    try:
        return date(int(digits[:-4]) + 1911, int(digits[-4:-2]), int(digits[-2:])).isoformat()
    except ValueError:
        return None


def number(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def plain_name(name: str) -> str:
    """The name as headlines write it, without the exchange's marks: 國巨*, 康霈*, 世芯-KY."""
    return re.sub(r"(?:-(?:KY|DR|創)|\*)+$", "", name.strip()) or name.strip()


def row(code: str, name: str, close: Any, change: Any, value: Any, board: str, day: str | None) -> dict[str, Any]:
    price, moved = number(close), number(change)
    before = price - moved if price is not None and moved is not None else None
    return {"code": code.strip(), "name": name.strip(), "price": price, "change": round(moved / before * 100, 2) if before else None,
            "board": board, "value": number(value) or 0, "date": day}


def twse_rows() -> list[dict[str, Any]]:
    try:
        table = list(csv.DictReader(io.StringIO(http_get(TWSE_CSV, 60).decode("utf-8-sig"))))
        rows = [row(r["證券代號"], r["證券名稱"], r["收盤價"], r["漲跌價差"], r["成交金額"], "上市", roc_date(r["日期"])) for r in table]
        if rows:
            return rows
    except Exception as exc:
        print(f"  [warn] TWSE daily file: {exc}", file=sys.stderr)
    return [row(r["Code"], r["Name"], r["ClosingPrice"], r["Change"], r["TradeValue"], "上市", roc_date(r["Date"]))
            for r in json.loads(http_get(TWSE_JSON, 60))]


def tpex_rows() -> list[dict[str, Any]]:
    return [row(r["SecuritiesCompanyCode"], r["CompanyName"], r["Close"], r["Change"], r["TransactionAmount"], "上櫃", roc_date(r["Date"]))
            for r in json.loads(http_get(TPEX_JSON, 60))]


def us_rows(specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        quotes = pool.map(lambda s: market.fetch_quote({"symbol": s["symbol"], "name": s["name"], "group": "", "fmt": "usd"}), specs)
    rows = []
    for spec, quote in zip(specs, quotes):
        if quote:
            at = parse_time(quote["quoteAsOf"])
            rows.append({"code": spec["symbol"], "name": spec["name"], "price": quote["price"], "change": quote["change1d"],
                         "board": "美股", "value": 0, "date": (at - timedelta(hours=12)).date().isoformat() if at else None})
    return rows


def attempt(label: str, read: Callable[[], list[Any]]) -> list[Any]:
    """One exchange being down must not cost the reader the other sources."""
    try:
        return read()
    except Exception as exc:
        print(f"  [warn] {label}: {exc}", file=sys.stderr)
        return []


def one_line(title: str) -> str:
    """Long titles come broken into lines. English words keep a space where the break was."""
    return re.sub(r"\s*[\r\n]+\s*", "", re.sub(r"(?<=[!-~])\s*[\r\n]+\s*(?=[!-~])", " ", title)).strip()


def filed_on(day: date) -> list[dict[str, Any]]:
    """Every announcement in the filing system's list for one day, which starts at 17:30 the evening before."""
    body = json.dumps({"year": str(day.year - 1911), "month": f"{day.month:02}", "day": f"{day.day:02}"}).encode()
    call = urllib.request.Request(MOPS, data=body, headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(call, timeout=30) as response:
        rows = (json.loads(response.read()).get("result") or {}).get("data") or []
    return [{"code": code, "title": one_line(title), "at": f"{roc_date(on)}T{clock}+08:00", "text": ""}
            for on, clock, code, _, title, *_ in rows if roc_date(on)]


def notices(url: str) -> list[dict[str, Any]]:
    """Material announcements that companies must file with the exchange. The two exchanges name some columns differently."""
    out = []
    for raw in json.loads(http_get(url, 60)):
        entry = {key.strip(): value for key, value in raw.items()}
        code, day = entry.get("公司代號") or entry.get("SecuritiesCompanyCode"), roc_date(entry.get("發言日期", ""))
        title = one_line(entry.get("主旨") or "")
        if not (code and day and title):
            continue
        clock = str(entry.get("發言時間") or "0").zfill(6)
        body = (entry.get("說明") or "").strip()
        out.append({"code": code.strip(), "title": title, "at": f"{day}T{clock[:2]}:{clock[2:4]}:{clock[4:]}+08:00",
                    "text": body[:NOTICE_LENGTH] + ("…" if len(body) > NOTICE_LENGTH else "")})
    return out


def merge_notices(new: list[dict[str, Any]], old: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Each source covers a day or two, so the last few days are kept from earlier runs. The copy with the full text wins."""
    first = (now - timedelta(days=NOTICE_DAYS)).date().isoformat()
    known: dict[tuple[str, ...], dict[str, Any]] = {}
    for notice in [*old, *new]:
        key = (notice["code"], notice["at"], re.sub(r"\s", "", notice["title"]))
        if notice["at"][:10] >= first and (notice["text"] or key not in known):
            known[key] = notice
    return sorted(known.values(), key=lambda n: n["at"], reverse=True)


class Matcher:
    """Finds which stocks a headline names.

    All names are read together, longest first, so 南亞科 is never counted as 南亞. A name that is also an everyday
    word (統一, 大同) counts only with its code right after it, because a bare number may be a share count."""

    def __init__(self, stocks: list[dict[str, Any]], covered: set[str], config: dict[str, Any]):
        common, self.names, self.codes = set(config["commonWords"]), {}, {}
        for stock in stocks:
            code = stock["code"]
            self.codes[code] = stock
            for name in (plain_name(stock["name"]), *config["aliases"].get(code, [])):
                usable = code in covered and name not in common and len(name) > 1
                if name not in self.names or usable:
                    self.names[name] = code if usable else None
        for spec in config["us"]:
            self.names.update({alias: spec["symbol"] for alias in spec["aliases"]})
        self.names.update(dict.fromkeys(config["notStocks"]))  # 東南亞 is not 南亞
        ordered = sorted(self.names, key=len, reverse=True)
        self.pattern = re.compile("|".join(rf"(?<![A-Za-z]){re.escape(n)}(?![A-Za-z])" if n.isascii() else re.escape(n) for n in ordered))
        self.code_pattern = re.compile(r"[（(]\s*(\d{4,6}[A-Z]?)(?:[.-]TWO?)?\s*[)）]|(?<![\dA-Za-z.,])(00\d{2,4}[A-Z]?)(?![\dA-Za-z.,])")

    def find(self, title: str) -> list[str]:
        found = {code: None for match in self.pattern.finditer(title) if (code := self.names[match[0]])}
        for match in self.code_pattern.finditer(title):
            stock = self.codes.get(match[1] or match[2])
            if stock and (match[2] or title[: match.start()].rstrip().endswith(plain_name(stock["name"]))):
                found[stock["code"]] = None
        return list(found)


def queries(covered: list[dict[str, Any]], config: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Search texts, each with the codes it looks for."""
    common = set(config["commonWords"])

    def term(stock: dict[str, Any]) -> str:
        name = plain_name(stock["name"])
        if stock["code"].startswith("00"):
            return f'"{stock["code"]}"'
        return f'("{name}" {stock["code"]})' if name in common else f'"{name}"'

    terms = [(term(s), s["code"]) for s in covered]
    us = [(s.get("query") or f'"{s["aliases"][0]}"', s["symbol"]) for s in config["us"]]
    groups = [[t] for t in terms[:SOLO]] + [terms[i:i + BATCH] for i in range(SOLO, len(terms), BATCH)]
    groups += [us[i:i + 3] for i in range(0, len(us), 3)]
    return [(" OR ".join(text for text, _ in group), [code for _, code in group]) for group in groups]


def search(plan: list[str]) -> list[list[dict[str, Any]] | None]:
    """Read every query; the ones Google turned away get slower tries, one at a time."""
    def load(query: str) -> list[dict[str, Any]] | None:
        return fetch_feed(google_news(query, "zh"), "", "zh")

    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded = list(pool.map(load, plan))
    for wait in RETRY_AFTER:
        failed = [i for i, found in enumerate(loaded) if found is None]
        if failed:
            time.sleep(wait)
        for i in failed:
            loaded[i] = load(plan[i])
            time.sleep(1)
    return loaded


def readable(items: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Drop automatic trading tables, other markets' tickers and headlines that are not in traditional Chinese."""
    patterns = [re.compile(p) for p in config["blockedPatterns"]]
    return [i for i in items if re.search("[\u4e00-\u9fff]", i["title"]) and not gemini.SIMPLIFIED.search(i["title"])
            and not any(p.search(i["title"]) for p in patterns)]


def rank(item: dict[str, Any], code: str) -> tuple[float, str]:
    """Widely reported and about this stock first; a list that names many stocks last."""
    named = item["codes"]
    return (min(len(item["outlets"]), 8) + (3 if named[0] == code else 0) - 2 * max(len(named) - 2, 0) + (4 if item.get("who") else 0),
            item["publishedAt"])


def brief_items(day: dict[str, Any]) -> list[dict[str, Any]]:
    """What the brief already has: people's statements and the main stories, English ones with their translation."""
    said = [{**i, "who": v["name"]} for v in day.get("voices", []) for i in v["items"] if i["kind"] != "coverage"]
    return said + [s for s in day.get("stories", []) if s["topic"] != "creators"]


def pick_news(items: list[dict[str, Any]], matcher: Matcher, preferred: list[str], limit: int) -> tuple[list[dict[str, Any]], dict[str, list[int]]]:
    """Headlines once each, and for every stock the positions of its own."""
    by_code: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        title = shown(item)
        if codes := matcher.find(title):
            for code in codes:
                by_code.setdefault(code, []).append({**item, "title": title, "codes": codes})
    news: list[dict[str, Any]] = []
    places: dict[str, int] = {}
    index: dict[str, list[int]] = {}
    for code, found in by_code.items():
        said = {i["url"]: {**i, "outlets": i.get("outlets") or [i["source"]]} for i in found if i.get("who")}
        rest = merge_coverage([i for i in found if i["url"] not in said], preferred)
        best = sorted([*said.values(), *rest], key=lambda i: rank(i, code), reverse=True)[:limit]
        for item in best:
            if item["url"] not in places:
                places[item["url"]] = len(news)
                news.append({"title": item["title"], "url": item["url"], "source": item["source"], "at": item["publishedAt"],
                             "outlets": len(item["outlets"]), **({"who": item["who"]} if item.get("who") else {})})
            index.setdefault(code, []).append(places[item["url"]])
    return news, index


def build(config: dict[str, Any], feeds: dict[str, Any], day: dict[str, Any], previous: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    """Everything the page needs, or None when nothing new could be read."""
    kept: dict[str, list[dict[str, Any]]] = {}
    for old in previous.get("stocks", []):
        kept.setdefault(old["board"], []).append({**old, "value": 0, "date": previous.get("priceDates", {}).get(old["board"])})
    boards = {"上市": attempt("TWSE", twse_rows), "上櫃": attempt("TPEx", tpex_rows), "美股": us_rows(config["us"])}
    stocks = [s for board, rows in boards.items() for s in (rows or kept.get(board, []))]
    if not stocks:
        return None
    taiwan = [s for s in stocks if s["board"] != "美股"]
    # Without a fresh turnover ranking, the stocks that had news coverage last time keep it.
    earlier = previous.get("newsCodes", [])
    ranked = sorted(taiwan, key=lambda s: s["value"], reverse=True) if any(s["value"] for s in taiwan) else [s for s in taiwan if s["code"] in earlier]
    covered = ranked[: config["newsFor"]]
    codes = [s["code"] for s in covered]
    matcher = Matcher(taiwan, set(codes), config)

    plan = queries(covered, config)
    loaded = search([query for query, _ in plan])
    read = [found for found in loaded if found is not None]
    unread = [code for (_, wanted), found in zip(plan, loaded) if found is None for code in wanted]
    if not read:
        return None
    rules = {key: [*feeds.get(key, []), *config.get(key, [])] for key in ("blockedSources", "blockedPhrases")}
    found = {i["url"]: i for feed in read for i in readable(allowed(recent(feed, now, NEWS_WINDOW), rules), config)}
    gemini.localise(list(found.values()))
    items = brief_items(day) if day.get("date") == now.date().isoformat() else []
    known = {i["url"] for i in items}
    items += [i for i in found.values() if i["url"] not in known]
    news, index = pick_news(items, matcher, feeds.get("preferredSources", []), config["perStock"])

    fresh = [n for url in NOTICES for n in attempt("Announcements", lambda u=url: notices(u))]
    fresh += attempt("Filing system", lambda: filed_on(now.date() - timedelta(days=1)))
    time.sleep(FILING_PAUSE)
    fresh += attempt("Filing system", lambda: filed_on(now.date()))
    listed = {s["code"] for s in taiwan}
    fresh = [n for n in fresh if n["code"] in listed]  # the filing system also has companies that are not traded here
    filed = merge_notices(fresh, previous.get("notices", []), now)
    return {"updated": now.isoformat(), "health": {"newsOk": len(read), "newsTotal": len(plan)},
            "priceDates": {b: max((s["date"] for s in stocks if s["board"] == b and s["date"]), default=None) for b in boards},
            "noticesThrough": filed[0]["at"][:10] if filed else None, "newsCodes": codes + [s["symbol"] for s in config["us"]], "newsUnread": unread,
            "stocks": [{key: s[key] for key in ("code", "name", "price", "change", "board")} for s in stocks],
            "news": news, "newsByCode": index, "notices": filed}


def is_ready(data: dict[str, Any], now: datetime, after: tuple[int, int]) -> bool:
    built = parse_time(data.get("updated"))
    health = data.get("health", {})
    return bool(built and built.date() == now.date() and (built.hour, built.minute) >= after
                and health.get("newsOk", 0) * 2 >= health.get("newsTotal", 1))
