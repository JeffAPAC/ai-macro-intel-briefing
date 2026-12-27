"""News: read feeds, attribute headlines to people, and merge duplicate coverage."""

from __future__ import annotations

import email.utils
import hashlib
import html
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

from .net import http_get
from .store import TST, parse_time

LOOKBACK = {"voices": timedelta(hours=24), "stories": timedelta(hours=24), "creators": timedelta(days=7)}
ATOM = "{http://www.w3.org/2005/Atom}"
LOCALES = {"zh": "hl=zh-TW&gl=TW&ceid=TW:zh-Hant", "en": "hl=en-US&gl=US&ceid=US:en"}

# A headline counts as a statement only when a speech verb sits right next to the name:
# 「黃仁勳年終信向員工致歉」 yes, 「送交川普簽署 中國呼籲…」 no.
SPEECH_ZH = re.compile(
    r"^\s*[：:]|^[^，。！？；、：:\s|｜]{0,10}?(?:表示|指出|稱|宣布|宣稱|坦言|直言|喊|警告|警示|預言|預測|預告|認為|強調|回應|受訪|"
    r"(?<!對)(?<!會)談|透露|發文|貼文|致歉|道歉|呼籲|籲|痛批|批評|狠批|嗆|怒|承認|認錯|看好|看壞|否認|證實|承諾|保證|親曝|自曝|鬆口|誓言|說)")
VERBS_EN = (r"(?:says?|said|warns?|tells?|told|calls|predicts?|slams?|defends?|announces?|urges?|vows?|admits?|apologi[sz]es?|"
            r"denies|confirms?|claims?|insists?|suggests?|posts|tweets?|testifies|argues?|thinks|believes|wants|backs|rejects|sees)")
SPEECH_EN = re.compile(rf"^(?:['’]s)?\W{{0,2}}(?:[\w’'.-]+\s+){{0,3}}?{VERBS_EN}\b|^:\s*[\"“‘']", re.I)
SPEECH_EN_BEFORE = re.compile(r"\b(?:says|said|per|according to)\s+(?:[\w’'.-]+\s+){0,4}$", re.I)


def google_news(query: str, lang: str, days: int = 1) -> str:
    return f"https://news.google.com/rss/search?q={urllib.parse.quote(f"{query} when:{days}d")}&{LOCALES[lang]}"


def clean(raw: str | None) -> str:
    text = re.sub(r"<[^>]+>", " ", html.unescape(raw or ""))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def published(raw: str | None) -> str | None:
    try:
        moment = email.utils.parsedate_to_datetime((raw or "").strip())
    except (TypeError, ValueError, IndexError):
        found = parse_time((raw or "").strip())
        return found.isoformat(timespec="seconds") if found else None
    return moment.astimezone(TST).isoformat(timespec="seconds") if moment.tzinfo else None


def is_web_url(url: str) -> bool:
    return urllib.parse.urlsplit(url).scheme in ("http", "https")


def make_item(title: str, url: str, source: str, stamp: str | None, lang: str) -> dict[str, Any] | None:
    title = re.sub(r"\s*President DONALD J\. TRUMP\s*$", "", title)  # his signature under every post
    # Google News appends " - Publisher" to every title.
    for suffix in (f" - {source}", f" | {source}", f"｜{source}"):
        if source and title.endswith(suffix):
            title = title[: -len(suffix)].strip()
    # Site section names, such as "｜ 國際要聞 ｜ 全球".
    title = re.sub(r"(?:\s*[|｜]\s*[^|｜]{1,14})+$", "", title)
    title = re.sub(r"(?:\s*-\s*[\u4e00-\u9fff\d]{2,6})+$", "", title)
    if not title or not stamp or not is_web_url(url):
        return None
    return {"id": hashlib.sha1(url.encode()).hexdigest()[:10], "title": title, "url": url,
            "source": source or "Google News", "publishedAt": stamp, "lang": lang}


def parse_feed(raw: bytes, source: str = "", lang: str = "en") -> list[dict[str, Any]]:
    root = ET.fromstring(raw)
    items = []
    for node in root.iter("item"):
        title = clean(node.findtext("title"))
        if not title or title.lower().startswith("[no title]"):  # posts carry their text in the body
            body = clean(node.findtext("description"))
            title = body[:180] + ("…" if len(body) > 180 else "")
        items.append(make_item(title, clean(node.findtext("link")), source or clean(node.findtext("source")),
                               published(node.findtext("pubDate")), lang))
    for node in root.iter(f"{ATOM}entry"):
        links = node.findall(f"{ATOM}link")
        link = next((e for e in links if e.get("rel", "alternate") == "alternate"), None)
        items.append(make_item(clean(node.findtext(f"{ATOM}title")), link.get("href", "") if link is not None else "",
                               source, published(node.findtext(f"{ATOM}published") or node.findtext(f"{ATOM}updated")), lang))
    return [item for item in items if item]


def fetch_feed(url: str, source: str = "", lang: str = "en") -> list[dict[str, Any]] | None:
    """Items, or None when the feed could not be read (an empty feed is a valid answer)."""
    try:
        return parse_feed(http_get(url), source, lang)
    except Exception as exc:
        print(f"  [warn] feed {url[:90]}: {exc}", file=sys.stderr)
        return None


def shown(item: dict[str, Any]) -> str:
    """The title as readers see it."""
    return item.get("titleZh") or item["title"]


def recent(items: list[dict[str, Any]], now: datetime, window: timedelta) -> list[dict[str, Any]]:
    return [i for i in items if (at := parse_time(i["publishedAt"])) and now - window <= at <= now + timedelta(minutes=5)]


def allowed(items: list[dict[str, Any]], rules: dict[str, Any]) -> list[dict[str, Any]]:
    """Drop content farms and stock-tip headlines listed in config/feeds.json."""
    sources = {s.lower() for s in rules.get("blockedSources", [])}
    phrases = [p.lower() for p in rules.get("blockedPhrases", [])]
    return [i for i in items if i["source"].lower() not in sources and not any(p in i["title"].lower() for p in phrases)]


def tokens(title: str) -> set[str]:
    """Latin words plus Chinese character pairs, so both languages can be compared."""
    lowered = title.lower()
    words = {w for w in re.findall(r"[a-z0-9.%]+", lowered) if len(w) > 2}
    for run in re.findall(r"[\u4e00-\u9fff]+", lowered):
        words.update(run[i: i + 2] for i in range(len(run) - 1))
    return words


def similarity(a: str, b: str) -> float:
    left, right = tokens(a), tokens(b)
    return len(left & right) / len(left | right) if left | right else 0.0


def merge_coverage(items: list[dict[str, Any]], preferred: list[str] = (), threshold: float = 0.34) -> list[dict[str, Any]]:
    """Group headlines about the same event; the number of outlets is the signal of importance.

    The group shows its most preferred outlet's headline, or the newest when none is on the list."""
    clusters: list[dict[str, Any]] = []
    for item in sorted(items, key=lambda i: i["publishedAt"], reverse=True):
        words = tokens(item["title"])
        for cluster in clusters:
            union = len(words | cluster["words"])
            if union and len(words & cluster["words"]) / union >= threshold:
                cluster["items"].append(item)
                break
        else:
            clusters.append({"items": [item], "words": words})
    rank = {name.lower(): place for place, name in enumerate(preferred)}
    merged = []
    for cluster in clusters:
        lead = min(cluster["items"], key=lambda i: rank.get(i["source"].lower(), len(rank)))
        others = dict.fromkeys(i["source"] for i in cluster["items"] if i["source"] != lead["source"])
        merged.append({**lead, "outlets": [lead["source"], *others]})
    return merged


def find_alias(title: str, aliases: list[str]) -> tuple[int, int] | None:
    """Start and end of the first alias in the title. Latin names must be whole words."""
    spans = []
    for alias in aliases:
        pattern = rf"\b{re.escape(alias)}\b" if alias.isascii() else re.escape(alias)
        if found := re.search(pattern, title, re.I):
            spans.append(found.span())
    return min(spans) if spans else None


def classify(title: str, aliases: list[str]) -> str | None:
    """'statement' when the person is the one speaking, 'coverage' when only named, None when absent."""
    span = find_alias(title, aliases)
    if span is None:
        return None
    before, after = title[: span[0]], title[span[1]:]
    spoke = SPEECH_ZH.search(after) if not title[span[0]: span[1]].isascii() else (
        SPEECH_EN.search(after) or SPEECH_EN_BEFORE.search(before))
    return "statement" if spoke else "coverage"


def fetch_voice(person: dict[str, Any], rules: dict[str, Any], now: datetime) -> tuple[dict[str, Any], int, int]:
    """One person's last 24 hours. Returns (voice, feeds read, feeds tried)."""
    plan = [(google_news(person["queryZh"], "zh"), "", "zh", False)]
    if person.get("queryEn"):
        plan.append((google_news(person["queryEn"], "en"), "", "en", False))
    if person.get("primaryFeed"):
        plan.append((person["primaryFeed"], person["primaryLabel"], "en", True))
    named, primary, ok = [], [], 0
    for url, source, lang, is_primary in plan:
        found = fetch_feed(url, source, lang)
        if found is None:
            continue
        ok += 1
        for item in allowed(recent(found, now, LOOKBACK["voices"]), rules):
            if is_primary:
                primary.append({**item, "kind": "primary"})
            elif kind := classify(item["title"], person["aliases"]):
                named.append({**item, "kind": kind})
    # An original post matters here only when it touches markets, policy or AI.
    primary = [p for p in primary if find_alias(p["title"], person.get("primaryKeywords", []))]
    merged = merge_coverage(named, rules.get("preferredSources", []))
    merged.sort(key=lambda i: (i["kind"] == "statement", i["lang"] == "zh", len(i["outlets"]), i["publishedAt"]), reverse=True)
    primary = [{**p, "outlets": [p["source"]]} for p in primary]
    voice = {key: person[key] for key in ("id", "group", "name", "nameEn", "role")}
    voice["mentions"] = len({(i["source"], i["title"]) for i in named}) + len(primary)
    said = [i for i in merged if i["kind"] == "statement"][:3]
    context = [i for i in merged if i["kind"] == "coverage"][: 1 if said or primary else 2]
    voice["items"] = primary[:2] + said + context
    return voice, ok, len(plan)


def fetch_voices(people: list[dict[str, Any]], rules: dict[str, Any], now: datetime) -> tuple[list[dict[str, Any]], int, int]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda p: fetch_voice(p, rules, now), people))
    return [r[0] for r in results], sum(r[1] for r in results), sum(r[2] for r in results)


def fetch_stories(config: dict[str, Any], people: list[dict[str, Any]], now: datetime) -> tuple[list[dict[str, Any]], int, int]:
    def load(feed: dict[str, Any]) -> list[dict[str, Any]] | None:
        url = feed.get("url") or google_news(feed["query"], feed["lang"])
        found = fetch_feed(url, feed.get("source", ""), feed["lang"])
        if found is None:
            return None
        window = LOOKBACK["creators" if feed["topic"] == "creators" else "stories"]
        return [{**item, "topic": feed["topic"]} for item in allowed(recent(found, now, window), config)]

    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded = list(pool.map(load, config["feeds"]))
    items = [item for feed in loaded if feed for item in feed]
    stories = merge_coverage([i for i in items if i["topic"] != "creators"], config.get("preferredSources", []))
    for story in stories:
        story["people"] = [p["id"] for p in people if find_alias(story["title"], p["aliases"])]
    stories.sort(key=lambda s: story_score(s, now), reverse=True)
    creators = sorted((i for i in items if i["topic"] == "creators" and "/shorts/" not in i["url"]),
                      key=lambda i: i["publishedAt"], reverse=True)
    newest = {c["source"]: c for c in reversed(creators)}.values()  # one per creator
    creators = [{**c, "outlets": [c["source"]], "people": []} for c in newest]
    return pick_stories(stories) + creators, sum(f is not None for f in loaded), len(loaded)


def story_score(story: dict[str, Any], now: datetime) -> float:
    age_hours = (now - parse_time(story["publishedAt"])).total_seconds() / 3600
    return min(len(story["outlets"]), 10) * 2 + len(story["people"]) + (6 if story["lang"] == "zh" else 0) - age_hours / 12


def pick_stories(ranked: list[dict[str, Any]], per_topic: int = 7) -> list[dict[str, Any]]:
    kept: dict[str, int] = {}
    chosen = []
    for story in ranked:
        if kept.get(story["topic"], 0) < per_topic:
            kept[story["topic"]] = kept.get(story["topic"], 0) + 1
            chosen.append(story)
    return chosen


def for_ai(voices: list[dict[str, Any]], stories: list[dict[str, Any]], rules: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The voices and stories Gemini may read for the summary. 經濟日報 (and the rest of the UDN group) forbids AI use of
    its content; 工商時報, 中時 and 自由時報 block AI crawlers (noAiSources in config/feeds.json): the page still lists their headlines."""
    skip = {s.lower() for s in rules.get("noAiSources", [])}
    voices = [{**v, "items": [i for i in v["items"] if i["source"].lower() not in skip]} for v in voices]
    return voices, [s for s in stories if s["source"].lower() not in skip]
