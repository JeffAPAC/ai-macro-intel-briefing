"""國外 AI 新技術 as pages: ai/ is the newest edition, ai/<date>.html every day, and a block on the home page.

Built from archive/ai/ on every publish. Titles and sources are feed text, so everything is escaped.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from .ai_diagram import figure
from .ai_learn import load_editions
from .layout import FONTS, header
from .pages import STATIC_CARD, breadcrumb_ld, day_label, ld_json, share_links, short
from .store import SITE_URL, parse_time

MARK = "<!-- ai: scripts/build-site.py puts 國外 AI 新技術 here -->"
HOME_ITEMS = 3
NAME = "國外 AI 新技術"

PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}｜醒來就知道</title>
  <meta name="description" content="{description}" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="{og_type}" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="{title}" />
  <meta property="og:description" content="{description}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{image}" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />{article_meta}
  <script type="application/ld+json">{ld}</script>
  <link rel="alternate" type="application/rss+xml" title="醒來就知道" href="../feed.xml" />
  <link rel="icon" href="../assets/icon.svg" type="image/svg+xml" />
  <script>
    document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  </script>
  {fonts}
  <link rel="stylesheet" href="../src/brief.css" />
  <script src="../src/share.js" defer></script>
</head>
<body>
  {header}
  <main id="main" class="wrap pre ai">
    {body}
    {days}
  </main>
  <footer class="wrap"><p>內容由程式從 Hacker News、Hugging Face、GitHub 與國外 AI 部落格、新聞網站彙整，標題與原文版權屬原作者，請點回原文確認。{by}</p></footer>
</body>
</html>
"""


def when(stamp: str | None) -> str:
    at = parse_time(stamp)
    return f"{at.month}/{at.day} {at:%H:%M}" if at else ""


def link(url: str, text: str) -> str:
    return f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{html.escape(text)}</a>'


def item(entry: dict[str, Any], key: str) -> str:
    first = entry["sources"][0]
    parts = [(label, entry[field]) for label, field in (("這是什麼", "what"), ("為什麼大家在討論", "why"), ("怎麼學、怎麼試", "try")) if entry[field]]
    facts = "".join(f"<dt>{label}</dt><dd>{html.escape(text)}</dd>" for label, text in parts)
    sources = "、".join(link(s["url"], s["name"]) + (f"（{html.escape(s['heat'])}）" if s["heat"] else "") for s in entry["sources"])
    discuss = next((s["discuss"] for s in entry["sources"] if s["discuss"]), "")
    original = f'<span lang="en">原文：{html.escape(first["title"])}</span>' if first["title"] != entry["title"] else ""
    return (f'<article class="ai-item" aria-labelledby="{key}">'
            f'<p class="ai-tags"><span>{html.escape(entry["audience"])}</span><span>{html.escape(entry["tag"])}</span></p>'
            f'<h3 id="{key}">{link(first["url"], entry["title"])}</h3>'
            + figure(entry.get("diagram"))
            + (f'<dl class="ai-facts">{facts}</dl>' if facts else "")
            + f'<p class="meta">來源：{sources}'
            + (f"　{link(discuss, '看網友討論')}" if discuss else "")
            + (f"　{original}" if original else "") + "</p></article>")


def groups(edition: dict[str, Any]) -> str:
    entries = list(enumerate(edition["items"]))
    tip = edition.get("tip", -1)
    out = []
    if 0 <= tip < len(entries):
        out.append(f'<section class="ai-tip" aria-labelledby="tip-title"><h2 id="tip-title">今天先試這個</h2>{item(entries[tip][1], f"i{tip}")}</section>')
        entries = [e for e in entries if e[0] != tip]
    if edition["writtenBy"] == "rules":
        out.append(f'<h2>今天討論最多的</h2>{"".join(item(e, f"i{n}") for n, e in entries)}')
        return "".join(out)
    for label, wanted in (("給上班族", ("上班族", "都適合")), ("給工程師", ("工程師",))):
        chosen = [(n, e) for n, e in entries if e["audience"] in wanted]
        if chosen:
            out.append(f'<h2>{label}</h2>{"".join(item(e, f"i{n}") for n, e in chosen)}')
    return "".join(out)


def page(edition: dict[str, Any], url: str, days: str, newest: bool) -> str:
    built = parse_time(edition["generatedAt"])
    title = f"{NAME}：每天整理矽谷與開源圈在討論的 AI 工具與做法" if newest else f"{built.month}/{built.day} {NAME}"
    org = {"@type": "Organization", "name": "醒來就知道 WakeBriefing", "url": SITE_URL}
    article = {"@type": "NewsArticle", "headline": f"{edition['date']} {NAME}", "description": short(edition["summary"]),
               "image": [SITE_URL + STATIC_CARD], "datePublished": edition["generatedAt"], "dateModified": edition["generatedAt"],
               "inLanguage": "zh-Hant-TW", "mainEntityOfPage": url, "author": org, "publisher": org,
               "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL}}
    crumbs = [("醒來就知道", SITE_URL), (NAME, f"{SITE_URL}ai/")]
    if not newest:
        crumbs.append((f"{edition['date']} {NAME}", url))
    ld = {"@context": "https://schema.org", "@graph": [article, breadcrumb_ld(crumbs)]}
    body = (f'<p class="stamp">{day_label(edition["date"])}，{built:%H:%M} 整理</p><h1>{NAME}</h1>'
            f'<h2 class="sum-label">英文圈昨天在討論</h2><p class="summary">{html.escape(edition["summary"])}</p>'
            + share_links(f"{SITE_URL}ai/{edition['date']}.html", f"{built.month}/{built.day} {NAME}") + groups(edition))
    if newest:
        body = body.replace("</h1>", '</h1><p><a href="#agent-verification">常駐圖解｜AI 如何自己測試、修錯，再合併程式？</a></p>', 1)
        body += guide()
    by = ("挑選與中文說明由 AI 根據標題和摘要整理，可能有誤，請以原文為準。" if edition["writtenBy"] != "rules"
          else "今天的 AI 整理沒有完成，先依熱度列出原文標題。")
    return PAGE.format(title=title, description=html.escape(short(edition["summary"])), url=url, image=SITE_URL + STATIC_CARD,
                       og_type="article", article_meta=f'\n  <meta property="article:published_time" content="{edition["generatedAt"]}" />',
                       ld=ld_json(ld), fonts=FONTS, header=header("../", "ai/" if newest else ""), body=body, days=days, by=by)


def guide() -> str:
    return Path(__file__).with_name("agent_guide.html").read_text(encoding="utf-8")


def waiting(url: str) -> str:
    """Before the first edition: say when it comes, so the menu link never leads to a missing page."""
    body = (f'<h1>{NAME}</h1><p class="summary">每天早上整理矽谷工程師、開源社群和研究者昨天在討論的 AI 新技術、新工具和新做法，'
            "用中文說清楚這是什麼、為什麼大家在討論、你可以怎麼學怎麼試。第一期會在早上 6 點後出刊。</p>")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "name": NAME, "url": url, "inLanguage": "zh-Hant-TW",
         "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL}},
        breadcrumb_ld([("醒來就知道", SITE_URL), (NAME, url)]),
    ]}
    return PAGE.format(title=f"{NAME}：每天整理矽谷與開源圈在討論的 AI 工具與做法", url=url, image=SITE_URL + STATIC_CARD,
                       og_type="website", article_meta="", ld=ld_json(ld),
                       description="每天早上整理國外 AI 圈在討論的新技術、新工具和新做法，用中文說明怎麼學、怎麼試。",
                       fonts=FONTS, header=header("../", "ai/"), body=body + guide(), days="", by="")


def write(out: Path) -> list[dict[str, Any]]:
    """Write every edition. Returns them, oldest first."""
    editions = load_editions()
    folder = out / "ai"
    folder.mkdir(parents=True, exist_ok=True)
    if not editions:
        (folder / "index.html").write_text(waiting(f"{SITE_URL}ai/"), encoding="utf-8")
        return []
    for place, edition in enumerate(editions):
        around = [f'<a href="{editions[place - 1]["date"]}.html">前一天</a>' if place else "<span></span>",
                  f'<a href="{editions[place + 1]["date"]}.html">後一天</a>' if place + 1 < len(editions) else ""]
        (folder / f"{edition['date']}.html").write_text(
            page(edition, f"{SITE_URL}ai/{edition['date']}.html", f'<nav class="days" aria-label="前後日期">{"".join(around)}</nav>', False), encoding="utf-8")
    links = "".join(f'<li><a href="{e["date"]}.html">{int(e["date"][5:7])}/{int(e["date"][8:])}</a></li>' for e in reversed(editions[:-1]))
    earlier = f'<h2>往期 {NAME}</h2><ul class="pre-days">{links}</ul>' if links else ""
    (folder / "index.html").write_text(page(editions[-1], f"{SITE_URL}ai/", earlier, True), encoding="utf-8")
    return editions


def fill_home(text: str, editions: list[dict[str, Any]], date: str) -> str:
    """The home page gets the summary and the first few items, only while they are of the same day."""
    if MARK not in text:
        raise ValueError("index.html no longer has the 國外 AI 新技術 marker")
    if not editions or editions[-1]["date"] != date:
        return text.replace(MARK, "")
    edition = editions[-1]
    rows = "".join(f'<li>{link(e["sources"][0]["url"], e["title"])}<span class="meta">{html.escape(e["audience"])}・{html.escape(e["tag"])}　'
                   f'{html.escape(e["sources"][0]["name"])}</span></li>' for e in edition["items"][:HOME_ITEMS])
    return text.replace(MARK, f"""<section class="wrap block pre-home ai-home" id="ai" aria-labelledby="ai-title">
      <div class="block-head"><h2 id="ai-title">{NAME}</h2><p class="stamp">{when(edition["generatedAt"])} 整理</p></div>
      <p class="summary">{html.escape(edition["summary"])}</p>
      <ul class="pre-list">{rows}</ul>
      <a class="go" href="ai/">看全部 {len(edition["items"])} 則：這是什麼、怎麼學</a>
    </section>""")
