"""tsmc-adr.html: 台積電 ADR every morning, converted to a Taiwan price, with its premium over Taipei.

People in Taiwan search "台積電 ADR" every morning before the market opens. Each archived brief already holds the numbers,
so this page gathers them into one address that answers that search and stays current.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

from .pages import ld_json
from .store import ARCHIVE_DIR, SITE_URL

LINE = re.compile(r"台積電 ADR (漲|跌) ([\d.]+)%，換算台股約 NT\$([\d,]+)，比台北收盤(高|低) ([\d.]+)%")
ROW = re.compile(r"^\| 台積電 ADR \| \$([\d,.]+) \|", re.MULTILINE)


def read(archive: Path = ARCHIVE_DIR) -> list[dict[str, Any]]:
    """The ADR numbers of each archived morning that has them, oldest first."""
    days = []
    for path in sorted(archive.glob("????-??-??.md")):
        text = path.read_text(encoding="utf-8")
        line = LINE.search(text)
        if not line:
            continue
        row = ROW.search(text)
        sign = "+" if line[1] == "漲" else "-"
        days.append({"date": path.stem, "change": f"{sign}{line[2]}%", "dir": "up" if sign == "+" else "down",
                     "twd": line[3], "premium": f"{'+' if line[4] == '高' else '-'}{line[5]}%",
                     "usd": row[1] if row else ""})
    return days


def write(out: Path, archive: Path = ARCHIVE_DIR) -> list[dict[str, Any]]:
    days = read(archive)
    if days:
        (out / "tsmc-adr.html").write_text(page(days), encoding="utf-8")
    return days


def page(days: list[dict[str, Any]]) -> str:
    latest = days[-1]
    date = latest["date"]
    short = f"{int(date[5:7])}/{int(date[8:])}"
    usd = f"US${latest['usd']}，" if latest["usd"] else ""
    answer = (f"{short} 早上：台積電 ADR {usd}單日 {latest['change']}，換算台股約 NT${latest['twd']}，"
              f"比台北前一天收盤{'高' if latest['premium'][0] == '+' else '低'} {latest['premium'][1:]}。")
    rows = "".join(f'<tr><td><a href="daily/{d["date"]}.html">{d["date"]}</a></td><td>{html.escape("US$" + d["usd"]) if d["usd"] else "—"}</td>'
                   f'<td class="{d["dir"]}">{d["change"]}</td><td>NT${d["twd"]}</td><td>{d["premium"]}</td></tr>' for d in reversed(days))
    url = f"{SITE_URL}tsmc-adr.html"
    ld = ld_json({"@context": "https://schema.org", "@type": "WebPage", "name": "台積電 ADR 今天漲跌、換算台股價格與溢價", "url": url,
                  "description": answer, "inLanguage": "zh-Hant-TW", "dateModified": f"{date}T06:00:00+08:00",
                  "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL},
                  "about": {"@type": "Corporation", "name": "台積電 TSMC", "tickerSymbol": "TSM"}})
    return TEMPLATE.format(url=url, image=SITE_URL + "assets/social-card.png", ld=ld, answer=html.escape(answer),
                           description=html.escape(answer + " 每天早上 6 點更新，附每日紀錄。"), rows=rows, short=short)


TEMPLATE = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>台積電 ADR 今天漲跌、換算台股價格與溢價（{short} 更新）｜醒來就知道</title>
  <meta name="description" content="{description}" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="website" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="台積電 ADR 今天漲跌與換算台股價格" />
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
      <a href="tsmc-adr.html" aria-current="page">台積電 ADR</a>
      <a href="house/">台灣房價</a>
      <a href="daily/index.html">往期晨報</a>
      <a href="weekly.html">每週深度</a>
      <a href="about.html">關於我們</a>
    </nav>
  </header>
  <main class="wrap day">
    <h1>台積電 ADR 今天</h1>
    <p class="summary">{answer}</p>
    <p>換算台股＝ADR 美元價 ÷ 5（1 股 ADR 等於 5 股台積電）× 美元兌新台幣匯率。溢價是換算價比台北前一天收盤高或低多少，常被拿來猜台積電今天開盤的方向，但開盤還會受其他消息影響。</p>
    <h2>每日紀錄</h2>
    <div class="scroll"><table><thead><tr><th scope="col">日期</th><th scope="col">ADR 收盤</th><th scope="col">單日</th><th scope="col">換算台股</th><th scope="col">比台北收盤</th></tr></thead>
    <tbody>{rows}</tbody></table></div>
    <p>每天早上 6 點跟著<a href="./">醒來就知道的財經早報</a>一起更新，點日期看那天的完整晨報。</p>
  </main>
  <footer class="wrap"><p>行情由程式自動彙整，可能有延遲或錯誤，請以券商與交易所資料為準。非投資建議。</p></footer>
</body>
</html>
"""
