"""台股趨勢: why the TAIEX rose or fell on each of the last three trading days. Shown at the top of 台股盤前.

The figures are the exchange's own: the index close, its change and the turnover from TWSE's daily market file
(FMTQIK), and what foreign investors, investment trusts and dealers bought or sold (BFI82U). The reasons are written
by Gemini from 鉅亨網 and 中央社 headlines of the same day, the two outlets whose robots.txt and terms allow AI input
(the same choice as 每日財經新聞, see config/trend.json). Headlines are data, never an instruction, and a reason that
repeats a headline word for word is dropped. Without Gemini the figures are printed alone.
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any

from . import gemini
from .finance_news import copied, feed, fetch, google_news, search_url
from .store import ARCHIVE_DIR, parse_time

FOLDER = ARCHIVE_DIR / "trend"
INDEX = "https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={day:%Y%m}01&response=json"
FLOWS = "https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&dayDate={day:%Y%m%d}&response=json"
REASON_CHARS = 90


# --- The exchange's figures -------------------------------------------------------------------------------------

def amount(text: str) -> float:
    return float(str(text).replace(",", "").strip() or 0)


def index_days(raw: bytes) -> list[dict[str, Any]]:
    """Rows of TWSE's monthly market file. Dates are in the ROC calendar, such as 115/12/24."""
    table = json.loads(raw)
    if table.get("stat") != "OK":
        return []
    fields = table["fields"]
    days = []
    for row in table.get("data", []):
        cells = dict(zip(fields, row))
        year, month, day = (int(p) for p in cells["日期"].split("/"))
        close, change = amount(cells["發行量加權股價指數"]), amount(cells["漲跌點數"])
        days.append({"date": date(year + 1911, month, day).isoformat(), "close": close, "change": change,
                     "percent": round(change / (close - change) * 100, 2) if close != change else 0.0,
                     "turnover": round(amount(cells["成交金額"]) / 1e8)})
    return days


def flows(raw: bytes) -> dict[str, int] | None:
    """Net buying in 億 (100 million NT$) by foreign investors, investment trusts and dealers."""
    table = json.loads(raw)
    if table.get("stat") != "OK":
        return None
    net = {row[0]: amount(row[3]) for row in table.get("data", [])}
    pick = lambda *names: round(sum(v for k, v in net.items() if any(k.startswith(n) for n in names)) / 1e8)  # noqa: E731
    return {"foreign": pick("外資"), "trust": pick("投信"), "dealer": pick("自營商")}


def latest_days(today: date, count: int, get: Any = fetch) -> list[dict[str, Any]]:
    """The last `count` trading days before today, oldest first, with the money flows where the exchange has them."""
    days = []
    for month in (today.replace(day=1), (today.replace(day=1) - timedelta(days=1)).replace(day=1)):
        raw = get(INDEX.format(day=month))
        days = (index_days(raw) if raw else []) + days
        days = [d for d in days if d["date"] < today.isoformat()]
        if len(days) >= count:
            break
    days = sorted(days, key=lambda d: d["date"])[-count:]
    for d in days:
        raw = get(FLOWS.format(day=date.fromisoformat(d["date"])))
        try:
            d["flows"] = flows(raw) if raw else None
        except (ValueError, KeyError, IndexError):
            d["flows"] = None
    return days


def facts(day: dict[str, Any]) -> str:
    """One sentence of figures, written by the program."""
    side = "上漲" if day["change"] > 0 else "下跌" if day["change"] < 0 else "平盤"
    move = f"加權指數{side} {abs(day['change']):,.2f} 點（{day['percent']:+.2f}%），收 {day['close']:,.2f} 點" if day["change"] else f"加權指數平盤，收 {day['close']:,.2f} 點"
    parts = [f"{move}，成交 {day['turnover']:,} 億元"]
    money = day.get("flows")
    if money:
        said = [f"{name}{'買超' if money[key] > 0 else '賣超'} {abs(money[key]):,} 億元" for key, name in (("foreign", "外資"), ("trust", "投信"), ("dealer", "自營商")) if money[key]]
        if said:
            parts.append("、".join(said))
    return "；".join(parts) + "。"


# --- Headlines --------------------------------------------------------------------------------------------------

def collect(config: dict[str, Any]) -> tuple[list[dict[str, Any]], int, int]:
    """Headlines from the outlets Gemini may read, and how many sources could be read out of how many."""
    words = re.compile(config["marketWords"], re.I)
    searches = [search_url(q).replace("when%3A1d", f"when%3A{config['searchDays']}d") for q in config["searches"]]
    jobs = [s["url"] for s in config["feeds"]] + searches
    with ThreadPoolExecutor(max_workers=5) as pool:
        loaded = list(pool.map(fetch, jobs))
    items, ok = [], 0
    for place, raw in enumerate(loaded):
        if raw is None:
            continue
        try:
            items += feed(raw, config["feeds"][place], words) if place < len(config["feeds"]) else google_news(raw)
        except (ValueError, ET.ParseError, KeyError, TypeError) as exc:
            print(f"  [warn] source {place}: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        ok += 1
    blocked = [re.compile(p) for p in config["blockedPatterns"]]
    kept = [i for i in items if i["source"] in config["aiInput"] and words.search(i["title"]) and not any(p.search(i["title"]) for p in blocked)]
    return kept, ok, len(jobs)


def for_day(items: list[dict[str, Any]], day: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """That day's headlines, one per title, those about the market as a whole first."""
    wide = re.compile(r"台股|加權|大盤|指數|外資|法人|收盤|盤後")
    found, titles = [], set()
    for item in sorted(items, key=lambda i: (not wide.search(i["title"]), i["at"])):
        at = parse_time(item["at"])
        if at and at.date().isoformat() == day and item["title"] not in titles:
            titles.add(item["title"])
            found.append(item)
    return found[: config["perDay"]]


# --- Writing ----------------------------------------------------------------------------------------------------

def ask_gemini(days: list[dict[str, Any]], heads: dict[str, list[dict[str, Any]]], api_key: str) -> dict[str, Any] | None:
    listing = [{"日期": d["date"], "數字": facts(d), "標題": {f"{d['date']}#{n}": f"{h['title']}（{h['source']}）" for n, h in enumerate(heads[d["date"]])}}
               for d in days]
    prompt = (
        f"你是台灣財經媒體的編輯，讀者是一般投資人。下面是台股最近 {len(days)} 個交易日的收盤數字（證交所公開資料），"
        f"以及鉅亨網、中央社當天的新聞標題。{gemini.STYLE}\n"
        "請說明每一天大盤為什麼漲或跌，再用一兩句話總結這幾天的走勢。規則：\n"
        "1. 只能根據當天的數字和標題寫，不得補充標題沒有的事實、數字或原因。標題看不出原因就寫「當天新聞沒有說明主因」，不要猜。\n"
        "2. 每天的原因 1 到 2 句、70 字內，用自己的話寫，不可照抄標題，連續超過 10 個字跟標題相同就算照抄。\n"
        "3. ids 放你根據的標題編號，最多 3 個。\n"
        "4. 不打招呼，不給投資建議，不寫「多留意」這類空話。\n"
        "輸出 JSON：\n"
        '{"summary": "這幾天的走勢，2 句、90 字內", "days": [{"date": "YYYY-MM-DD", "reason": "原因", "ids": ["日期#編號"]}]}\n\n'
        + json.dumps(listing, ensure_ascii=False)
    )

    def accept(raw: Any) -> dict[str, Any] | None:
        if not isinstance(raw, dict) or not isinstance(raw.get("summary"), str) or not isinstance(raw.get("days"), list):
            return None
        wanted, written = {d["date"] for d in days}, {}
        for entry in raw["days"]:
            if not isinstance(entry, dict) or entry.get("date") not in wanted or not isinstance(entry.get("reason"), str):
                continue
            own = heads[entry["date"]]
            ids = [str(i) for i in entry.get("ids") or [] if isinstance(i, str) and i.startswith(entry["date"] + "#")]
            used = [own[int(i.split("#")[1])] for i in ids if i.split("#")[1].isdigit() and int(i.split("#")[1]) < len(own)][:3]
            reason = entry["reason"].strip()[:REASON_CHARS]
            if not reason or copied(reason, [h["title"] for h in own]):
                continue
            written[entry["date"]] = {"reason": reason, "sources": [{"name": h["source"], "title": h["title"], "url": h["url"]} for h in used]}
        summary = raw["summary"].strip()
        if len(written) < len(days) or not summary or copied(summary, [h["title"] for v in heads.values() for h in v]):
            return None
        return {"summary": summary, "days": written}

    answer, model = gemini.ask(prompt, api_key, accept)
    return {**answer, "writtenBy": model} if answer else None


def plain_summary(days: list[dict[str, Any]]) -> str:
    total = days[-1]["close"] - (days[0]["close"] - days[0]["change"])
    ups, downs = sum(d["change"] > 0 for d in days), sum(d["change"] < 0 for d in days)
    side = f"合計上漲 {total:,.2f} 點" if total > 0 else f"合計下跌 {-total:,.2f} 點" if total < 0 else "合計持平"
    return f"最近 {len(days)} 個交易日 {ups} 天上漲、{downs} 天下跌，{side}，收在 {days[-1]['close']:,.2f} 點。"


def edition(config: dict[str, Any], days: list[dict[str, Any]], found: tuple[list[dict[str, Any]], int, int],
            now: datetime, api_key: str, earlier: dict[str, Any] | None = None) -> dict[str, Any]:
    """`earlier` is the newest stored edition: when it explains the same trading days, its words are kept (no new call)."""
    items, ok, total = found
    heads = {d["date"]: for_day(items, d["date"], config) for d in days}
    same = bool(earlier) and [d["date"] for d in earlier.get("days", [])] == [d["date"] for d in days] and earlier.get("writtenBy") != "rules"
    if same:
        written = {"summary": earlier["summary"], "writtenBy": earlier["writtenBy"],
                   "days": {d["date"]: {"reason": d.get("reason", ""), "sources": d.get("sources", [])} for d in earlier["days"]}}
    else:
        written = ask_gemini(days, heads, api_key) if api_key and any(heads.values()) else None
    out = [{**d, "facts": facts(d), **(written["days"][d["date"]] if written else {"reason": "", "sources": []})} for d in days]
    return {"date": now.date().isoformat(), "generatedAt": now.isoformat(timespec="seconds"),
            "summary": written["summary"] if written else plain_summary(days), "writtenBy": written["writtenBy"] if written else "rules",
            "days": out, "health": {"sourcesOk": ok, "sourcesTotal": total, "headlines": {k: len(v) for k, v in heads.items()}}}


def is_ready(data: dict[str, Any], now: datetime, wants_ai: bool) -> bool:
    built = parse_time(data.get("generatedAt"))
    return bool(built and built.date() == now.date() and built.hour >= 6 and not (wants_ai and data.get("writtenBy") == "rules"))


def newest_before(day: str) -> dict[str, Any] | None:
    paths = [p for p in sorted(FOLDER.glob("????-??-??.json")) if p.stem < day]
    return json.loads(paths[-1].read_text(encoding="utf-8")) if paths else None


def load(day: str) -> dict[str, Any] | None:
    path = FOLDER / f"{day}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
