"""台股盤前: the news a Taiwan stock investor reads before the market opens at 09:00.

Headlines come from the three financial papers through Google News. Which ones matter is learned from
config/premarket-picks.json, the headlines the site's owner sent in: their words raise the score of similar news.
A pick dated today is also printed in today's edition.

Gemini sees only AI_SOURCES. 經濟日報 states that its content may not be used for AI and 工商時報 blocks AI crawlers
(checked 2026-12-27), so their headlines are ranked and placed by the rules here alone: Gemini picks from 鉅亨網,
learns from the owner's 鉅亨網 picks and writes the summary from those; the rules then fill each section.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from functools import cache
from typing import Any
from urllib.parse import urlsplit

from . import gemini
from .news import allowed, fetch_feed, google_news, recent, shown, tokens
from .stocks import Matcher, plain_name
from .store import ARCHIVE_DIR, CONFIG, parse_time

FOLDER = ARCHIVE_DIR / "premarket"
PICKS = CONFIG / "premarket-picks.json"
SOURCES = {"money.udn.com": "經濟日報", "udn.com": "聯合新聞網", "ctee.com.tw": "工商時報", "cnyes.com": "鉅亨網", "chinatimes.com": "中時新聞網"}
PAPERS = ("經濟日報", "工商時報", "鉅亨網")
AI_SOURCES = ("鉅亨網",)  # the papers whose headlines may be sent to Gemini
SHORTLIST = 160  # what Gemini chooses from; on 2026-12-24 it held 24 of the 26 picks without having seen them
EXAMPLES = 80  # the newest picks Gemini sees
PER_STOCK = 1  # other than the US giants, which are in the news every day
PER_TOPIC = 2


# --- What the owner sent in -------------------------------------------------------------------------------------

def read_paste(text: str) -> list[dict[str, str]]:
    """Headlines and links out of a chat export. The time and the sender's name before a headline are not kept."""
    found, title = [], ""
    for line in filter(None, map(str.strip, text.splitlines())):
        if re.match(r"https?://\S+$", line):
            if title:
                found.append({"title": title, "url": line.split("?from=")[0]})
            title = ""
        else:
            title = re.sub(r"\s+", " ", re.sub(r"^\d{1,2}:\d{2}\s+\S+\s+", "", line)).strip()
    return found


def add_picks(old: list[dict[str, str]], new: list[dict[str, str]], date: str) -> list[dict[str, str]]:
    known = {p["url"] for p in old}
    return old + [{"date": date, **p} for p in new if p["url"] not in known]


def as_item(pick: dict[str, str]) -> dict[str, Any]:
    host = urlsplit(pick["url"]).hostname or ""
    source = next((name for site, name in SOURCES.items() if host == site or host.endswith("." + site)), host)
    return {"id": hashlib.sha1(pick["url"].encode()).hexdigest()[:10], "title": pick["title"], "url": pick["url"], "source": source,
            "publishedAt": None, "lang": "zh", "picked": True}


# --- Collecting and ranking -------------------------------------------------------------------------------------

def days_back(now: datetime) -> int:
    """Monday's edition covers the weekend too."""
    return 3 if now.weekday() == 0 else 1


def collect(config: dict[str, Any], feeds: dict[str, Any], now: datetime) -> tuple[list[dict[str, Any]], int, int]:
    queries = [f"site:{site} ({topic})" if topic else f"site:{site}" for site in config["sites"] for topic in config["topics"]]
    queries += [f"{name.strip('〈〉')} site:news.cnyes.com" for name in config["roundups"]]
    days = days_back(now)
    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded = list(pool.map(lambda q: fetch_feed(google_news(q, "zh", days), "", "zh"), queries))
    items = gather([allowed(recent(feed, now, timedelta(days=days, hours=1)), feeds) for feed in loaded if feed])
    gemini.localise(items)
    return items, sum(f is not None for f in loaded), len(loaded)


def bare(title: str) -> str:
    return re.sub(r"\W", "", title)


def gather(loaded: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Every story once. Papers publish one under several addresses; how often it came up is a sign of its weight."""
    found: dict[str, dict[str, Any]] = {}
    for item in (i for feed in loaded for i in feed):
        if item["source"] not in PAPERS or gemini.SIMPLIFIED.search(item["title"]):
            continue
        entry = found.setdefault(bare(item["title"]), {**item, "hits": 0, "print": False})
        entry["hits"] += 1
        entry["print"] = entry["print"] or in_print(item)
    return list(found.values())


def in_print(item: dict[str, Any]) -> bool:
    """Whether the story is in this morning's printed paper, so its editors already chose it.

    工商時報 posts the whole paper at 03:00 sharp; 經濟日報 posts its pages through the night."""
    clock = item["publishedAt"][11:16]
    return clock == "03:00" if item["source"] == "工商時報" else item["source"] == "經濟日報" and clock < "05:30"


@cache
def words(title: str) -> frozenset[str]:
    return frozenset(t for t in tokens(title) if not re.search(r"\d", t))


def taste(picks: list[str], pool: list[str]) -> dict[str, float]:
    """How much more often each word appears in the owner's picks than in the news at large (log odds)."""
    liked, usual = Counter(w for t in picks for w in words(t)), Counter(w for t in pool for w in words(t))
    if not picks:
        return {}
    return {w: min(math.log((n + .1) / (len(picks) + 1) / ((usual[w] + 1) / (len(pool) + 1))), 3.0) for w, n in liked.items()}


def affinity(title: str, liking: dict[str, float]) -> float:
    found = words(title)
    return sum(max(liking.get(w, 0), 0) for w in found) / math.sqrt(len(found)) if found else 0.0


class Namer:
    """Which Taiwanese and US stocks a headline names. Stocks with little trading count when their name is long or opens the headline."""

    def __init__(self, data: dict[str, Any], config: dict[str, Any]):
        self.stocks = {s["code"]: s for s in data.get("stocks", [])}
        taiwan = [s for s in self.stocks.values() if s["board"] != "美股"]
        names = {plain_name(s["name"]): s["code"] for s in taiwan if not s["code"].startswith("00")}
        self.matcher = Matcher(taiwan, {*data.get("newsCodes", []), *(c for n, c in names.items() if len(n) > 2)}, config)
        self.short = {n: c for n, c in names.items() if len(n) == 2 and n not in config["commonWords"]}

    def find(self, title: str) -> list[str]:
        first = self.short.get(title[:2])
        found = self.matcher.find(title)
        return found if not first or any(c in self.stocks and title.startswith(plain_name(self.stocks[c]["name"])) for c in found) else [first, *found]


def section_of(title: str, codes: list[str], config: dict[str, Any]) -> str:
    """Supply chains and a company's own news are told by their wording; the rest goes by keyword, in the order of the sections."""
    if re.search(r"供應鏈|台鏈|台廠|概念股", title):
        return "industry"
    if codes and codes[0].isdigit() and not re.search(r"台股|外資|國安基金|大摩|小摩|高盛|美銀", title):
        return "company"
    return next(s["id"] for s in config["sections"] if re.search(s["match"], title))


@cache
def figures(title: str) -> frozenset[str]:
    return frozenset(re.findall(r"\d[\d,.]*\d", title))


def same_event(a: dict[str, Any], b: dict[str, Any]) -> bool:
    left, right = words(a["title"]), words(b["title"])
    shared = len(left & right)
    if not shared:
        return False
    if shared / len(left | right) >= .3 or shared / min(len(left), len(right)) >= .55:
        return True
    # Two reports of one announcement rarely share a wording, but they share the company and the figure.
    figure = bool(figures(a["title"]) & figures(b["title"]))
    company = bool(set(a["codes"]) & set(b["codes"]))
    return (company and (figure or shared >= 4)) or (figure and shared >= 3)


def rank(items: list[dict[str, Any]], picks: list[dict[str, str]], namer: Namer, config: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    """One entry per event, best first. Today's picks lead their event and always stay."""
    blocked = [re.compile(p) for p in config["blockedPatterns"]]
    items = [i for i in items if not any(p.search(shown(i)) for p in blocked) or any(shown(i).startswith(r) for r in config["roundups"])]
    liking = taste([p["title"] for p in picks], [shown(i) for i in items])
    times = {bare(shown(i)): i["publishedAt"] for i in items}
    today = [as_item(p) for p in picks if p["date"] == now.date().isoformat()]
    for pick in today:
        pick["publishedAt"] = times.get(bare(pick["title"]))
    weight, scored = config["weights"], []
    for item in [*today, *items]:
        title = shown(item)
        age = (now - parse_time(item["publishedAt"])).total_seconds() / 3600 if item["publishedAt"] else 0
        score = affinity(title, liking) * weight["learned"] + weight["print"] * item.get("print", False) + weight["hit"] * min(item.get("hits", 1), 5)
        score += sum(w for p, w in config["wanted"].items() if re.search(p, title)) - age / 24
        scored.append({**item, "title": title, "codes": namer.find(title), "score": score + (100 if item.get("picked") else 0)})
    events: list[dict[str, Any]] = []
    for item in sorted(scored, key=lambda i: i["score"], reverse=True):
        event = None if item.get("picked") else next((e for e in events if same_event(e, item)), None)
        if event:
            event["outlets"] = list(dict.fromkeys([*event["outlets"], item["source"]]))
        else:
            events.append({**item, "outlets": [item["source"]]})
    for event in events:
        event["score"] += weight["outlet"] * (len(event["outlets"]) - 1)
        event["roundup"] = any(event["title"].startswith(r) for r in config["roundups"])
        event["section"] = section_of(event["title"], event["codes"], config)
    return sorted(events, key=lambda e: e["score"], reverse=True)


def choose(events: list[dict[str, Any]], config: dict[str, Any], seed: list[dict[str, Any]] = ()) -> list[dict[str, Any]]:
    """Fill every section up to its limit, with no company or topic taking over the page. `seed` is already chosen."""
    limits = {s["id"]: s["limit"] for s in config["sections"]}
    chosen = list(seed)
    count, stocks = Counter(e["section"] for e in chosen), Counter(c for e in chosen for c in e["codes"][:1])
    taken = {e["url"] for e in chosen}
    for event in events:
        if event["roundup"] or event["url"] in taken or (seed and any(same_event(event, c) for c in seed)):
            continue
        full = count[event["section"]] >= limits[event["section"]] or any(c.isdigit() and stocks[c] >= PER_STOCK for c in event["codes"][:1])
        alike = sum(len(words(event["title"]) & words(c["title"])) >= 3 for c in chosen)
        if event.get("picked") or (not full and alike < PER_TOPIC):
            chosen.append(event)
            count[event["section"]] += 1
            stocks.update(event["codes"][:1])
    return chosen


# --- One edition ------------------------------------------------------------------------------------------------

def ask_gemini(events: list[dict[str, Any]], picks: list[dict[str, str]], tiles: list[dict[str, Any]], config: dict[str, Any],
               api_key: str) -> dict[str, Any] | None:
    """Let the model choose from the shortlist, with the owner's picks as examples, and write the opening paragraph."""
    shortlist = [e for e in events if not e["roundup"]][:SHORTLIST]
    labels = {s["id"]: f"{s['label']}，最多 {s['limit']} 則" for s in config["sections"]}
    facts = {"分區": labels, "行情": [f"{t['name']} {t['price']} 單日 {t['change']}" for t in tiles],
             "這位讀者以前挑的新聞": [p["title"] for p in picks[-EXAMPLES:]],
             "候選": {str(n): e["title"] + ("（必選）" if e.get("picked") else "") for n, e in enumerate(shortlist)}}
    prompt = (
        f"你是台股盤前新聞的編輯，讀者在 9 點開盤前看。{gemini.STYLE}\n"
        "第一件事：從「候選」挑出 10 到 18 則。先看「這位讀者以前挑的新聞」學他在意什麼類型的消息，再挑同類型、對今天台股最有影響的。"
        "標了（必選）的一定要選。同一件事只選一則。不要選盤中即時報價、個人理財、生活消息。每一區把最重要的排前面。\n"
        "第二件事：寫一段開盤前總結，120 到 180 字，用詞直白，不打招呼、不用「啊」「喔」、不寫「多留意」這類空話。先寫台股加權漲跌多少，再寫最重要的幾件事。只能根據你挑的標題和行情寫，不得補充標題沒有的事實、數字或原因，"
        "也不預測今天漲跌、不給投資建議。兩件事同時發生不代表有因果，標題自己寫明才能寫。不要寫「昨天」或「今天」收盤。\n"
        '輸出 JSON：{"summary": "總結", "picks": [{"n": 候選編號, "section": "分區 id"}]}\n\n' + json.dumps(facts, ensure_ascii=False))

    def accept(raw: Any) -> dict[str, Any] | None:
        if not isinstance(raw, dict) or not isinstance(raw.get("summary"), str) or not isinstance(raw.get("picks"), list):
            return None
        chosen: dict[int, dict[str, Any]] = {}
        for pick in raw["picks"]:
            if isinstance(pick, dict) and str(pick.get("n")).isdigit() and int(pick["n"]) < len(shortlist) and pick.get("section") in labels:
                chosen.setdefault(int(pick["n"]), {**shortlist[int(pick["n"])], "section": pick["section"]})
        if len(chosen) < 6 or not raw["summary"].strip():
            return None
        kept = [e for n, e in enumerate(shortlist) if e.get("picked") and n not in chosen]
        return {"summary": raw["summary"].strip(), "items": [*chosen.values(), *kept]}

    written, model = gemini.ask(prompt, api_key, accept, waits=(0,))
    return {**written, "model": model} if written else None


def plain_summary(items: list[dict[str, Any]], tiles: list[dict[str, Any]]) -> str:
    """Without a model: the quotes and the first headline of each section, nothing interpreted."""
    moves = {t["name"]: f"{t['name']} {t['change']}" for t in tiles}
    line = "、".join(moves[n] for n in ("台股加權", "台積電 ADR", "費城半導體", "輝達") if n in moves)
    heads = [next((i["title"] for i in items if i["section"] == s), "") for s in ("global", "market", "industry")]
    return (f"最近一次收盤：{line}。\n" if line else "") + "重點新聞：" + "；".join(filter(None, heads)) + "。"


def edition(config: dict[str, Any], picks: list[dict[str, str]], day: dict[str, Any], stock_data: dict[str, Any],
            stock_config: dict[str, Any], previous: dict[str, Any], now: datetime, api_key: str,
            found: tuple[list[dict[str, Any]], int, int]) -> dict[str, Any]:
    """`found` is what collect() returned. Without a key, fixed rules choose."""
    items, ok, total = found
    namer = Namer(stock_data, stock_config)
    events = rank(items, picks, namer, config, now)
    tiles = day.get("tiles", []) if day.get("date") == now.date().isoformat() else []
    readable = [e for e in events if e["source"] in AI_SOURCES]
    examples = [p for p in picks if as_item(p)["source"] in AI_SOURCES]
    written = ask_gemini(readable, examples, tiles, config, api_key) if api_key and readable else None
    chosen = choose(events, config, written["items"]) if written else choose(events, config)
    summary, author = (written["summary"], written["model"]) if written else (plain_summary(chosen, tiles), "rules")
    if not written and previous.get("date") == now.date().isoformat() and previous.get("writtenBy", "rules") != "rules":
        summary, author = previous["summary"], previous["writtenBy"]  # the model is busy now but wrote about this morning already

    def entry(event: dict[str, Any]) -> dict[str, Any]:
        return {"title": event["title"], "url": event["url"], "source": event["source"], "at": event["publishedAt"],
                "outlets": len(event["outlets"]), "codes": [c for c in event["codes"] if c in namer.stocks and namer.stocks[c]["change"] is not None][:4]}

    sections = [{"id": s["id"], "label": s["label"], "items": [entry(e) for e in chosen if e["section"] == s["id"]]} for s in config["sections"]]
    morning = (now.replace(hour=0, minute=0).isoformat(), now.replace(hour=9, minute=0).isoformat())
    # A pick the searches missed has no time, but the owner chose it for today.
    roundups = [e for e in events if e["roundup"] and (e.get("picked") or morning[0] <= e["publishedAt"] < morning[1])]
    roundup_entries = [entry(e) for e in roundups[:3]]
    named = {c for i in roundup_entries for c in i["codes"]} | {c for s in sections for i in s["items"] for c in i["codes"]}
    return {"date": now.date().isoformat(), "generatedAt": now.isoformat(), "writtenBy": author, "summary": summary, "tiles": tiles,
            "roundups": roundup_entries,
            "sections": [s for s in sections if s["items"]],
            "stocks": {c: {"name": plain_name(namer.stocks[c]["name"]), "change": namer.stocks[c]["change"]} for c in sorted(named)},
            "health": {"feedsOk": ok, "feedsTotal": total}}


def is_ready(data: dict[str, Any], now: datetime, wants_ai: bool) -> bool:
    built = parse_time(data.get("generatedAt"))
    return bool(built and built.date() == now.date() and built.hour >= 6 and not (wants_ai and data.get("writtenBy") == "rules"))


def load_editions() -> list[dict[str, Any]]:
    """Every stored edition, oldest first."""
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("????-??-??.json"))]
