"""Write every output: page data, Markdown digest, dated archive, RSS and history."""

from __future__ import annotations

import json
import re
from datetime import datetime
from email.utils import format_datetime
from typing import Any
from xml.sax.saxutils import escape

from .market import confirmed
from .news import shown
from .store import ARCHIVE_DIR, DAILY_JS, DIGEST_MD, FEED_XML, HISTORY_JSON, README_MD, SITE_URL, parse_time, write_js

HISTORY_FIELDS = {"sp500": "^GSPC", "nasdaq": "^IXIC", "tsmc": "2330.TW", "taiex": "^TWII",
                  "nvda": "NVDA", "btc": "BTC-USD", "us10y": "^TNX", "dxy": "DX-Y.NYB"}
KIND_LABEL = {"primary": "本人貼文", "statement": "發言", "coverage": "相關報導"}


def md(text: str) -> str:
    """Keep headline punctuation from turning into Markdown."""
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("[", "\\[").replace("]", "\\]").replace("*", "\\*").replace("<", "&lt;")


def digest(day: dict[str, Any], links: bool = True) -> str:
    """The brief as Markdown. Without links it stays small enough for an AI assistant to read in one go."""
    def title(item: dict[str, Any]) -> str:
        text = md(" ".join(shown(item).split()))  # a post can have paragraphs, a list item cannot
        return f"[{text}]({item['url']})" if links else text

    lines = [f"# {day['date']} 醒來就知道", "", f"**{md(day['headline'])}**", "",
             f"更新：{day['generatedAt'][:16].replace('T', ' ')}（台灣時間）· [看網頁版]({SITE_URL})", "", "## 昨晚總結", "", md(day["summary"]).replace("\n", "\n\n"), "", "## 數字與重點", ""]
    lines += [f"- **{md(b['label'])}**：{md(b['text'])}" for b in day["brief"]]
    if day.get("watch"):
        lines.append(f"- **今天留意**：{md(day['watch'])}")
    lines += ["", "## 誰說話了", ""]
    active = [v for v in day["voices"] if v["items"]]
    for voice in active:
        lines.append(f"### {voice['name']}（{voice['role']}）")
        if voice.get("note"):
            lines.append(md(voice["note"]))
        lines += [f"- {KIND_LABEL[i['kind']]}：{title(i)}（{md(i['source'])}，{i['publishedAt'][5:16].replace('T', ' ')}）"
                  for i in voice["items"]]
        lines.append("")
    quiet = [v["name"] for v in day["voices"] if not v["items"]]
    if quiet:
        lines += [f"過去 24 小時沒有新消息：{'、'.join(quiet)}。", ""]
    lines += ["## 行情", "", "| 項目 | 價格 | 單日 | 五日 | 報價時間 |", "| :-- | --: | --: | --: | :-- |"]
    lines += [f"| {q['name']} | {q['priceDisplay']} | {q['change1dDisplay']} | {q['change5dDisplay']} | "
              f"{(q.get('quoteAsOf') or '未知')[5:16].replace('T', ' ')}{'（沿用舊值）' if q['status'] == 'cached' else ''} |"
              for q in day["market"]["quotes"]]
    lines += ["", "## 新聞", ""]
    lines += [f"- {title(s)}（{len(s['outlets'])} 家：{md('、'.join(s['outlets'][:3]))}）"
              for s in day["stories"]]
    lines += ["", "自動彙整公開新聞與行情，非投資建議。", ""]
    return "\n".join(lines)


def update_history(history: list[dict[str, Any]], day: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per Taiwan date. A re-run may add newer quotes but never replaces a value with an older one."""
    entry = dict(next((h for h in history if h["date"] == day["date"]), {"date": day["date"]}))
    stamps = dict(entry.get("quoteAsOf") or {})
    quotes = confirmed(day["market"]["quotes"])
    for field, symbol in HISTORY_FIELDS.items():
        quote = quotes.get(symbol)
        at = parse_time((quote or {}).get("quoteAsOf"))
        saved = parse_time(stamps.get(field))
        if quote and at and (saved is None or at > saved):
            entry[field], stamps[field] = quote["price"], quote["quoteAsOf"]
    entry.update({"quoteAsOf": stamps, "headline": day["headline"], "summary": day["summary"], "brief": day["brief"],
                  "tiles": day.get("tiles", []), "generatedAt": day["generatedAt"]})
    rows = [h for h in history if h["date"] != day["date"]] + [entry]
    return sorted(rows, key=lambda h: h["date"])[-90:]


def rss(history: list[dict[str, Any]]) -> str:
    """RSS 2.0 with the self link and build date that feed validators and readers look for."""
    items = []
    entries = [h for h in reversed(history) if h.get("headline")][:14]
    for entry in entries:
        body = f"<p>{escape(entry.get('summary', '')).replace(chr(10), '<br>')}</p>" + "".join(f"<p><b>{escape(b['label'])}</b>：{escape(b['text'])}</p>" for b in entry["brief"])
        link = f"{SITE_URL}daily/{entry['date']}.html"
        items.append(f"<item><title>{escape(entry['date'] + '｜' + entry['headline'])}</title><link>{link}</link>"
                     f"<guid isPermaLink=\"false\">morning-{entry['date']}</guid>"
                     f"<pubDate>{format_datetime(datetime.fromisoformat(entry['generatedAt']))}</pubDate>"
                     f"<description>{escape(body)}</description></item>")
    built = f"<lastBuildDate>{format_datetime(datetime.fromisoformat(entries[0]['generatedAt']))}</lastBuildDate>" if entries else ""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>醒來就知道</title>'
            f"<link>{SITE_URL}</link><description>一覺醒來，隔夜美股、名人發言、台股盤前、AI 新技術與台灣房市一次看完。</description>"
            f'<language>zh-TW</language><atom:link href="{SITE_URL}feed.xml" rel="self" type="application/rss+xml"/>{built}\n'
            + "\n".join(items) + "\n</channel></rss>\n")


def readme_today(readme: str, day: dict[str, Any]) -> str:
    """Today's brief on the front page of the repo, between two markers. A fork that removed them is left alone."""
    lines = [f"**{day['date']}｜{md(day['headline'])}**", "", md(day["summary"]).replace("\n", "\n\n")]
    if moves := day.get("tiles", [])[:6]:
        lines += ["", "| " + " | ".join(t["name"] for t in moves) + " |", "|" + " :-: |" * len(moves),
                  "| " + " | ".join({"up": "🔴 ", "down": "🟢 "}.get(t["dir"], "") + t["change"] for t in moves) + " |", "", "<sub>台股習慣：紅漲綠跌</sub>"]
    lines += ["", f"[看今天的完整內容]({SITE_URL}daily/{day['date']}.html)"]
    return re.sub(r"(<!-- today -->\n).*?(<!-- /today -->)", lambda m: m[1] + "\n".join(lines) + "\n" + m[2], readme, count=1, flags=re.DOTALL)


def write_all(day: dict[str, Any], history: list[dict[str, Any]]) -> None:
    ARCHIVE_DIR.mkdir(exist_ok=True)
    history = update_history(history, day)
    write_js(DAILY_JS, "DAILY_BRIEF", day, compact=True)  # loaded by every home page visit, so no indentation
    DIGEST_MD.write_text(digest(day, links=False), encoding="utf-8")
    (ARCHIVE_DIR / f"{day['date']}.md").write_text(digest(day), encoding="utf-8")
    HISTORY_JSON.write_text(json.dumps(history, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    FEED_XML.write_text(rss(history), encoding="utf-8")
    README_MD.write_text(readme_today(README_MD.read_text(encoding="utf-8"), day), encoding="utf-8")
