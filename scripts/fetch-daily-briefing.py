#!/usr/bin/env python3
"""Daily automated updater for AI & Macro Intelligence Briefing.

Dual-mode design (zero external Python packages required):
1. Default Free Zero-Key Mode:
   - Fetches live 12-asset cross-market quotes (US/TW indices, TSMC, NVDA, MU, BTC, US10Y, DXY, USD/TWD)
     from Yahoo Finance public chart API (with CoinGecko fallback for BTC).
   - Fetches and classifies latest 4-pillar headlines & YouTube creator drops via public RSS/Atom feeds.
   - Recomputes cross-asset divergence & macro alerts, appends dailyHistory, and rebuilds ai_digest.md.
2. Optional Gemini Deep Synthesis Mode (when GEMINI_API_KEY env var is set):
   - Synthesizes the live market snapshot + fresh intelligence wire into a structured Traditional Chinese
     daily/weekly executive brief via Gemini API (gemini-2.5-flash) and prepends or updates daily analysis.
   - Gracefully falls back to Zero-Key Mode if GEMINI_API_KEY is unset or quota is exceeded.
"""

from __future__ import annotations

import argparse
import email.utils
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from typing import Any

from briefing_lib import (
    TST,
    generate_ai_digest,
    load_briefing_data,
    now_tst_iso,
    save_briefing_data,
    today_tst,
)

USER_AGENT = "Mozilla/5.0 (compatible; AIMacroIntelBot/1.0; +https://github.com/JeffAPAC/ai-macro-intel-briefing)"

MARKET_UNIVERSE = [
    {"symbol": "^GSPC", "name": "標普 500", "category": "US Index", "fmt": "num"},
    {"symbol": "^IXIC", "name": "那斯達克", "category": "US Index", "fmt": "num"},
    {"symbol": "^DJI", "name": "道瓊工業", "category": "US Index", "fmt": "num"},
    {"symbol": "^SOX", "name": "費城半導體", "category": "Semis", "fmt": "num"},
    {"symbol": "^TWII", "name": "台股加權", "category": "Taiwan", "fmt": "num"},
    {"symbol": "2330.TW", "name": "台積電 (2330)", "category": "Semis", "fmt": "twd"},
    {"symbol": "NVDA", "name": "輝達 (NVDA)", "category": "AI Compute", "fmt": "usd"},
    {"symbol": "MU", "name": "美光 (MU)", "category": "Memory", "fmt": "usd"},
    {"symbol": "BTC-USD", "name": "比特幣 (BTC)", "category": "Crypto", "fmt": "usd0"},
    {"symbol": "^TNX", "name": "美債 10 年殖利率", "category": "Rates", "fmt": "pct"},
    {"symbol": "DX-Y.NYB", "name": "美元指數 (DXY)", "category": "FX", "fmt": "num2"},
    {"symbol": "TWD=X", "name": "美元／新台幣", "category": "FX", "fmt": "num3"},
]

RSS_FEEDS = [
    # 1. Power Core & Geopolitics
    {
        "pillar": "powerCore",
        "pillarLabel": "權力核心與政策",
        "url": "https://news.google.com/rss/search?q=(Trump+OR+BIS+OR+tariff)+AND+(chip+OR+semiconductor+OR+AI+OR+Fed)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "defaultTag": "[實質政策風向]",
        "limit": 4,
    },
    {
        "pillar": "powerCore",
        "pillarLabel": "權力核心與政策",
        "url": "https://news.google.com/rss/search?q=(Elon+Musk+OR+SpaceX+OR+xAI+OR+Starlink)+AND+(AI+OR+chip+OR+Grok)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "defaultTag": "[市場預期管理]",
        "limit": 3,
    },
    # 2. AI Frontier & Top Creators
    {
        "pillar": "aiFrontier",
        "pillarLabel": "AI 前沿突破",
        "url": "https://news.google.com/rss/search?q=(Anthropic+OR+OpenAI+OR+DeepMind+OR+DeepSeek+OR+Gemini)+AND+(agent+OR+model+OR+safety+OR+robot)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "defaultTag": "[AI前沿突破]",
        "limit": 5,
    },
    {
        "pillar": "aiFrontier",
        "pillarLabel": "AI 前沿突破",
        "url": "https://www.youtube.com/feeds/videos.xml?channel_id=UCNJ1Ymd5yFuUPtn21xtRbbw",  # AI Explained
        "defaultTag": "[頂尖 YT 觀點]",
        "sourceOverride": "YouTube · AI Explained",
        "limit": 2,
    },
    {
        "pillar": "aiFrontier",
        "pillarLabel": "AI 前沿突破",
        "url": "https://www.youtube.com/feeds/videos.xml?channel_id=UChpleBmo18P08aKCIgti38g",  # Matt Wolfe
        "defaultTag": "[頂尖 YT 觀點]",
        "sourceOverride": "YouTube · Matt Wolfe",
        "limit": 2,
    },
    {
        "pillar": "aiFrontier",
        "pillarLabel": "AI 前沿突破",
        "url": "https://www.dwarkesh.com/feed",  # Dwarkesh Patel official Substack/Podcast RSS
        "defaultTag": "[頂尖 KOL 觀點]",
        "sourceOverride": "Dwarkesh Podcast",
        "limit": 2,
    },
    # 3. Macro & Semis
    {
        "pillar": "macroTech",
        "pillarLabel": "總經與半導體",
        "url": "https://news.google.com/rss/search?q=(Federal+Reserve+OR+BOJ+OR+ECB+OR+Treasury+yield+OR+PCE)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "defaultTag": "[總經緊縮警報]",
        "limit": 4,
    },
    {
        "pillar": "macroTech",
        "pillarLabel": "總經與半導體",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote("(TSMC OR Nvidia OR Micron OR Broadcom OR 台積電 OR 輝達) when:3d") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
        "defaultTag": "[供應鏈動態]",
        "limit": 4,
    },
    # 4. Cross-Axis Governance & Compute Finance
    {
        "pillar": "crossAxis",
        "pillarLabel": "跨維度推演",
        "url": "https://news.google.com/rss/search?q=(AI+data+center+debt+OR+GPU+financing+OR+BIS+entity+list+OR+AI+regulation+lawsuit)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "defaultTag": "[跨維度訊號]",
        "limit": 3,
    },
]


def http_get(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, text/xml, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def format_price(value: float, fmt: str) -> str:
    if fmt == "twd":
        return f"NT${value:,.0f}"
    if fmt == "usd":
        return f"${value:,.2f}"
    if fmt == "usd0":
        return f"${value:,.0f}"
    if fmt == "pct":
        return f"{value:.2f}%"
    if fmt == "num3":
        return f"{value:.3f}"
    if fmt == "num2":
        return f"{value:,.2f}"
    return f"{value:,.2f}"


def format_change(value: float, is_bps: bool = False) -> str:
    if is_bps:
        bps = round(value * 100)
        return f"{bps:+d} bps"
    return f"{value:+.2f}%"


def quote_timestamp(value: Any) -> str | None:
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value, TST).isoformat(timespec="seconds")
    return None


def fetch_yahoo_quote(spec: dict[str, str]) -> dict[str, Any] | None:
    symbol = spec["symbol"]
    encoded = urllib.parse.quote(symbol, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?range=10d&interval=1d"
    try:
        raw = json.loads(http_get(url, timeout=10).decode("utf-8"))
        result = raw["chart"]["result"][0]
        meta = result.get("meta", {})
        closes = [
            c for c in result.get("indicators", {}).get("quote", [{}])[0].get("close", [])
            if c is not None
        ]
        if not closes:
            return None

        price = float(meta.get("regularMarketPrice") or closes[-1])
        prev_close = float(closes[-2]) if len(closes) >= 2 else float(meta.get("chartPreviousClose") or price)
        ref_5d = float(closes[-6]) if len(closes) >= 6 else None

        is_rate = spec["fmt"] == "pct"
        if is_rate:
            change_1d = round(price - prev_close, 4)
            change_5d = round(price - ref_5d, 4) if ref_5d is not None else None
        else:
            change_1d = round(((price - prev_close) / prev_close) * 100, 2) if prev_close else 0.0
            change_5d = round(((price - ref_5d) / ref_5d) * 100, 2) if ref_5d else None

        display_5d = format_change(change_5d, is_bps=is_rate) if change_5d is not None else "—"

        return {
            "symbol": symbol,
            "name": spec["name"],
            "category": spec["category"],
            "price": round(price, 3),
            "priceDisplay": format_price(price, spec["fmt"]),
            "change1d": change_1d,
            "change1dDisplay": format_change(change_1d, is_bps=is_rate),
            "change5d": change_5d,
            "change5dDisplay": display_5d,
            "quoteAsOf": quote_timestamp(meta.get("regularMarketTime")),
            "note": f"近 5 日 {display_5d}" if change_5d is not None else "5 日資料不足",
        }
    except Exception as exc:
        print(f"  [warn] Yahoo quote failed for {symbol}: {exc}", file=sys.stderr)
        return None


def fetch_coingecko_btc() -> dict[str, Any] | None:
    url = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd&include_24hr_change=true&include_last_updated_at=true"
    try:
        raw = json.loads(http_get(url, timeout=10).decode("utf-8"))
        btc = raw.get("bitcoin", {})
        price = float(btc["usd"])
        chg = round(float(btc.get("usd_24h_change", 0.0)), 2)
        return {
            "symbol": "BTC-USD",
            "name": "比特幣 (BTC)",
            "category": "Crypto",
            "price": round(price, 2),
            "priceDisplay": f"${price:,.0f}",
            "change1d": chg,
            "change1dDisplay": f"{chg:+.2f}%",
            "change5d": None,
            "change5dDisplay": "—",
            "quoteAsOf": quote_timestamp(btc.get("last_updated_at")),
            "note": "CoinGecko 即時現貨（24h）",
        }
    except Exception as exc:
        print(f"  [warn] CoinGecko BTC fallback failed: {exc}", file=sys.stderr)
        return None


def source_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    return timestamp if timestamp.tzinfo is not None else None


def refresh_live_market(existing_live: dict[str, Any]) -> tuple[dict[str, Any], int]:
    existing_by_sym = {item["symbol"]: item for item in existing_live.get("indices", [])}
    updated_indices: list[dict[str, Any]] = []
    live_hits = 0

    for spec in MARKET_UNIVERSE:
        quote = fetch_yahoo_quote(spec)
        if quote is None and spec["symbol"] == "BTC-USD":
            quote = fetch_coingecko_btc()

        previous = existing_by_sym.get(spec["symbol"])
        current_at = source_time((quote or {}).get("quoteAsOf"))
        previous_at = source_time((previous or {}).get("quoteAsOf"))
        if quote is not None and current_at is not None and (previous_at is None or current_at > previous_at):
            live_hits += 1
            updated_indices.append({**quote, "quoteStatus": "fetched"})
        elif previous is not None:
            status = "unchanged" if current_at is not None and current_at == previous_at else "cached"
            updated_indices.append({**previous, "quoteStatus": status})
        elif quote is not None:
            updated_indices.append({**quote, "quoteStatus": "unknown"})

    by_sym = {item["symbol"]: item for item in updated_indices if item["quoteStatus"] == "fetched"}
    nasdaq_5d = by_sym.get("^IXIC", {}).get("change5d")
    btc_5d = by_sym.get("BTC-USD", {}).get("change5d")
    spread = round(nasdaq_5d - btc_5d, 2) if nasdaq_5d is not None and btc_5d is not None else None

    us10y = by_sym.get("^TNX", {}).get("price")
    dxy = by_sym.get("DX-Y.NYB", {}).get("price")
    nvda_1d = by_sym.get("NVDA", {}).get("change1d")
    tsmc_1d = by_sym.get("2330.TW", {}).get("change1d")

    if spread is None:
        notes = ["本次缺少可比較的 5 日報價，暫不計算那斯達克與比特幣背離。"]
    else:
        notes = [f"近 5 日那斯達克 {nasdaq_5d:+.2f}% vs. 比特幣 {btc_5d:+.2f}%（背離 {spread:+.2f} 個百分點）。"]
    for value, label, fmt, unit in (
        (us10y, "美債 10Y", ".2f", "%"), (dxy, "美元指數", ".2f", ""),
        (nvda_1d, "輝達單日", "+.2f", "%"), (tsmc_1d, "台積電單日", "+.2f", "%"),
    ):
        if value is not None:
            notes.append(f"{label} {value:{fmt}}{unit}。")

    alerts = []
    if us10y is not None:
        if us10y >= 4.75:
            alerts.append({
                "level": "critical" if us10y >= 4.95 else "warning",
                "label": "美國 10 年期公債殖利率",
                "value": f"{us10y:.2f}%",
                "detail": "高於 4.75% 緊縮警戒線，持續壓抑高估值成長股與長天期債市定價",
            })
        else:
            alerts.append({
                "level": "info",
                "label": "美國 10 年期公債殖利率",
                "value": f"{us10y:.2f}%",
                "detail": "低於 4.75% 警戒水位，長債利率壓力暫緩",
            })

    if dxy is not None:
        if dxy >= 105.0:
            alerts.append({
                "level": "warning",
                "label": "美元指數 (DXY)",
                "value": f"{dxy:.2f}",
                "detail": "強勢美元壓抑非美貨幣與加密風險資產流動性",
            })
        else:
            alerts.append({
                "level": "info",
                "label": "美元指數 (DXY)",
                "value": f"{dxy:.2f}",
                "detail": "美元指數回穩，新興市場匯率壓力減輕",
            })

    if spread is not None:
        alerts.append({
            "level": "critical" if abs(spread) >= 5.0 else "warning",
            "label": "那指 vs. 比特幣 5 日背離",
            "value": f"{spread:+.2f} pp",
            "detail": "追蹤科技股與高流動性敏感資產之間的跨市場定價裂口",
        })

    coverage = dict.fromkeys(("fetched", "unchanged", "cached", "unknown", "missing"), 0)
    for item in updated_indices:
        coverage[item["quoteStatus"]] += 1
    coverage["missing"] = len(MARKET_UNIVERSE) - len(updated_indices)
    return (
        {
            "updatedAt": now_tst_iso() if live_hits else existing_live.get("updatedAt"),
            "status": f"{'fetched' if live_hits else 'cached'} ({live_hits}/{len(MARKET_UNIVERSE)} quotes)",
            "quoteCoverage": coverage,
            "divergenceNote": "".join(notes),
            "indices": updated_indices,
            "alerts": alerts,
        },
        live_hits,
    )


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def classify_signal_tag(title: str, default_tag: str) -> str:
    lower = title.lower()
    if any(k in lower for k in ["bis", "entity list", "ban", "tariff", "sanction", "lawsuit", "injunction", "act"]):
        return "[實質政策風向]"
    if any(k in lower for k in ["fed", "rate", "boj", "ecb", "pce", "cpi", "yield", "treasury", "升息", "央行"]):
        return "[總經緊縮警報]"
    if any(k in lower for k in ["agent", "model", "gemini", "openai", "anthropic", "deepseek", "robot", "duplex"]):
        return "[AI前沿突破]"
    if any(k in lower for k in ["tsmc", "nvidia", "micron", "broadcom", "fab", "hbm", "台積電", "輝達", "美光"]):
        return "[供應鏈動態]"
    if any(k in lower for k in ["debt", "loan", "financing", "lease", "billion", "bond"]):
        return "[算力金融化]"
    return default_tag


def parse_pub_date(raw: str | None) -> str:
    if not raw:
        return today_tst()
    raw = raw.strip()
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        return dt.astimezone(TST).strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.astimezone(TST).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return raw[:16]


def fetch_rss_items(feed: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        xml_bytes = http_get(feed["url"], timeout=10)
        root = ET.fromstring(xml_bytes)
    except Exception as exc:
        print(f"  [warn] Feed failed ({feed['url'][:60]}...): {exc}", file=sys.stderr)
        return items

    # RSS 2.0 <item>
    rss_nodes = root.findall(".//item")
    if rss_nodes:
        for node in rss_nodes[: feed["limit"]]:
            title = clean_text(node.findtext("title"))
            link = clean_text(node.findtext("link"))
            pub = parse_pub_date(node.findtext("pubDate"))
            source = feed.get("sourceOverride") or clean_text(node.findtext("source")) or "Google News"
            desc = clean_text(node.findtext("description"))
            if " - " in title and source == "Google News":
                parts = title.rsplit(" - ", 1)
                if len(parts[1]) <= 40:
                    title, source = parts[0].strip(), parts[1].strip()
            if not title or not link:
                continue
            items.append({
                "id": f"rss-{abs(hash(link)) % 10_000_000}",
                "pillar": feed["pillar"],
                "pillarLabel": feed["pillarLabel"],
                "signalTag": classify_signal_tag(title, feed["defaultTag"]),
                "title": title,
                "source": source,
                "publishedAt": pub,
                "url": link,
                "summary": desc[:160] if desc and desc != title else f"來源：{source}（每日自動監測雷達收錄）",
            })
        return items

    # Atom <entry> (e.g., YouTube feeds)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    atom_nodes = root.findall(".//atom:entry", ns)
    for node in atom_nodes[: feed["limit"]]:
        title = clean_text(node.findtext("atom:title", default="", namespaces=ns))
        link_el = node.find("atom:link", ns)
        link = link_el.attrib.get("href", "") if link_el is not None else ""
        pub = parse_pub_date(node.findtext("atom:published", default="", namespaces=ns))
        source = feed.get("sourceOverride") or "YouTube"
        if not title or not link:
            continue
        items.append({
            "id": f"yt-{abs(hash(link)) % 10_000_000}",
            "pillar": feed["pillar"],
            "pillarLabel": feed["pillarLabel"],
            "signalTag": feed["defaultTag"],
            "title": title,
            "source": source,
            "publishedAt": pub,
            "url": link,
            "summary": f"{source} 最新發布影音追蹤，建議搭配關鍵字檢索重點觀點。",
        })
    return items


def refresh_daily_wire(existing_wire: dict[str, Any]) -> tuple[dict[str, Any], int]:
    collected: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for feed in RSS_FEEDS:
        for item in fetch_rss_items(feed):
            norm = re.sub(r"\W+", "", item["title"].lower())[:48]
            if norm and norm not in seen_titles:
                seen_titles.add(norm)
                collected.append(item)

    if not collected:
        return existing_wire, 0

    collected.sort(key=lambda x: x.get("publishedAt", ""), reverse=True)
    trimmed = collected[:24]
    return (
        {
            "updatedAt": now_tst_iso(),
            "totalItems": len(trimmed),
            "items": trimmed,
        },
        len(trimmed),
    )


def maybe_synthesize_gemini_daily(
    live_market: dict[str, Any],
    daily_wire: dict[str, Any],
    api_key: str,
) -> dict[str, Any] | None:
    """Optionally synthesize a crisp Traditional Chinese daily AI pulse using Gemini API."""
    if not api_key:
        return None

    market_lines = [
        f"- {i['name']} ({i['symbol']}): {i['priceDisplay']} (1D: {i['change1dDisplay']}, 5D: {i['change5dDisplay']})"
        for i in live_market.get("indices", [])
    ]
    wire_lines = [
        f"- [{w['pillarLabel']}]{w['signalTag']} {w['title']} ({w['source']}, {w['publishedAt']})"
        for w in daily_wire.get("items", [])[:18]
    ]

    prompt = (
        "你是華爾街與矽谷一線情報分析師。請根據以下最新即時市場報價與四維新聞快訊，"
        "產出一段繁體中文 JSON（不要包含 markdown fence），格式如下：\n"
        '{"headline": "一句話總結今日跨市場與AI核心張力（35字內）", '
        '"takeaways": ["重點1（60字內，含具體數字）", "重點2", "重點3"], '
        '"riskMeter": "高警戒|中高警戒|中性偏多|分化震盪", '
        '"watchNext": "未來 24-48 小時最關鍵的一個驗證指標（50字內）"}\n\n'
        "【即時市場】\n" + "\n".join(market_lines) + "\n\n【最新四維快訊】\n" + "\n".join(wire_lines)
    )

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={urllib.parse.quote(api_key)}"
    )
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        if isinstance(parsed, dict) and parsed.get("headline"):
            parsed["generatedAt"] = now_tst_iso()
            parsed["model"] = "gemini-2.5-flash"
            return parsed
    except Exception as exc:
        print(f"  [warn] Optional Gemini synthesis skipped: {exc}", file=sys.stderr)
    return None


def append_daily_history(
    history: list[dict[str, Any]],
    live_market: dict[str, Any],
    wire_count: int,
) -> list[dict[str, Any]]:
    today = today_tst()
    by_sym = {i["symbol"]: i for i in live_market.get("indices", []) if i.get("quoteStatus") == "fetched"}
    fields = {
        "sp500": "^GSPC", "nasdaq": "^IXIC", "tsmc": "2330.TW", "taiex": "^TWII",
        "nvda": "NVDA", "btc": "BTC-USD", "us10y": "^TNX", "dxy": "DX-Y.NYB",
    }
    entry = {**next((h for h in history if h.get("date") == today), {}), "date": today}
    as_of = dict(entry.get("quoteAsOf") or {})
    updated = False
    for key, symbol in fields.items():
        quote = by_sym.get(symbol, {})
        candidate = source_time(quote.get("quoteAsOf"))
        saved = source_time(as_of.get(key))
        if quote.get("price") is not None and candidate is not None and (saved is None or candidate > saved):
            entry[key] = quote["price"]
            as_of[key] = quote["quoteAsOf"]
            updated = True
    if not updated:
        return history
    entry["quoteAsOf"] = as_of
    if wire_count or "wireCount" not in entry:
        entry["wireCount"] = wire_count
    filtered = [h for h in history if h.get("date") != today]
    filtered.append(entry)
    filtered.sort(key=lambda x: x["date"])
    return filtered[-45:]


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily updater for AI & Macro Intel Briefing")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and print summary without writing files")
    parser.add_argument("--offline", action="store_true", help="Skip network calls and rebuild ai_digest.md only")
    parser.add_argument("--no-gemini", action="store_true", help="Disable optional GEMINI_API_KEY synthesis")
    args = parser.parse_args()

    data = load_briefing_data()

    if args.offline:
        print("[offline] Skipping network fetches; rebuilding ai_digest.md.")
        if not args.dry_run:
            generate_ai_digest(data)
        return 0

    print("[1/3] Refreshing live 12-asset cross-market pulse...")
    live_market, market_hits = refresh_live_market(data.get("liveMarket", {}))
    print(f"      Fetched {market_hits}/{len(MARKET_UNIVERSE)} live market quotes.")

    print("[2/3] Refreshing 4-pillar daily intelligence & YouTube RSS wire...")
    daily_wire, wire_hits = refresh_daily_wire(data.get("dailyWire", {}))
    print(f"      Collected {wire_hits} deduplicated daily intelligence items.")

    gemini_key = "" if args.no_gemini else os.environ.get("GEMINI_API_KEY", "").strip()
    gemini_pulse = None
    if gemini_key and market_hits == len(MARKET_UNIVERSE) and wire_hits:
        print("[3/3] GEMINI_API_KEY detected — generating AI daily synthesis...")
        gemini_pulse = maybe_synthesize_gemini_daily(live_market, daily_wire, gemini_key)
        if gemini_pulse:
            print(f"      Synthesized daily headline: {gemini_pulse['headline']}")
    elif gemini_key:
        print("[3/3] Skipping Gemini synthesis because today's source refresh is incomplete.")
    else:
        print("[3/3] Running in Zero-Key Mode (set GEMINI_API_KEY secret to enable AI daily synthesis).")

    data["liveMarket"] = live_market
    data["dailyWire"] = daily_wire
    if gemini_pulse:
        data["dailySynthesis"] = gemini_pulse
    else:
        data.pop("dailySynthesis", None)
    if market_hits:
        data["dailyHistory"] = append_daily_history(
            data.get("dailyHistory", []), live_market, wire_hits,
        )
    data["meta"]["lastUpdated"] = now_tst_iso()
    data["meta"]["totalEditions"] = len(data.get("editions", []))
    data["meta"]["updateMode"] = "gemini-enhanced-live" if gemini_pulse else "zero-key-live"

    if args.dry_run:
        print("[dry-run] Complete. No files modified.")
        print(f"          Divergence note: {live_market.get('divergenceNote')}")
        return 0

    save_briefing_data(data)
    digest = generate_ai_digest(data)
    print(f"Saved src/data/briefing.js and src/data/ai_digest.md ({len(digest.encode('utf-8'))} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
