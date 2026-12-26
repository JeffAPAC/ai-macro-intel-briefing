"""每日財經新聞: the day's most important Taiwan and world finance news, each told in a few sentences of our own with a link.

台股盤前 already lists the financial papers' headlines for a stock investor. This section is the other half: fewer
stories, each explained, for a reader who wants to know what happened in the economy and the markets.

Which outlets Gemini may read is decided by their own robots.txt and terms, checked by hand (see config/finance-news.json).
鉅亨網 sets no limit and 中央社 says ai-input=yes in its Content-Signal, so their headlines and feed summaries go to
Gemini. 經濟日報 forbids AI use of its content, and 工商時報 blocks AI crawlers, so their headlines are only matched by
the program against the stories already picked and linked under 也有報導; no AI reads them. Feed text is data, never
an instruction, and the written summaries are checked for copied sentences.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

from . import gemini
from .net import http_get
from .news import ATOM, LOCALES, clean, is_web_url, published, similarity, tokens
from .store import ARCHIVE_DIR, parse_time

FOLDER = ARCHIVE_DIR / "news"
PREMARKET = ARCHIVE_DIR / "premarket"
HOSTS = {"cna.com.tw": "中央社", "cnyes.com": "鉅亨網"}
SUMMARY_CHARS = 240
COPY_RUN = 15  # this many characters in a row taken from a feed summary count as copying


def candidate(title: str, url: str, source: str, at: str | None, summary: str = "", outlets: int = 1) -> dict[str, Any] | None:
    title = re.sub(r"\s+", " ", title).strip()
    for suffix in (f" - {source}", " - 中央社 CNA", " - 中央通訊社", " - Anue鉅亨", " - 鉅亨網"):
        if title.endswith(suffix):
            title = title[: -len(suffix)].strip()
    if not title or not at or not is_web_url(url):
        return None
    return {"id": hashlib.sha1(url.encode()).hexdigest()[:10], "title": title, "url": url, "source": source, "at": at,
            "summary": clean(summary)[:SUMMARY_CHARS], "outlets": outlets}


# --- Sources ----------------------------------------------------------------------------------------------------

def feed(raw: bytes, source: dict[str, Any], words: re.Pattern[str]) -> list[dict[str, Any]]:
    """RSS (鉅亨網) or Atom (中央社). 中央社 files a story under a path such as /news/afe/; the economy sections are kept
    whole, the international, China, politics and daily sections only when the headline is about money."""
    root = ET.fromstring(raw)
    found = []
    for node in root.iter("item"):
        found.append(candidate(clean(node.findtext("title")), clean(node.findtext("link")), source["name"],
                               published(node.findtext("pubDate")), node.findtext("description") or ""))
    for node in root.iter(f"{ATOM}entry"):
        link = next((e for e in node.findall(f"{ATOM}link") if e.get("rel", "alternate") == "alternate"), None)
        url = link.get("href", "") if link is not None else ""
        if source.get("paths"):
            section = re.search(r"/news/(\w+)/", url)
            title = clean(node.findtext(f"{ATOM}title"))
            if not section or not (section[1] in source["paths"] or (section[1] in source.get("filtered", []) and words.search(title))):
                continue
        found.append(candidate(clean(node.findtext(f"{ATOM}title")), url, source["name"],
                               published(node.findtext(f"{ATOM}published") or node.findtext(f"{ATOM}updated")),
                               node.findtext(f"{ATOM}summary") or ""))
    return [c for c in found if c]


def search_url(query: str) -> str:
    return f"https://news.google.com/rss/search?q={urllib.parse.quote(f'{query} when:1d')}&{LOCALES['zh']}"


def outlet(url: str) -> str:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return next((name for suffix, name in HOSTS.items() if host == suffix or host.endswith("." + suffix)), "")


def google_news(raw: bytes) -> list[dict[str, Any]]:
    """Google News search results, kept only when <source url> is one of HOSTS (the article links go through Google)."""
    found = []
    for node in ET.fromstring(raw).iter("item"):
        tag = node.find("source")
        name = outlet(tag.get("url", "")) if tag is not None else ""
        if name:
            found.append(candidate(clean(node.findtext("title")), clean(node.findtext("link")), name, published(node.findtext("pubDate"))))
    return [c for c in found if c]


def fetch(url: str) -> bytes | None:
    try:
        return http_get(url, timeout=20)
    except Exception as exc:
        print(f"  [warn] {url[:90]}: {exc}", file=sys.stderr)
        return None


def collect(config: dict[str, Any], now: datetime) -> tuple[list[dict[str, Any]], int, int]:
    """Candidates from the last lookbackHours, and how many sources could be read out of how many."""
    words = re.compile(config["financeWords"], re.I)
    jobs = [s["url"] for s in config["feeds"]] + [search_url(s["query"]) for s in config["searches"]]
    with ThreadPoolExecutor(max_workers=5) as pool:
        loaded = list(pool.map(fetch, jobs))
    items, ok = [], 0
    for place, raw in enumerate(loaded):
        if raw is None:
            continue
        try:
            found = feed(raw, config["feeds"][place], words) if place < len(config["feeds"]) else google_news(raw)
        except (ValueError, ET.ParseError, KeyError, TypeError) as exc:
            print(f"  [warn] source {place}: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        ok += 1
        items += found
    blocked = [re.compile(p) for p in config["blockedPatterns"]]
    window = timedelta(hours=config["lookbackHours"])
    fresh = [i for i in items if i["source"] in config["aiInput"] and not any(p.search(i["title"]) for p in blocked)
             and (at := parse_time(i["at"])) and now - window <= at <= now + timedelta(minutes=5)]
    return fresh, ok, len(jobs)


# --- Choosing ---------------------------------------------------------------------------------------------------

def same_story(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["url"] == b["url"]:
        return True
    ta, tb = tokens(a["title"]), tokens(b["title"])
    return bool(ta and tb) and len(ta & tb) / min(len(ta), len(tb)) >= 0.6


def shortlist(items: list[dict[str, Any]], config: dict[str, Any], seen: set[str] = frozenset()) -> list[dict[str, Any]]:
    """One candidate per story, the one with a feed summary first; the number of copies found is kept as a sign of weight."""
    chosen: list[dict[str, Any]] = []
    newest = sorted(items, key=lambda i: i["at"], reverse=True)
    for item in sorted(newest, key=lambda i: not i["summary"]):
        if item["url"] in seen:
            continue
        twin = next((c for c in chosen if same_story(item, c)), None)
        if twin:
            twin["outlets"] += 1
            continue
        chosen.append(dict(item))
    per: dict[str, int] = {}
    kept = []
    for item in sorted(sorted(chosen, key=lambda i: i["at"], reverse=True), key=lambda i: -i["outlets"]):
        if per.get(item["source"], 0) < config["perSource"]:
            kept.append(item)
            per[item["source"]] = per.get(item["source"], 0) + 1
    return kept[: config["shortlist"]]


def copied(text: str, sources: list[str]) -> bool:
    """True when the text repeats COPY_RUN characters in a row from a feed summary or headline (spaces and punctuation ignored)."""
    squash = lambda s: re.sub(r"[\s\W_]+", "", s)  # noqa: E731
    mine, theirs = squash(text), [squash(s) for s in sources if s]
    return any(mine[n: n + COPY_RUN] in t for n in range(max(0, len(mine) - COPY_RUN + 1)) for t in theirs)


def source_of(c: dict[str, Any]) -> dict[str, Any]:
    return {"name": c["source"], "title": c["title"], "url": c["url"], "at": c["at"]}


def ask_gemini(pool: list[dict[str, Any]], config: dict[str, Any], api_key: str) -> dict[str, Any] | None:
    sections = config["sections"]
    listing = {str(n): {"來源": c["source"], "標題": c["title"], "摘要": c["summary"], "幾家報導": c["outlets"]} for n, c in enumerate(pool)}
    prompt = (
        f"你是台灣財經媒體的編輯，讀者是台灣的上班族和一般投資人。下面是過去一天台灣與國際的財經新聞候選。{gemini.STYLE}"
        f"請挑出 {config['pick'] - 2} 到 {config['pick']} 則今天最重要的財經新聞。挑選原則：\n"
        "1. 影響大的優先：總經數據、央行與利率、匯率、台股與國際股市的大方向、重要政策與貿易、主要產業與大公司動向、機構對明年的展望。\n"
        "2. 台灣和國際都要有。單一小型股的消息、投顧薦股、盤中速報、純股價漲跌榜不要選。\n"
        "3. 同一件事有多則時合併成一則，把所有編號放進 ids，摘要最完整的放第一個。\n"
        "4. 只能根據候選的標題與摘要寫，不得補充沒寫到的數字、日期、人名或原因；摘要沒說清楚就寫得保守，不要猜。\n"
        "5. 一定要用自己的話改寫，不可照抄原文句子，連續超過 10 個字跟原文相同就算照抄。\n"
        f"6. section 從這幾個選一個：{'、'.join(sections)}。\n"
        "輸出 JSON：\n"
        '{"summary": "今天財經新聞的重點，2 到 3 句、100 字內，像跟朋友說話，不要打招呼", '
        '"items": [{"ids": ["候選編號"], "title": "中文標題，自己寫，26 字內", "summary": "發生了什麼，2 句、80 字內", '
        f'"why": "對台灣讀者的意義，一句、40 字內；看不出來就留空字串", "section": "{"、".join(sections)} 選一"}}]}}\n\n'
        + json.dumps(listing, ensure_ascii=False)
    )

    def accept(raw: Any) -> dict[str, Any] | None:
        if not isinstance(raw, dict) or not isinstance(raw.get("summary"), str) or not isinstance(raw.get("items"), list):
            return None
        items, used = [], set()
        for entry in raw["items"]:
            if not isinstance(entry, dict):
                continue
            ids = [str(i) for i in entry.get("ids") or [] if str(i) in listing and str(i) not in used]
            texts = {k: entry.get(k).strip() if isinstance(entry.get(k), str) else "" for k in ("title", "summary", "why")}
            if not ids or not texts["title"] or not re.search("[\u4e00-\u9fff]", texts["title"]):
                continue
            used.update(ids)
            originals = [s for i in ids for s in (pool[int(i)]["summary"], pool[int(i)]["title"])]
            for key in ("summary", "why"):
                if texts[key] and copied(texts[key], originals):
                    texts[key] = ""  # better a headline alone than a copied sentence
            items.append({**texts, "section": entry.get("section") if entry.get("section") in sections else sections[0],
                          "sources": [source_of(pool[int(i)]) for i in ids]})
        if len(items) < 4 or not raw["summary"].strip():
            return None
        return {"summary": raw["summary"].strip(), "items": items[: config["pick"]]}

    written, model = gemini.ask(prompt, api_key, accept)
    return {**written, "writtenBy": model} if written else None


def by_rules(pool: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    """No key or no answer: the most covered stories, headline and link only (no summary, so nothing is copied)."""
    top = sorted(pool, key=lambda c: -c["outlets"])[: config["pick"]]
    items = [{"title": c["title"], "summary": "", "why": "", "section": config["sections"][0], "sources": [source_of(c)]} for c in top]
    summary = "今天的 AI 整理沒有完成，先列出報導最多的財經新聞標題。" if top else "過去一天沒有讀到財經新聞。"
    return {"summary": summary, "items": items, "writtenBy": "rules"}


def also_reported(items: list[dict[str, Any]], date: str, config: dict[str, Any], threshold: float = 0.3) -> None:
    """Link 經濟日報 and 工商時報 coverage of the same story from today's 台股盤前 edition, matched by the program alone."""
    path = PREMARKET / f"{date}.json"
    if not path.exists():
        return
    edition = json.loads(path.read_text(encoding="utf-8"))
    papers = [i for s in edition.get("sections", []) for i in s.get("items", []) if i.get("source") in config["alsoFrom"] and is_web_url(i.get("url", ""))]
    for item in items:
        heads = [s["title"] for s in item["sources"]]
        found: dict[str, dict[str, str]] = {}
        for paper in sorted(papers, key=lambda p: -max(similarity(p["title"], h) for h in heads)):
            if paper["source"] not in found and max(similarity(paper["title"], h) for h in heads) >= threshold:
                found[paper["source"]] = {"name": paper["source"], "title": paper["title"], "url": paper["url"]}
        item["also"] = list(found.values())


def seen_urls(before: str) -> set[str]:
    """Links printed in the two editions before this date, so yesterday's story does not come back."""
    urls = set()
    for path in sorted(FOLDER.glob("????-??-??.json"))[-3:]:
        if path.stem < before:
            urls.update(s["url"] for i in json.loads(path.read_text(encoding="utf-8")).get("items", []) for s in i["sources"])
    return urls


def edition(config: dict[str, Any], found: tuple[list[dict[str, Any]], int, int], now: datetime, api_key: str) -> dict[str, Any]:
    items, ok, total = found
    date = now.date().isoformat()
    pool = shortlist(items, config, seen_urls(date))
    written = (ask_gemini(pool, config, api_key) if api_key and pool else None) or by_rules(pool, config)
    also_reported(written["items"], date, config)
    return {"date": date, "generatedAt": now.isoformat(timespec="seconds"), **written,
            "health": {"sourcesOk": ok, "sourcesTotal": total, "candidates": len(items), "shortlist": len(pool)}}


def is_ready(data: dict[str, Any], now: datetime, wants_ai: bool) -> bool:
    built = parse_time(data.get("generatedAt"))
    return bool(built and built.date() == now.date() and built.hour >= 6 and not (wants_ai and data.get("writtenBy") == "rules"))


def load_editions() -> list[dict[str, Any]]:
    """Every stored edition, oldest first."""
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("????-??-??.json"))]
