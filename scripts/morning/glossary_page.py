"""glossary.html, 財經小辭典: plain explanations of the words the brief uses every morning (費半, ADR 溢價, 殖利率, FOMC…).

Taiwan's finance sites keep a reference shelf next to the news (MoneyDJ's 財經知識庫 is the best known), so a reader who
meets a term can look it up in one tap. The terms are written by hand in config/glossary.json; nothing here is generated
by AI. The build also writes glossary.json, which src/glossary.js reads to link the first mention of each term in the brief.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .layout import FONTS, header
from .pages import breadcrumb_ld, ld_json
from .store import ROOT, SITE_URL

CONFIG = ROOT / "config" / "glossary.json"


def load(path: Path = CONFIG) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write(out: Path, path: Path = CONFIG) -> list[dict[str, Any]]:
    data = load(path)
    (out / "glossary.html").write_text(page(data), encoding="utf-8")
    # What the brief needs to link a word: where it goes and the one-line meaning shown on hover.
    links = [{"id": t["id"], "term": t["term"], "aliases": t["aliases"], "short": t["short"]} for t in data["terms"]]
    (out / "glossary.json").write_text(json.dumps(links, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return data["terms"]


def entry(t: dict[str, Any]) -> str:
    # body comes from our own config and may hold links to other pages of the site; short is plain text.
    body = "".join(f"<p>{p}</p>" for p in t["body"])
    return (f'<section class="term-entry" id="{html.escape(t["id"])}" aria-labelledby="{html.escape(t["id"])}-h">'
            f'<h3 id="{html.escape(t["id"])}-h">{html.escape(t["term"])}</h3>'
            f'<p class="term-short">{html.escape(t["short"])}</p>{body}</section>')


def page(data: dict[str, Any]) -> str:
    terms = data["terms"]
    url = f"{SITE_URL}glossary.html"
    jump = "".join(f'<a href="#{html.escape(t["id"])}">{html.escape(t["term"])}</a>' for t in terms)
    groups = "".join(f'<h2>{html.escape(g)}</h2>{"".join(entry(t) for t in terms if t["group"] == g)}' for g in data["groups"])
    description = (f"看懂財經早報的 {len(terms)} 個關鍵名詞：費半、台積電 ADR 溢價、美債殖利率、基點、FOMC、點陣圖、CPI、非農、"
                   "三大法人、台指期夜盤，一句話講清楚，再說明早上怎麼看。")
    term_set = {"@type": "DefinedTermSet", "@id": f"{url}#set", "name": "財經小辭典", "url": url,
                "inLanguage": "zh-Hant-TW", "description": description,
                "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL},
                "hasDefinedTerm": [{"@type": "DefinedTerm", "name": t["term"], "description": t["short"], "url": f"{url}#{t['id']}",
                                    "inDefinedTermSet": f"{url}#set"} for t in terms]}
    ld = ld_json({"@context": "https://schema.org", "@graph": [term_set, breadcrumb_ld([("醒來就知道", SITE_URL), ("財經小辭典", url)])]})
    return TEMPLATE.format(fonts=FONTS, header=header(""), url=url, image=SITE_URL + "assets/social-card.png", ld=ld,
                           description=html.escape(description), count=len(terms), jump=jump, groups=groups)


TEMPLATE = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>財經小辭典：費半、ADR 溢價、殖利率、FOMC、CPI 是什麼？｜醒來就知道</title>
  <meta name="description" content="{description}" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="website" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="財經小辭典：看懂財經早報的關鍵名詞" />
  <meta property="og:description" content="{description}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{image}" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />
  <script type="application/ld+json">{ld}</script>
  <link rel="alternate" type="application/rss+xml" title="醒來就知道" href="feed.xml" />
  <link rel="icon" href="assets/icon.svg" type="image/svg+xml" />
  <script>
    document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  </script>
  {fonts}
  <link rel="stylesheet" href="src/brief.css" />
</head>
<body>
  {header}
  <main id="main" class="wrap day glossary">
    <h1>財經小辭典</h1>
    <p class="summary">晨報每天會用到的 {count} 個名詞，先用一句話講清楚，再說早上看到它該怎麼解讀。</p>
    <p>在<a href="./">今天的晨報</a>裡，這些詞第一次出現時會有虛線底線，點一下就會跳到這裡。</p>
    <nav class="term-jump" aria-label="名詞">{jump}</nav>
    {groups}
    <p>想看這些數字每天怎麼動，可以看<a href="./">今天的財經早報</a>、<a href="tsmc-adr.html">台積電 ADR 今天</a>和<a href="calendar.html">財經行事曆</a>。</p>
  </main>
  <footer class="wrap"><p>名詞說明由醒來就知道整理，力求淺白，細節以各機構官方說明為準。非投資建議。</p></footer>
</body>
</html>
"""
