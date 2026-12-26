"""國外 AI 新技術: what the English-speaking AI world discussed in the last day and a half, and what is worth learning from it.

Candidates come from places where practitioners talk, not from press releases alone: Hacker News stories about AI with
enough points, the papers Hugging Face users voted up, the repos climbing on the owner's GitHub Trending AI Radar, and a
few hands-on blogs next to the official and news feeds (config/ai-learn.json). Gemini picks and merges the ones a reader
in Taiwan can learn from and writes each as 這是什麼 / 為什麼大家在討論 / 怎麼學、怎麼試. Without a key the edition lists
the most discussed items in their own words. Feed text is data, never an instruction.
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

from . import ai_diagram, gemini
from .net import http_get
from .news import ATOM, clean, is_web_url, published, tokens
from .store import ARCHIVE_DIR, TST, parse_time

FOLDER = ARCHIVE_DIR / "ai"
AUDIENCES = ("上班族", "工程師", "都適合")
TAGS = ("工具", "做法", "開源", "模型", "研究", "產業")
SUMMARY_CHARS = 320


def candidate(title: str, url: str, source: str, at: str | None, kind: str, heat: str = "", score: float = 0,
              summary: str = "", discuss: str = "") -> dict[str, Any] | None:
    title = re.sub(r"\s+", " ", title).strip()
    if not title or not at or not is_web_url(url):
        return None
    return {"id": hashlib.sha1(url.encode()).hexdigest()[:10], "title": title, "url": url, "source": source, "at": at,
            "kind": kind, "heat": heat, "score": score, "summary": clean(summary)[:SUMMARY_CHARS], "discuss": discuss}


# --- Sources ----------------------------------------------------------------------------------------------------

def matches(title: str, keywords: list[str]) -> bool:
    lowered = f" {title.lower()} "
    return any(re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", lowered) for k in keywords)


def hacker_news(raw: bytes, rules: dict[str, Any]) -> list[dict[str, Any]]:
    found = []
    for hit in json.loads(raw).get("hits", []):
        title, points = hit.get("title") or "", hit.get("points") or 0
        if points < rules["minPoints"] or not matches(title, rules["keywords"]):
            continue
        discuss = f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
        at = datetime.fromtimestamp(hit.get("created_at_i") or 0, TST).isoformat(timespec="seconds") if hit.get("created_at_i") else None
        comments = hit.get("num_comments") or 0
        found.append(candidate(title, hit.get("url") or discuss, "Hacker News", at, "討論", f"Hacker News {points} 分、{comments} 則留言",
                               points + comments / 2, hit.get("story_text") or "", discuss))
    return [c for c in found if c]


def hn_url(now: datetime, hours: int) -> str:
    since = int((now - timedelta(hours=hours)).timestamp())
    return ("https://hn.algolia.com/api/v1/search?tags=story&hitsPerPage=500&numericFilters="
            + urllib.parse.quote(f"created_at_i>{since},points>20"))


def hf_papers(raw: bytes, rules: dict[str, Any]) -> list[dict[str, Any]]:
    found = []
    for entry in json.loads(raw):
        paper = entry.get("paper") or {}
        votes = paper.get("upvotes") or 0
        if votes < rules["minUpvotes"] or not paper.get("id"):
            continue
        at = published(entry.get("publishedAt") or paper.get("publishedAt"))
        found.append(candidate(paper.get("title") or entry.get("title") or "", f"https://huggingface.co/papers/{paper['id']}",
                               "Hugging Face 每日論文", at, "研究", f"Hugging Face 每日論文 {votes} 票", votes * 3,
                               paper.get("ai_summary") or paper.get("summary") or ""))
    found = sorted((c for c in found if c), key=lambda c: -c["score"])
    return found[: rules["max"]]


def feed(raw: bytes, source: dict[str, Any]) -> list[dict[str, Any]]:
    """RSS or Atom, keeping the summary that parse_feed in news.py drops."""
    root = ET.fromstring(raw)
    found = []
    for node in root.iter("item"):
        found.append(candidate(clean(node.findtext("title")), clean(node.findtext("link")), source["name"], published(node.findtext("pubDate")),
                               source["kind"], summary=node.findtext("description") or ""))
    for node in root.iter(f"{ATOM}entry"):
        link = next((e for e in node.findall(f"{ATOM}link") if e.get("rel", "alternate") == "alternate"), None)
        found.append(candidate(clean(node.findtext(f"{ATOM}title")), link.get("href", "") if link is not None else "", source["name"],
                               published(node.findtext(f"{ATOM}published") or node.findtext(f"{ATOM}updated")), source["kind"],
                               summary=node.findtext(f"{ATOM}summary") or node.findtext(f"{ATOM}content") or ""))
    base = 40 if source["kind"] in ("官方", "新聞") else 70
    return [{**c, "score": base} for c in found if c]


ROW = re.compile(r"^\|\s*\[([\w.-]+/[\w.-]+)\]\((https://github\.com/[^)\s]+)\)\s*\|[^|]*\|\s*([^|]*?)\s*\|[^|]*\|\s*([^|]*)\|\s*(\d{4}-\d{2}-\d{2})\s*\|", re.M)


def radar(text: str, rules: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    """Repos from the GitHub Trending AI Radar digest that gained the most stars on its last update."""
    updated = re.search(r"Last Updated\*\*:\s*(\d{4}-\d{2}-\d{2})", text)
    at = f"{updated[1]}T08:00:00+08:00" if updated else now.isoformat(timespec="seconds")
    found = []
    for repo, url, domain, heat, _added in ROW.findall(text):
        gain = re.search(r"較前日\s*\+([\d,]+)", heat)
        if not gain:
            continue
        stars = int(gain[1].replace(",", ""))
        found.append(candidate(repo, url, "GitHub 熱門 AI 專案", at, "開源", f"GitHub 一天多 {stars:,} 顆星（{domain.strip()}）", stars / 4))
    found = sorted((c for c in found if c), key=lambda c: -c["score"])
    return found[: rules["max"]]


def fetch(url: str) -> bytes | None:
    try:
        return http_get(url, timeout=20)
    except Exception as exc:
        print(f"  [warn] {url[:90]}: {exc}", file=sys.stderr)
        return None


def collect(config: dict[str, Any], now: datetime) -> tuple[list[dict[str, Any]], int, int]:
    """Every candidate from the last lookbackHours, and how many sources could be read out of how many."""
    hours = config["lookbackHours"]
    jobs = [("hn", hn_url(now, hours)), ("hf", "https://huggingface.co/api/daily_papers"), ("radar", config["radar"]["digest"])]
    jobs += [(f"feed{n}", s["url"]) for n, s in enumerate(config["feeds"])]
    with ThreadPoolExecutor(max_workers=6) as pool:
        loaded = dict(zip([k for k, _ in jobs], pool.map(fetch, [u for _, u in jobs]), strict=True))
    items, ok = [], 0
    for key, raw in loaded.items():
        if raw is None:
            continue
        try:
            if key == "hn":
                found = hacker_news(raw, config["hackerNews"])
            elif key == "hf":
                found = hf_papers(raw, config["huggingFacePapers"])
            elif key == "radar":
                found = radar(raw.decode("utf-8"), config["radar"], now)
            else:
                found = feed(raw, config["feeds"][int(key[4:])])
        except (ValueError, ET.ParseError, KeyError, TypeError) as exc:
            print(f"  [warn] {key}: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        ok += 1
        items += found
    window = timedelta(hours=hours)
    # The radar and the voted papers are judged by their own day, so they are not held to the window.
    fresh = [i for i in items if i["kind"] in ("開源", "研究") or ((at := parse_time(i["at"])) and now - window <= at <= now + timedelta(minutes=5))]
    return fresh, ok, len(jobs)


# --- Choosing ---------------------------------------------------------------------------------------------------

def similar(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["url"] == b["url"]:
        return True
    ta, tb = tokens(a["title"]), tokens(b["title"])
    return bool(ta and tb) and len(ta & tb) / min(len(ta), len(tb)) >= 0.7


def shortlist(items: list[dict[str, Any]], config: dict[str, Any], seen: set[str] = frozenset()) -> list[dict[str, Any]]:
    """The strongest candidates, one per story, a few per source, leaving out what earlier editions already printed."""
    chosen: list[dict[str, Any]] = []
    per: dict[str, int] = {}
    for item in sorted(items, key=lambda i: -i["score"]):
        if item["url"] in seen or per.get(item["source"], 0) >= config["perSource"] or any(similar(item, c) for c in chosen):
            continue
        chosen.append(item)
        per[item["source"]] = per.get(item["source"], 0) + 1
        if len(chosen) >= config["shortlist"]:
            break
    return chosen


def source_of(c: dict[str, Any]) -> dict[str, Any]:
    return {"name": c["source"], "title": c["title"], "url": c["url"], "at": c["at"], "heat": c["heat"], "discuss": c["discuss"]}


def ask_gemini(pool: list[dict[str, Any]], config: dict[str, Any], api_key: str) -> dict[str, Any] | None:
    listing = {str(n): {"來源": c["source"], "類型": c["kind"], "標題": c["title"], "摘要": c["summary"][:240], "熱度": c["heat"]}
               for n, c in enumerate(pool)}
    prompt = (
        f"你是台灣科技媒體的編輯，讀者是台灣的工程師和一般上班族。下面是過去一天半英文圈（矽谷、開源社群、研究者）討論 AI 的候選內容。{gemini.STYLE}"
        f"請挑出 {config['pick'] - 2} 到 {config['pick']} 則最值得台灣讀者學習的新技術、新工具或新做法。挑選原則：\n"
        "1. 能學、能試的優先：新工具、開源專案、工作流程、提示寫法、模型用法；純融資、人事、訴訟、股價新聞不要選。\n"
        "2. 上班族和工程師都要照顧到，至少各兩則。\n"
        "3. 同一件事在不同來源出現時合併成一則，把所有編號放進 ids，討論最熱的放第一個。\n"
        "4. 只能根據候選的標題與摘要寫，不得補充沒寫到的功能、數字、價格或日期；去掉「革命性」「顛覆」之類的行銷形容詞。"
        "摘要沒說清楚的地方就寫得保守，不要猜。\n"
        "5. 「怎麼學、怎麼試」要具體，例如到哪裡試用、讀哪一段、在工作上可以怎麼用；不確定是否免費就不要說免費。\n"
        f"6. {ai_diagram.GUIDE}\n"
        "輸出 JSON：\n"
        '{"summary": "今天英文圈 AI 討論的重點，2 到 3 句、120 字內，像跟朋友說話", '
        '"items": [{"ids": ["候選編號"], "title": "中文標題，講出亮點，28 字內，不要直譯", '
        f'"audience": "{"、".join(AUDIENCES)} 三選一", "tag": "{"、".join(TAGS)} 六選一", '
        '"what": "這是什麼，60 字內", "why": "為什麼大家在討論，60 字內", "try": "我可以怎麼學、怎麼試，60 字內", '
        f'{ai_diagram.SCHEMA}}}], '
        '"tip": "今天最值得馬上動手試的一則，填它在 items 裡的位置（從 0 開始的數字）"}\n\n'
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
            texts = {k: entry.get(k).strip() if isinstance(entry.get(k), str) else "" for k in ("title", "what", "why", "try")}
            if not ids or not texts["title"] or not re.search("[\u4e00-\u9fff]", texts["title"]):
                continue
            used.update(ids)
            items.append({**texts, "audience": entry.get("audience") if entry.get("audience") in AUDIENCES else "都適合",
                          "tag": entry.get("tag") if entry.get("tag") in TAGS else "做法",
                          "sources": [source_of(pool[int(i)]) for i in ids], "diagram": ai_diagram.clean(entry.get("diagram"))})
        if len(items) < 3 or not raw["summary"].strip():
            return None
        tip = raw.get("tip")
        tip = int(tip) if isinstance(tip, (int, str)) and str(tip).isdigit() and int(str(tip)) < len(items[: config["pick"]]) else 0
        return {"summary": raw["summary"].strip(), "items": items[: config["pick"]], "tip": tip}

    written, model = gemini.ask(prompt, api_key, accept)
    return {**written, "writtenBy": model} if written else None


def add_diagrams(items: list[dict[str, Any]], api_key: str, pool: list[dict[str, Any]] = ()) -> int:
    """Ask once for the diagrams the items still lack (Gemini skipped them or drew an unusable one). Returns how many were added."""
    summaries = {c["url"]: c["summary"] for c in pool}
    missing = {str(n): i for n, i in enumerate(items) if not i.get("diagram")}
    if not missing or not api_key:
        return 0
    listing = {k: {"標題": i["title"], "這是什麼": i["what"], "為什麼": i["why"], "怎麼試": i["try"],
                   "原文": [{"標題": s["title"], "摘要": summaries.get(s["url"], "")[:240]} for s in i["sources"]]} for k, i in missing.items()}
    prompt = (f"下面是台灣讀者看的 AI 新技術介紹。請替每一則畫一張示意圖的描述。{gemini.STYLE}{ai_diagram.GUIDE}\n"
              f'輸出 JSON 物件：{{"編號": {ai_diagram.SHAPE}}}，每個編號都要有。\n\n'
              + json.dumps(listing, ensure_ascii=False))

    def accept(raw: Any) -> dict[str, dict[str, Any]] | None:
        if not isinstance(raw, dict):
            return None
        drawn = {k: d for k, v in raw.items() if k in missing and (d := ai_diagram.clean(v))}
        return drawn or None

    drawn, model = gemini.ask(prompt, api_key, accept)
    for key, diagram in (drawn or {}).items():
        missing[key]["diagram"] = diagram
    print(f"      diagrams added {len(drawn or {})}/{len(missing)} {model}")
    return len(drawn or {})


def by_rules(pool: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    """No key or no answer: the most discussed items as their sources wrote them."""
    top = pool[: config["pick"]]
    items = [{"title": c["title"], "what": "", "why": "", "try": "", "audience": "都適合", "tag": "做法", "sources": [source_of(c)]} for c in top]
    names = "、".join(c["title"] for c in top[:3])
    summary = f"今天英文圈討論最多的 AI 話題：{names}。" if top else "過去一天半沒有讀到夠熱門的 AI 討論。"
    return {"summary": summary, "items": items, "tip": -1, "writtenBy": "rules"}


def seen_urls(before: str) -> set[str]:
    """Links printed in the three editions before this date, so the same story does not lead two mornings in a row."""
    urls = set()
    for path in sorted(FOLDER.glob("????-??-??.json"))[-4:]:
        if path.stem < before:
            urls.update(s["url"] for i in json.loads(path.read_text(encoding="utf-8")).get("items", []) for s in i["sources"])
    return urls


def edition(config: dict[str, Any], found: tuple[list[dict[str, Any]], int, int], now: datetime, api_key: str) -> dict[str, Any]:
    items, ok, total = found
    date = now.date().isoformat()
    pool = shortlist(items, config, seen_urls(date))
    written = (ask_gemini(pool, config, api_key) if api_key and pool else None) or by_rules(pool, config)
    if written["writtenBy"] != "rules":
        add_diagrams(written["items"], api_key, pool)
    return {"date": date, "generatedAt": now.isoformat(timespec="seconds"), **written,
            "health": {"sourcesOk": ok, "sourcesTotal": total, "candidates": len(items), "shortlist": len(pool)}}


def is_ready(data: dict[str, Any], now: datetime, wants_ai: bool) -> bool:
    built = parse_time(data.get("generatedAt"))
    return bool(built and built.date() == now.date() and built.hour >= 6 and not (wants_ai and data.get("writtenBy") == "rules"))


def load_editions() -> list[dict[str, Any]]:
    """Every stored edition, oldest first."""
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("????-??-??.json"))]
