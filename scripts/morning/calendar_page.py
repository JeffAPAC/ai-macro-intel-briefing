"""calendar.html: the US releases that move markets (CPI, 非農, PCE, GDP, FOMC), with the time each one lands in Taiwan.

The dates come from config/calendar.json, copied by hand from each agency's own published schedule, so the page is right
by construction: nothing here is guessed or written by AI. Times are converted from US Eastern time, daylight saving
included, because readers in Taiwan want to know whether to stay up for 20:30 or 21:30. The home page shows the next few.
"""

from __future__ import annotations

import html
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .pages import ld_json
from .store import ROOT, SITE_URL

CONFIG = ROOT / "config" / "calendar.json"
MARK = "<!-- calendar: scripts/build-site.py puts the next US releases here -->"
HOME_COUNT = 4
WEEKDAYS = "一二三四五六日"
WHY = {
    "cpi": "通膨數字，影響聯準會降息或升息的預期，公布時美股期貨、美元和美債殖利率常大動。",
    "jobs": "非農就業人數與失業率，看美國經濟冷熱，也是聯準會最看重的數據之一。",
    "pce": "聯準會自己的通膨目標用的是 PCE 物價，核心 PCE 尤其重要。",
    "gdp": "美國經濟成長速度，初值最受注意，之後兩次是修正。",
    "fomc": "聯準會宣布利率，台灣時間凌晨公布，30 分鐘後主席記者會；附點陣圖的那幾次市場特別看。",
}
SHORT = {"cpi": "CPI", "jobs": "非農", "pce": "PCE", "gdp": "GDP", "fomc": "FOMC"}


def us_dst(day: date) -> bool:
    """US daylight saving: from the second Sunday of March to the first Sunday of November."""
    march = date(day.year, 3, 8)
    start = march + timedelta(days=(6 - march.weekday()) % 7)
    november = date(day.year, 11, 1)
    end = november + timedelta(days=(6 - november.weekday()) % 7)
    return start <= day < end


def taiwan_time(day: str, time_et: str) -> datetime:
    """The Taiwan clock time of a US Eastern release (Taiwan is 12 hours ahead in summer, 13 in winter)."""
    when = datetime.fromisoformat(f"{day}T{time_et}")
    return when + timedelta(hours=12 if us_dst(when.date()) else 13)


def load(path: Path = CONFIG) -> list[dict[str, Any]]:
    events = json.loads(path.read_text(encoding="utf-8"))["events"]
    for e in events:
        e["tw"] = taiwan_time(e["date"], e["time_et"])
    return sorted(events, key=lambda e: e["tw"])


def label(when: datetime) -> str:
    hour = when.hour
    part = "凌晨" if hour < 6 else "早上" if hour < 12 else "下午" if hour < 18 else "晚上"
    twelve = hour if hour <= 12 else hour - 12
    return f"{when.month}/{when.day}（{WEEKDAYS[when.weekday()]}）{part} {twelve}:{when.minute:02d}"


def upcoming(events: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    return [e for e in events if e["tw"] >= now - timedelta(hours=1)]


def write(out: Path, now: datetime, path: Path = CONFIG) -> list[dict[str, Any]]:
    events = upcoming(load(path), now)
    (out / "calendar.html").write_text(page(events, now), encoding="utf-8")
    return events


def row(e: dict[str, Any]) -> str:
    return (f'<tr><td>{label(e["tw"])}</td><td><a href="{html.escape(e["source"])}" rel="nofollow">{html.escape(e["name"])}</a></td>'
            f'<td>{html.escape(e["period"])}</td></tr>')


def page(events: list[dict[str, Any]], now: datetime) -> str:
    today = f"{now.month}/{now.day}"
    if events:
        nxt = events[0]
        answer = f"下一個重要美國數據：{label(nxt['tw'])}（台灣時間）公布{nxt['name']}（{nxt['period']}）。"
    else:
        answer = "目前沒有已公布日期的美國重要數據，新一年的行事曆公布後會補上。"
    months: dict[str, list[str]] = {}
    for e in events:
        months.setdefault(f"{e['tw'].year} 年 {e['tw'].month} 月", []).append(row(e))
    tables = "".join(f'<h2>{m}</h2><div class="scroll"><table><thead><tr><th scope="col">台灣時間</th><th scope="col">數據</th>'
                     f'<th scope="col">內容</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>' for m, rows in months.items())
    why = "".join(f"<li><strong>{SHORT[k]}：</strong>{v}</li>" for k, v in WHY.items())
    faq = [("美國 CPI 台灣時間幾點公布？", "美東時間早上 8:30，台灣時間夏令期間（3 月中到 11 月初）是晚上 8:30，其他時間是晚上 9:30。"),
           ("非農就業報告台灣時間幾點公布？", "通常是每月第一個星期五，美東時間早上 8:30，台灣時間晚上 8:30 或 9:30。"),
           ("聯準會 FOMC 利率決議台灣時間幾點公布？", "會議第二天美東時間下午 2:00，台灣時間隔天凌晨 2:00（夏令）或 3:00，記者會再晚 30 分鐘。")]
    url = f"{SITE_URL}calendar.html"
    ld = ld_json({"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "name": "美國重要經濟數據行事曆（台灣時間）", "url": url, "description": answer, "inLanguage": "zh-Hant-TW",
         "dateModified": now.date().isoformat(), "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL}},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}]})
    faqs = "".join(f"<h3>{html.escape(q)}</h3><p>{html.escape(a)}</p>" for q, a in faq)
    return TEMPLATE.format(url=url, image=SITE_URL + "assets/social-card.png", ld=ld, answer=html.escape(answer), tables=tables,
                           description=html.escape(answer + " CPI、非農、PCE、GDP、聯準會利率決議的公布日期與台灣時間。"),
                           today=today, why=why, faqs=faqs)


def fill_home(text: str, events: list[dict[str, Any]]) -> str:
    if MARK not in text:
        raise ValueError("index.html no longer has the calendar marker")
    if not events:
        return text.replace(MARK, "")
    items = "".join(f'<li><strong>{label(e["tw"])}</strong> {html.escape(e["name"])}（{html.escape(e["period"])}）</li>'
                    for e in events[:HOME_COUNT])
    return text.replace(MARK, f"""<section class="wrap block" id="calendar" aria-labelledby="calendar-title">
      <div class="block-head"><h2 id="calendar-title">接下來要公布</h2><p class="stamp">台灣時間</p></div>
      <ul>{items}</ul>
      <a class="go" href="calendar.html">看全年財經行事曆</a>
    </section>""")


TEMPLATE = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>美國 CPI、非農、FOMC 公布時間：財經行事曆（台灣時間，{today} 更新）｜醒來就知道</title>
  <meta name="description" content="{description}" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="website" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="美國重要經濟數據行事曆（台灣時間）" />
  <meta property="og:description" content="{description}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{image}" />
  <meta name="twitter:card" content="summary_large_image" />
  <script type="application/ld+json">{ld}</script>
  <link rel="alternate" type="application/rss+xml" title="醒來就知道" href="feed.xml" />
  <link rel="icon" href="assets/icon.svg" type="image/svg+xml" />
  <script>
    (() => {{
      let updown = "tw";
      try {{ updown = localStorage.getItem("intel_updown") || updown; }} catch {{ /* private mode */ }}
      document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
      document.documentElement.dataset.updown = updown;
    }})();
  </script>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@700;900&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="src/brief.css" />
</head>
<body>
  <header class="top wrap">
    <a class="brand" href="./">醒來就知道 <small lang="en">WakeBriefing</small></a>
    <nav aria-label="網站">
      <a href="premarket/">台股盤前</a>
      <a href="tsmc-adr.html">台積電 ADR</a>
      <a href="calendar.html" aria-current="page">財經行事曆</a>
      <a href="house/">台灣房價</a>
      <a href="daily/index.html">往期晨報</a>
      <a href="weekly.html">每週深度</a>
      <a href="about.html">關於我們</a>
    </nav>
  </header>
  <main class="wrap day">
    <h1>財經行事曆：美國重要數據公布時間</h1>
    <p class="summary">{answer}</p>
    <p>時間都已換成台灣時間，美國夏令時間（3 月中到 11 月初）會早一小時。日期抄自美國勞工統計局、經濟分析局與聯準會公布的官方行程，點數據名稱可看原始來源。</p>
    {tables}
    <h2>為什麼要看這些數據</h2>
    <ul>{why}</ul>
    <h2>常見問題</h2>
    {faqs}
    <p>隔天早上 6 點，<a href="./">醒來就知道的財經早報</a>會整理數據公布後美股、美債和台積電 ADR 的反應。</p>
  </main>
  <footer class="wrap"><p>日期以各機構官方公布為準，機構偶爾會改期。非投資建議。</p></footer>
</body>
</html>
"""
