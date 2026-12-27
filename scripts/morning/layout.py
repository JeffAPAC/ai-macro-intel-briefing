"""The parts every generated page of the brief shares: the web fonts, the skip link and the site menu.

One menu for every page, so a new section shows up everywhere at once. Links stay relative (see AGENTS.md):
pages at the site root pass root="", pages one folder down pass root="../".
"""

from __future__ import annotations

# (address from the site root, label). index.html and about.html carry the same menu by hand; a test keeps them in step.
NAV = (
    ("premarket/", "台股盤前"),
    ("news/", "財經新聞"),
    ("ai/", "AI 新技術"),
    ("tsmc-adr.html", "台積電 ADR"),
    ("calendar.html", "財經行事曆"),
    ("house/", "台灣房價"),
    ("daily/index.html", "往期晨報"),
    ("weekly.html", "每週深度"),
    ("tw-kols.html", "台灣財經 YT"),
    ("about.html", "關於我們"),
)

# preconnect lets the browser open the font servers while it is still reading the page.
FONTS = """<link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@700;900&display=swap" media="print" onload="this.media='all'" />
  <noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@700;900&display=swap" /></noscript>"""


def header(root: str = "", current: str = "") -> str:
    """The skip link and the top bar. current is the NAV address of the page itself, marked for screen readers."""
    mark = ' aria-current="page"'
    links = "".join(f'\n      <a href="{root}{href}"{mark if href == current else ""}>{label}</a>' for href, label in NAV)
    return f"""<a class="skip" href="#main">跳到主要內容</a>
  <header class="top wrap">
    <a class="brand" href="{root or './'}">醒來就知道 <small lang="en">WakeBriefing</small></a>
    <nav aria-label="網站">{links}
    </nav>
  </header>"""
