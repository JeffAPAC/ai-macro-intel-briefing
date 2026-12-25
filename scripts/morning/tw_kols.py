"""Fetch and archive latest YouTube uploads for tracked Taiwanese finance KOLs."""

from __future__ import annotations

import email.utils
import html
import re
import sys
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime
from typing import Any

from .net import http_get
from .store import TST, TW_KOLS_JS, write_js

ATOM_NS = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/"}
SKIP_DESC_WORDS = (
    "打賞", "業配", "優惠碼", "訂閱", "折扣碼", "粉絲專頁",
    "line@", "會員專線", "ecpay", "pressplay", "http", "免責聲明",
)


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_pub_date(raw: str | None, fallback_date: str) -> str:
    if not raw:
        return fallback_date
    raw = raw.strip()
    try:
        return email.utils.parsedate_to_datetime(raw).astimezone(TST).strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(TST).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return raw[:16]


def classify_topic(title: str, desc: str = "") -> str:
    title_l = title.lower()
    body_l = f"{title} {desc[:240]}".lower()
    if any(k in title_l for k in ("量子", "資安", "pqc", "晶片禁令", "出口法案", "監管", "關稅")):
        return "資安與政策"
    if any(k in title_l for k in ("0050", "etf", "配息", "高股息", "00878", "vt", "退休", "部位", "信念", "00881")):
        return "ETF與配置"
    if any(k in title_l for k in ("央行", "升息", "降息", "fed", "聯準會", "美債", "房市", "通膨", "製造業", "景氣", "pce", "大漲價")):
        return "總經與央行"
    if any(k in title_l for k in ("台積電", "abf", "記憶體", "美光", "費半", "台股", "外資", "網通", "國巨", "低軌", "台塑", "南亞", "啟碁")):
        return "台股與半導體"
    if any(k in title_l for k in ("輝達", "nvidia", "anthropic", "claude", "openai", "grok", "spacex", "美股", "科技股", "fsd")) or re.search(r"\bai\b", title_l) or ("ai" in title_l and any(c in title_l for c in ("算力", "紅利", "泡沫", "代理", "模型", "晶片"))):
        return "美股與AI"
    if any(k in body_l for k in ("後量子", "資安", "crowdstrike", "cloudflare", "出口管制")):
        return "資安與政策"
    if any(k in body_l for k in ("聯準會", "升息", "央行", "製造業", "資本支出")):
        return "總經與央行"
    if any(k in body_l for k in ("台積電", "半導體", "台股")):
        return "台股與半導體"
    return "市場綜合"


def clean_summary(desc: str, fallback: str) -> str:
    if not desc:
        return fallback
    lines: list[str] = []
    for raw_line in desc.splitlines():
        line = clean_text(raw_line)
        if len(line) < 6:
            continue
        low = line.lower()
        if any(w in low for w in SKIP_DESC_WORDS):
            continue
        lines.append(line)
        if len(" ｜ ".join(lines)) >= 150:
            break
    summary = " ｜ ".join(lines)[:180].strip()
    return summary if len(summary) >= 12 else fallback


def video_id(link: str) -> str:
    """The same id for the same video on every run. hash() changes with each Python process, which rewrote every id daily."""
    return f"twkol-{zlib.crc32(link.encode()) % 10_000_000}"


def fetch_channel_entries(profile: dict[str, Any], now: datetime, limit: int = 4) -> list[dict[str, Any]]:
    cid = profile.get("channelId")
    if not cid:
        return []
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
    xml_bytes = http_get(rss_url, timeout=12)
    root = ET.fromstring(xml_bytes)
    fallback_date = now.strftime("%Y-%m-%d %H:%M")

    items: list[dict[str, Any]] = []
    for entry in root.findall("a:entry", ATOM_NS)[:limit]:
        title = clean_text(entry.findtext("a:title", default="", namespaces=ATOM_NS))
        link_el = entry.find("a:link", ATOM_NS)
        link = link_el.attrib.get("href", "") if link_el is not None else ""
        pub = parse_pub_date(entry.findtext("a:published", default="", namespaces=ATOM_NS), fallback_date)
        desc = entry.findtext("m:group/m:description", default="", namespaces=ATOM_NS) or ""
        if not title or not link:
            continue
        items.append({
            "id": video_id(link),
            "kolId": profile["id"],
            "kolName": profile["name"],
            "category": profile.get("category", "macro"),
            "categoryLabel": profile.get("categoryLabel", ""),
            "topicTag": classify_topic(title, desc),
            "title": title,
            "publishedAt": pub,
            "url": link,
            "summary": clean_summary(desc, f"{profile['name']} 最新上架影片，點擊前往 YouTube 收看完整解讀。"),
            "isShort": "/shorts/" in link,
        })
    return items


def refresh(config: dict[str, Any], previous: dict[str, Any], now: datetime) -> tuple[dict[str, Any], int, int]:
    """Fetch latest YouTube videos for all configured Taiwanese finance KOLs and merge with rolling archive."""
    profiles = config.get("profiles", [])
    fetched: list[dict[str, Any]] = []
    ok_channels = 0

    for profile in profiles:
        try:
            entries = fetch_channel_entries(profile, now)
            if entries:
                ok_channels += 1
                fetched.extend(entries)
        except Exception as exc:
            print(f"  [warn] TW KOL RSS failed for {profile.get('name')}: {exc}", file=sys.stderr)

    merged_by_url = {v["url"]: v for v in previous.get("recentVideos", []) if v.get("url")}
    for video in fetched:
        merged_by_url[video["url"]] = video

    merged = sorted(merged_by_url.values(), key=lambda x: x.get("publishedAt", ""), reverse=True)[:60]
    payload = {
        "updatedAt": now.strftime("%Y-%m-%d %H:%M TST"),
        "periodNote": config.get("periodNote", ""),
        "stanceReview": config.get("stanceReview", {}),
        "consensusSummary": config.get("consensusSummary", {}),
        "profiles": profiles,
        "recentVideos": merged,
        "health": {"channelsOk": ok_channels, "channelsTotal": len(profiles), "fetchedCount": len(fetched)},
    }
    return payload, ok_channels, len(profiles)


def write(payload: dict[str, Any]) -> None:
    write_js(TW_KOLS_JS, "TW_KOLS_DATA", payload)
