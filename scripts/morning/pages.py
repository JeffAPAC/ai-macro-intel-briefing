"""One shareable page per day, its preview image, and today's text inside the home page.

People land here from a LINE or Threads link and from search engines, neither of which runs the home page's JavaScript.
Pages are rebuilt from archive/ and history.json on every publish, so nothing here is stored in the repo.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .layout import FONTS, header
from .store import ARCHIVE_DIR, SITE_URL, parse_time

LONG = 160  # longer items, usually a whole Truth Social post, start folded
CARD_DAYS = 3  # preview images are drawn for the newest days; older pages use the general one
WEEKDAYS = "一二三四五六日"
STATIC_CARD = "assets/social-card.png"

_LINK = re.compile(r"\[((?:\\.|[^\]\\])*)\]\((https?://[^)\s]+)\)")
_BOLD = re.compile(r"\*\*((?:\\.|[^*\\])+)\*\*")


def plain(text: str) -> str:
    """Undo publish.md(): Markdown escapes back to the original characters, without links or bold."""
    text = _BOLD.sub(r"\1", _LINK.sub(r"\1", text))
    return re.sub(r"\\(.)", r"\1", text).replace("&lt;", "<")


def inline(text: str) -> str:
    """Our own Markdown to HTML. Everything that came from a feed is escaped."""
    out, at = [], 0
    for match in _LINK.finditer(text):
        out.append(_bold(text[at:match.start()]))
        out.append(f'<a href="{html.escape(match[2])}" target="_blank" rel="noopener noreferrer">{html.escape(plain(match[1]))}</a>')
        at = match.end()
    return "".join(out) + _bold(text[at:])


def _bold(text: str) -> str:
    out, at = [], 0
    for match in _BOLD.finditer(text):
        out += [html.escape(plain(text[at:match.start()])), f"<strong>{html.escape(plain(match[1]))}</strong>"]
        at = match.end()
    return "".join(out) + html.escape(plain(text[at:]))


def _item(text: str) -> str:
    visible = plain(text)
    if len(visible) <= LONG:
        return f"<li>{inline(text)}</li>"
    return f"<li><details><summary>{html.escape(visible[:90])}…</summary>{inline(text)}</details></li>"


def body(markdown: str) -> str:
    """The sections of an archived day as HTML. Understands only what publish.digest() writes."""
    out: list[str] = []
    items: list[str] = []
    rows: list[list[str]] = []

    def flush() -> None:
        if items:
            out.append("<ul>" + "".join(map(_item, items)) + "</ul>")
            items.clear()
        if rows:
            head, *rest = rows
            out.append('<div class="scroll"><table><thead><tr>' + "".join(f'<th scope="col">{inline(c)}</th>' for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>" for row in rest) + "</tbody></table></div>")
            rows.clear()

    for line in markdown.splitlines():
        if line.startswith("- "):
            if rows:
                flush()
            items.append(line[2:])
        elif line.startswith("| "):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                rows.append(cells)
        elif heading := re.match(r"(##|###) (.+)", line):
            flush()
            level = len(heading[1])
            out.append(f"<h{level}>{inline(heading[2])}</h{level}>")
        elif line.strip() and items and not line.startswith("過去 24 小時"):
            items[-1] += " " + line.strip()  # a quoted post with several paragraphs
        elif line.strip():
            flush()
            out.append(f"<p>{inline(line)}</p>")
    flush()
    return "\n".join(out)


def parse(path: Path) -> dict[str, str]:
    """Split an archived day into its headline, summary and the rest."""
    text = path.read_text(encoding="utf-8")
    headline = re.search(r"^\*\*(.+)\*\*$", text, re.MULTILINE)
    summary = re.search(r"^## 昨晚總結\n(.+?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    rest = text[summary.end():] if summary else text[headline.end():] if headline else text
    return {"date": path.stem, "headline": plain(headline[1]) if headline else path.stem,
            "summary": plain(summary[1]).strip() if summary else "", "rest": rest}


def day_label(date: str) -> str:
    from datetime import date as Date
    day = Date.fromisoformat(date)
    return f"{day.year} 年 {day.month} 月 {day.day} 日 星期{WEEKDAYS[day.weekday()]}"


def tiles(moves: list[dict[str, Any]]) -> str:
    return "".join(f'<li class="{html.escape(str(t["dir"]))} l{int(t["level"])}"><span>{html.escape(t["name"])}</span><b>{html.escape(t["change"])}</b>'
                   f'<small>{html.escape(t.get("note") or t["price"])}</small></li>' for t in moves)


def share_buttons(url: str, headline: str) -> str:
    text = quote(f"{headline}｜醒來就知道", safe="")
    target = quote(url, safe="")
    return (f'<a href="https://social-plugins.line.me/lineit/share?url={target}" target="_blank" rel="noopener noreferrer">LINE 分享</a>'
            f'<a href="https://www.threads.com/intent/post?text={text}&amp;url={target}" target="_blank" rel="noopener noreferrer">Threads 分享</a>'
            f'<button type="button" data-copy="{html.escape(url)}">複製連結</button>')


def share_links(url: str, headline: str) -> str:
    return f'<p class="share">{share_buttons(url, headline)}</p>'


PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{headline}｜{short_date} 財經早報｜醒來就知道</title>
  <meta name="description" content="{description}" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="article" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="{headline}" />
  <meta property="og:description" content="{description}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{image}" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta property="article:published_time" content="{published}" />
  <script type="application/ld+json">{ld}</script>
  <link rel="alternate" type="application/rss+xml" title="醒來就知道" href="../feed.xml" />
  <link rel="icon" href="../assets/icon.svg" type="image/svg+xml" />
  <script>
    (() => {{
      let updown = "tw";
      try {{ updown = localStorage.getItem("intel_updown") || updown; }} catch {{ /* private mode */ }}
      document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
      document.documentElement.dataset.updown = updown;
    }})();
  </script>
  {fonts}
  <link rel="stylesheet" href="../src/brief.css" />
  <script src="../src/share.js" defer></script>
</head>
<body>
  {header}
  <main id="main" class="wrap day">
    <p class="stamp">{label}</p>
    <h1>{headline}</h1>
    <h2 class="sum-label">昨晚總結</h2>
    <p class="summary">{summary}</p>
    {share}
    {tiles}
    {body}
    <nav class="days" aria-label="前後日期">{days}</nav>
  </main>
  <footer class="wrap"><p>新聞與行情由程式自動彙整，標題版權屬原媒體，總結可能由 AI 整理而有誤，請點回原文確認。非投資建議。</p></footer>
</body>
</html>
"""


def write_days(out: Path, history: list[dict[str, Any]], cards: set[str], archive: Path = ARCHIVE_DIR) -> list[str]:
    """Write daily/<date>.html for every archived day. Returns the dates, newest last."""
    (out / "daily").mkdir(parents=True, exist_ok=True)
    known = {h["date"]: h for h in history}
    days = [parse(p) for p in sorted(archive.glob("????-??-??.md"))]
    for index, day in enumerate(days):
        date, url = day["date"], f"{SITE_URL}daily/{day['date']}.html"
        around = []
        if index:
            around.append(f'<a href="{days[index - 1]["date"]}.html">前一天</a>')
        around.append(f'<a href="{days[index + 1]["date"]}.html">後一天</a>' if index + 1 < len(days) else '<a href="../">今天的完整晨報</a>')
        moves = known.get(date, {}).get("tiles") or []
        published = f"{date}T06:00:00+08:00"  # the brief is built at 06:00 Taiwan
        image = card_url(date, cards, known)
        (out / "daily" / f"{date}.html").write_text(PAGE.format(
            fonts=FONTS, header=header("../"),
            headline=html.escape(day["headline"]), short_date=f"{int(date[5:7])}/{int(date[8:])}", label=day_label(date), url=url,
            description=html.escape(short(day["summary"])), summary=html.escape(day["summary"]), published=published,
            ld=article_ld(day, url, image, published, known.get(date, {}).get("generatedAt") or published),
            image=image, share=share_links(url, day["headline"]),
            tiles=f'<ul class="tiles">{tiles(moves)}</ul>' if moves else "", body=body(day["rest"]), days="".join(around)), encoding="utf-8")
    (out / "daily" / "index.html").write_text(index_page(days), encoding="utf-8")
    (out / "llms.txt").write_text(llms_txt(days), encoding="utf-8")
    return [d["date"] for d in days]


def ld_json(data: dict[str, Any]) -> str:
    """JSON-LD for a <script> element; feed text can hold "</script>", so < is escaped."""
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def breadcrumb_ld(crumbs: list[tuple[str, str]]) -> dict[str, Any]:
    """Schema.org BreadcrumbList so search results can show the page's path from the home page."""
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": item_url}
            for i, (name, item_url) in enumerate(crumbs)
        ],
    }


def article_ld(day: dict[str, str], url: str, image: str, published: str, modified: str) -> str:
    """Tells search engines that a day's page is a dated news article, so results can show its date and picture."""
    org = {"@type": "Organization", "name": "醒來就知道 WakeBriefing", "url": SITE_URL}
    article = {"@type": "NewsArticle", "headline": day["headline"][:110],
               "description": short(day["summary"]), "image": [image], "datePublished": published, "dateModified": modified,
               "inLanguage": "zh-Hant-TW", "mainEntityOfPage": url, "author": org, "publisher": org,
               "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL}}
    crumbs = breadcrumb_ld([("醒來就知道", SITE_URL), ("往期財經早報", f"{SITE_URL}daily/index.html"), (f"{day['date']} 財經早報", url)])
    return ld_json({"@context": "https://schema.org", "@graph": [article, crumbs]})


INDEX = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>往期財經早報｜每日美股、台股、AI 新聞整理｜醒來就知道</title>
  <meta name="description" content="醒來就知道每天早上的財經早報都在這裡：每一天的重點新聞、美股盤後與台股行情、關鍵人物發言，依日期查。" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="website" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="往期財經早報｜醒來就知道" />
  <meta property="og:description" content="每一天的重點新聞、美股盤後與台股行情，依日期查。" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{image}" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />
  <script type="application/ld+json">{ld}</script>
  <link rel="alternate" type="application/rss+xml" title="醒來就知道" href="../feed.xml" />
  <link rel="icon" href="../assets/icon.svg" type="image/svg+xml" />
  <script>
    document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  </script>
  {fonts}
  <link rel="stylesheet" href="../src/brief.css" />
</head>
<body>
  {header}
  <main id="main" class="wrap day">
    <h1>往期財經早報</h1>
    <p class="summary">每天早上 6 點的晨報都留在這裡，最新的在最上面。</p>
    {items}
  </main>
  <footer class="wrap"><p>新聞與行情由程式自動彙整，標題版權屬原媒體，總結可能由 AI 整理而有誤，請點回原文確認。非投資建議。</p></footer>
</body>
</html>
"""


def index_page(days: list[dict[str, str]]) -> str:
    """daily/index.html: every archived day, newest first, so readers and search engines can reach each one."""
    items = "".join(f'<li><a href="{d["date"]}.html"><strong>{html.escape(day_label(d["date"]))}</strong>　{html.escape(d["headline"])}</a>'
                    f'<p>{html.escape(short(d["summary"], 80))}</p></li>' for d in reversed(days))
    url = f"{SITE_URL}daily/index.html"
    collection = {"@type": "CollectionPage", "name": "往期財經早報", "url": url, "inLanguage": "zh-Hant-TW",
                  "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL},
                  "hasPart": [{"@type": "NewsArticle", "headline": d["headline"][:110], "url": f"{SITE_URL}daily/{d['date']}.html",
                               "datePublished": f"{d['date']}T06:00:00+08:00"} for d in reversed(days[-30:])]}
    ld = ld_json({"@context": "https://schema.org", "@graph": [collection, breadcrumb_ld([("醒來就知道", SITE_URL), ("往期財經早報", url)])]})
    return INDEX.format(fonts=FONTS, header=header("../", "daily/index.html"), url=url, image=SITE_URL + STATIC_CARD, ld=ld, items=f'<ul class="archive-list">{items}</ul>')


def llms_txt(days: list[dict[str, str]]) -> str:
    """llms.txt: a plain map of the site for AI assistants, with the latest briefs, so an AI can find and cite the right page."""
    lines = ["# 醒來就知道 WakeBriefing", "",
             "> 台灣的免費每日財經早報：一覺醒來，隔夜美股、名人發言、台股盤前、AI 新技術與台灣房市一次看完。"
             "每天早上 6 點（台灣時間）自動整理川普、馬斯克、黃仁勳等關鍵人物昨晚說了什麼，加上美股盤後、台積電 ADR、"
             "台股盤前、每日財經新聞、國外 AI 新技術和台灣房價重點。由程式彙整公開新聞與行情，總結可能由 AI 整理，非投資建議。", "",
             "## 主要頁面", "",
             f"- [今天的財經早報]({SITE_URL}): 每天早上更新的完整晨報",
             f"- [台股盤前新聞]({SITE_URL}premarket/): 每天開盤前整理國際、台股大盤、產業與個股新聞",
             f"- [每日財經新聞]({SITE_URL}news/): 每天早上整理台灣與國際最重要的財經新聞，每則附中文摘要與原文連結",
             f"- [國外 AI 新技術]({SITE_URL}ai/): 每天整理矽谷、開源社群和研究者在討論的 AI 新技術、新工具和做法，附中文說明與學習方式",
             f"- [國外 AI 新技術 Markdown 版]({SITE_URL}ai/latest.md): 給 AI 助理讀的最新一期，含每則的架構圖（Mermaid 與 SVG 圖檔），往期在 ai/<日期>.md",
             f"- [往期財經早報]({SITE_URL}daily/index.html): 每一天的晨報，依日期查",
             f"- [台積電 ADR 今天]({SITE_URL}tsmc-adr.html): 每天早上的台積電 ADR 漲跌、換算台股價格與溢價紀錄",
             f"- [財經行事曆]({SITE_URL}calendar.html): 美國 CPI、非農、PCE、GDP、聯準會利率決議的公布日期與台灣時間",
             f"- [財經小辭典]({SITE_URL}glossary.html): 費半、台積電 ADR 溢價、美債殖利率、FOMC、CPI、三大法人等財經名詞的白話解釋",
             f"- [台灣房價]({SITE_URL}house/): 各縣市、行政區的實價登錄房價走勢",
             f"- [每週深度分析]({SITE_URL}weekly.html): 川普、AI、Fed 與半導體的每週整理",
             f"- [台灣財經 YouTuber 看多看空紀錄]({SITE_URL}tw-kols.html): 財經 YouTuber 的多空判斷與勝率",
             f"- [關於我們]({SITE_URL}about.html)",
             f"- [RSS 訂閱]({SITE_URL}feed.xml)", "",
             "## 最新晨報", ""]
    lines += [f"- [{d['date']} {d['headline']}]({SITE_URL}daily/{d['date']}.html): {short(d['summary'], 120)}" for d in reversed(days[-14:])]
    return "\n".join(lines) + "\n"


def short(text: str, limit: int = 110) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def card_url(date: str, cards: set[str], known: dict[str, dict[str, Any]]) -> str:
    if date not in cards:
        return SITE_URL + STATIC_CARD
    # Chat apps cache an image by its address, and a day's brief can be rewritten after the US close.
    version = re.sub(r"\D", "", known[date].get("generatedAt", "")[:16])
    return f"{SITE_URL}cards/{date}.png?v={version}"


CARD = """<!doctype html><html lang="zh-Hant" data-updown="tw"><meta charset="utf-8"><style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ width: 1200px; height: 630px; overflow: hidden; padding: 52px 60px; color: #fff; display: flex; flex-direction: column;
  font-family: "Noto Sans TC", "Noto Sans CJK TC", sans-serif; background: linear-gradient(115deg, #0c1430, #1c2a5c 60%, #6b4a7c 88%, #c96a4a); }}
header {{ display: flex; justify-content: space-between; font-size: 30px; font-weight: 700; }}
header span:last-child {{ font-weight: 400; color: #dbe1f6; }}
h1 {{ font: 900 {size}px/1.35 "Noto Serif TC", "Noto Serif CJK TC", "Noto Sans CJK TC", serif; margin: auto 0; }}
ul {{ list-style: none; display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; }}
li {{ border-radius: 10px; padding: 16px 16px 14px; background: #34416f; }}
li.up {{ background: #c22f2b; }} li.down {{ background: #0c7551; }}
li span {{ display: block; font-size: 22px; white-space: nowrap; }} li b {{ font-size: 32px; }} li small {{ display: none; }}
</style><header><span>醒來就知道</span><span>{label}</span></header><h1>{headline}</h1><ul>{tiles}</ul></html>"""


def chrome() -> str | None:
    """A Chrome to draw with, when this machine has one and can write Chinese."""
    browser = next(filter(None, map(shutil.which, ("google-chrome", "chromium", "chromium-browser"))), None)
    if not browser or not shutil.which("fc-list"):
        return None
    fonts = subprocess.run(["fc-list", ":lang=zh-tw"], capture_output=True, text=True, check=False).stdout
    return browser if fonts.strip() else None


def draw_cards(out: Path, history: list[dict[str, Any]]) -> set[str]:
    """Draw the preview image of the newest days. A failure only means the general image is used."""
    browser = chrome()
    if not browser:
        print("No Chrome or no Chinese font here; pages use the general preview image.")
        return set()
    (out / "cards").mkdir(parents=True, exist_ok=True)
    drawn = set()
    with tempfile.TemporaryDirectory() as temp:
        for entry in [h for h in history if h.get("headline")][-CARD_DAYS:]:
            headline = entry["headline"]
            size = 74 if len(headline) <= 28 else 60 if len(headline) <= 48 else 48
            source, target = Path(temp) / "card.html", out / "cards" / f"{entry['date']}.png"
            source.write_text(CARD.format(size=size, headline=html.escape(headline), label=day_label(entry["date"]),
                                          tiles=tiles((entry.get("tiles") or [])[:6])), encoding="utf-8")
            try:
                subprocess.run([browser, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={temp}/profile",
                                "--window-size=1200,630", f"--screenshot={target}", source.as_uri()], capture_output=True, timeout=60, check=True)
            except (subprocess.SubprocessError, OSError) as error:
                print(f"Preview image for {entry['date']} failed: {error}")
            if target.is_file() and target.stat().st_size:
                drawn.add(entry["date"])
    return drawn


_SAFE_REL = re.compile(r"^(?:[a-zA-Z0-9._-]+/)*[a-zA-Z0-9._-]*(?:#[a-zA-Z0-9._-]+)?$")


def _safe_link(url: str | None, text: str) -> str:
    if isinstance(url, str) and re.match(r"^https?://", url, re.IGNORECASE):
        return f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{html.escape(text)}</a>'
    return html.escape(text)


def _safe_href(url: str | None, text: str) -> str:
    if isinstance(url, str):
        if re.match(r"^https?://", url, re.IGNORECASE):
            return f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{html.escape(text)}</a>'
        if url and not url.startswith(("/", ".")) and ".." not in url.split("/") and _SAFE_REL.fullmatch(url):
            return f'<a href="{html.escape(url)}">{html.escape(text)}</a>'
    return html.escape(text)


def _short_when(value: str | None) -> str:
    moment = parse_time(value)
    return f"{moment.month}/{moment.day} {moment:%H:%M}" if moment else ""


_LD_SCRIPT = re.compile(r'(<script type="application/ld\+json">)(.*?)(</script>)', re.DOTALL)


def _update_ld(page: str, updater: Any) -> str:
    """Parse the first JSON-LD script block, let updater modify it in place, and serialize it back safely."""
    match = _LD_SCRIPT.search(page)
    if not match:
        return page
    data = json.loads(match[2])
    updater(data)
    return page[:match.start(2)] + ld_json(data) + page[match.end(2):]


def _kpi_cards(items: list[dict[str, Any]]) -> str:
    return "".join(
        f'<div class="kpi-card tone-{html.escape(str(item.get("tone") or "navy"))}">'
        f'<div class="kpi-label">{html.escape(str(item.get("label") or ""))}</div>'
        f'<div class="kpi-value">{html.escape(str(item.get("value") or ""))}</div>'
        f'<div class="kpi-delta">{html.escape(str(item.get("delta") or ""))}</div>'
        "</div>"
        for item in items
    )


def _iso_timestamp(value: str | None) -> str:
    """Convert dates like '2027-01-02 06:00 TST' or '2027-01-02T05:40+08:00' into ISO 8601 for JSON-LD dateModified."""
    text = str(value or "").strip()
    if m := re.match(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::(\d{2}))?(?:\s*TST)?$", text):
        return f"{m[1]}T{m[2]}:{m[3] or '00'}+08:00"
    if m := re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})([+-]\d{2}:\d{2}|Z)$", text):
        return f"{m[1]}:00{m[2]}"
    if re.match(r"^\d{4}-\d{2}-\d{2}(?:T|$)", text):
        return text
    return ""


def fill_home(page: str, day: dict[str, Any], image: str, house: dict[str, Any] | None = None) -> str:
    """Pre-render the above-the-fold lead, housing highlight and weekly teaser into index.html for instant first paint, zero CLS, search engines and link previews.

    The search description stays the one written in index.html: it says what the site is, which earns more clicks
    from a results page than one day's news, and each day's news has its own page with its own description."""
    headline, summary = html.escape(day["headline"]), html.escape(day["summary"])
    generated_at = day.get("generatedAt") or ""
    built = parse_time(generated_at)
    stamp = f"{built.year}年{built.month}月{built.day}日 星期{WEEKDAYS[built.weekday()]}，{built:%H:%M} 更新" if built else day_label(day["date"])
    by_html = (">總結與翻譯由 AI 根據新聞標題整理，可能有誤，請以原文為準。</p>"
               if day.get("writtenBy", "rules") != "rules" else " hidden></p>")
    moves = day.get("tiles") or []
    tiles_html = f">{tiles(moves)}</ul>" if moves else " hidden></ul>"
    has_us = bool((day.get("night") or {}).get("us"))
    covered = ({"資金", "美股"} if has_us else {"資金"}) if moves else set()
    lines = [line for line in (day.get("brief") or []) if line.get("label") not in covered]
    if day.get("watch"):
        lines.append({"label": "今天留意", "text": day["watch"]})
    brief_parts = [
        f'<div><dt>{html.escape(line["label"])}</dt><dd>{_safe_link(line.get("url"), line["text"])}</dd></div>'
        for line in lines
    ]
    has_house = isinstance(house, dict) and bool(house.get("facts") or house.get("news"))
    house_lead = str(house.get("lead") or "").strip() if has_house else ""
    if house_lead:
        brief_parts.append(f'<div><dt>房市</dt><dd><a href="#house">{html.escape(house_lead)}</a></dd></div>')
    brief_html = "".join(brief_parts)
    ssr_attr = f' data-ssr="{html.escape(generated_at)}">' if generated_at else ">"
    day_url = f"{SITE_URL}daily/{day['date']}.html"
    modified = generated_at or f"{day['date']}T06:00:00+08:00"
    replacements: list[tuple[str, str]] = [
        (r'(<meta property="og:title" content=")[^"]*', f"{headline}｜醒來就知道"),
        (r'(<meta property="og:description" content=")[^"]*', html.escape(short(day["summary"]))),
        (r'(<meta property="og:image" content=")[^"]*', image),
        (r'(<section class="lead wrap" aria-labelledby="headline")>', ssr_attr),
        (r'(<p class="stamp" id="stamp">)[^<]*', html.escape(stamp)),
        (r'(<h1 id="headline">)[^<]*', _safe_link(day.get("headlineUrl"), day["headline"])),
        (r'(<p class="summary" id="summary">)[^<]*', summary),
        (r'(<p class="by" id="by") hidden></p>', by_html),
        (r'(<p class="share" id="share">)[^<]*', share_buttons(day_url, day["headline"])),
        (r'(<ul class="tiles" id="tiles" aria-label="昨晚行情")></ul>', tiles_html),
        (r'(<dl class="brief" id="brief" aria-label="數字與重點">)[^<]*', brief_html),
    ]
    if has_house:
        house_updated = str(house.get("updated") or "")
        house_stamp = f"{_short_when(house_updated)} 更新" if _short_when(house_updated) else ""
        facts_html = "".join(
            f'<div><dt>{html.escape(str(f.get("label") or ""))}</dt>'
            f'<dd class="value">{_safe_href(f.get("href"), str(f.get("value") or ""))}</dd>'
            f'<dd class="text">{html.escape(str(f.get("text") or ""))}</dd></div>'
            for f in (house.get("facts") or [])
        )
        news_html = "".join(
            f'<li>{_safe_link(item.get("link"), str(item.get("title") or ""))}'
            f'<span class="meta">{html.escape(_short_when(item.get("published")))}，{html.escape(str(item.get("source") or ""))}</span></li>'
            for item in (house.get("news") or [])
        )
        lead_attr = f' data-lead="{html.escape(house_lead)}"' if house_lead else ""
        replacements += [
            (r'(<section class="wrap block" id="house" aria-labelledby="house-title") hidden>', f' data-ssr="{html.escape(house_updated or "1")}"{lead_attr}>'),
            (r'(<p class="stamp" id="house-stamp">)[^<]*', html.escape(house_stamp)),
            (r'(<dl class="facts" id="house-facts">)[^<]*', facts_html),
            (r'(<ul class="house-news" id="house-news">)[^<]*', news_html),
        ]
    weekly = day.get("weekly")
    if isinstance(weekly, dict) and weekly.get("title"):
        period = str(weekly.get("period") or "")
        title = str(weekly.get("title") or "")
        subtitle = str(weekly.get("subtitle") or "")
        img = str(weekly.get("image") or "")
        img_tag = (
            f'<img src="{html.escape(img)}" alt="" loading="lazy" decoding="async" width="1344" height="756" />'
            if img and (re.match(r"^https?://", img, re.IGNORECASE) or (not img.startswith(("/", ".")) and ".." not in img.split("/") and _SAFE_REL.fullmatch(img)))
            else ""
        )
        weekly_html = (
            f' data-ssr="{html.escape(f"{period}|{title}")}">{img_tag}'
            f'<div><p class="meta">每週深度，{html.escape(period)}</p><h2>{html.escape(title)}</h2>'
            f'<p>{html.escape(subtitle)}</p><a class="go" href="weekly.html">讀這一期</a></div></section>'
        )
        replacements.append((r'(<section class="wrap block weekly" id="weekly") hidden></section>', weekly_html))
    for pattern, value in replacements:
        page, count = re.subn(pattern, lambda m, v=value: m[1] + v, page, count=1)
        if not count:
            raise ValueError(f"index.html no longer has {pattern}")

    def add_webpage(data: dict[str, Any]) -> None:
        graph = data.get("@graph")
        if not isinstance(graph, list):
            return
        graph[:] = [node for node in graph if node.get("@type") != "WebPage"]
        graph.insert(0, {
            "@type": "WebPage",
            "@id": f"{SITE_URL}#page",
            "url": SITE_URL,
            "name": f"{day['headline'][:110]}｜醒來就知道",
            "description": short(day["summary"]),
            "inLanguage": "zh-Hant-TW",
            "dateModified": modified,
            "isPartOf": {"@id": f"{SITE_URL}#website"},
            "publisher": {"@id": f"{SITE_URL}#org"},
            "primaryImageOfPage": {"@type": "ImageObject", "url": image, "width": 1200, "height": 630},
            "mainEntity": {"@type": "NewsArticle", "headline": day["headline"][:110], "url": day_url,
                           "datePublished": f"{day['date']}T06:00:00+08:00", "dateModified": modified},
        })

    return _update_ld(page, add_webpage)


def fill_weekly(page: str, data: dict[str, Any]) -> str:
    """Pre-render the latest weekly edition hero and enrich JSON-LD so crawlers and first paint never see loading text."""
    editions = data.get("editions") or []
    if not editions:
        return page
    latest_id = (data.get("meta") or {}).get("latestEditionId")
    ed = next((item for item in editions if item.get("id") == latest_id), editions[0])
    exec_html = "".join(f"<p>{html.escape(str(p))}</p>" for p in (ed.get("executiveSummary") or []))
    kpi_html = _kpi_cards(ed.get("kpiStrip") or [])
    cover = str(ed.get("coverImage") or "assets/hero-intel-cover.jpg")
    replacements = [
        (r'(<span id="nav-source-count">)[^<]*', str(len(ed.get("sources") or []))),
        (r'(<span class="meta-tag" id="edition-badge">)[^<]*', html.escape(str(ed.get("editionBadge") or ed.get("id") or ""))),
        (r'(<span class="meta-text" id="edition-period">)[^<]*', html.escape(f"情報窗口：{ed.get('periodLabel') or ''}")),
        (r'(<h1 id="edition-title" class="hero-title">)[^<]*', html.escape(str(ed.get("title") or ""))),
        (r'(<p id="edition-subtitle" class="hero-subtitle">)[^<]*', html.escape(str(ed.get("subtitle") or ""))),
        (r'(<div class="hero-exec-summary" id="executive-summary">)[^<]*', exec_html),
        (r'(<figcaption id="hero-cover-caption">)[^<]*', html.escape(str(ed.get("coverCaption") or ""))),
        (r'(<div class="kpi-strip" id="hero-kpi-strip" aria-label="本期關鍵量化指標">)[^<]*', kpi_html),
    ]
    if re.match(r"^(?:https?://|[a-zA-Z0-9._/-]+)$", cover):
        replacements.append((r'(<img id="hero-cover-img" src=")[^"]*', html.escape(cover)))
    for pattern, value in replacements:
        page, count = re.subn(pattern, lambda m, v=value: m[1] + v, page, count=1)
        if not count:
            raise ValueError(f"weekly.html no longer has {pattern}")

    def enrich_ld(ld: dict[str, Any]) -> None:
        for node in ld.get("@graph") or []:
            if node.get("@type") == "CollectionPage":
                if modified := _iso_timestamp(ed.get("publishedDate")):
                    node["dateModified"] = modified
                node["hasPart"] = [
                    {
                        "@type": "Article",
                        "headline": str(item.get("title") or "")[:110],
                        "description": short(str(item.get("subtitle") or ""), 140),
                        "url": f"{SITE_URL}weekly.html",
                        **({"datePublished": d} if (d := _iso_timestamp(item.get("publishedDate"))) else {}),
                    }
                    for item in editions
                ]
                break

    return _update_ld(page, enrich_ld)


def fill_tw_kols(page: str, data: dict[str, Any]) -> str:
    """Pre-render live freshness counters, KPI strip and JSON-LD dateModified into tw-kols.html."""
    profiles = data.get("profiles") or []
    videos = data.get("recentVideos") or []
    if not profiles:
        return page
    must_watch = sum(1 for p in profiles if p.get("signalTier") == "每日必追")
    kpis = [
        {"label": "精選追蹤台灣頻道", "value": str(len(profiles)), "delta": "官方 YouTube RSS 驗證", "tone": "navy"},
        {"label": "自動收錄最新影片", "value": str(len(videos)), "delta": "每日隨晨報滾動更新", "tone": "emerald"},
        {"label": "每日必追一線頻道", "value": str(must_watch), "delta": "游庭皓 / M平方 / 股癌 / 財女珍妮", "tone": "crimson"},
        {"label": "我收藏的必看頻道", "value": "0", "delta": "點擊卡片 ☆ 收藏保存本機", "tone": "amber"},
        {"label": "我的收看分析筆記", "value": "0", "delta": "支援一鍵匯出 JSON 備份", "tone": "navy"},
    ]
    for pattern, value in (
        (r'(<span id="nav-kol-video-count">)[^<]*', str(len(videos))),
        (r'(<span class="meta-text" id="twkol-period-note">)[^<]*', html.escape(str(data.get("periodNote") or ""))),
        (r'(<span class="meta-text" id="twkol-updated-at">)[^<]*', html.escape(f"RSS 最後同步：{data.get('updatedAt') or ''}")),
        (r'(<div class="kpi-strip kol-kpi-strip" id="twkol-kpi-strip">)[^<]*', _kpi_cards(kpis)),
    ):
        page, count = re.subn(pattern, lambda m, v=value: m[1] + v, page, count=1)
        if not count:
            raise ValueError(f"tw-kols.html no longer has {pattern}")

    modified = _iso_timestamp(data.get("updatedAt"))
    if modified:
        def enrich_ld(ld: dict[str, Any]) -> None:
            for node in ld.get("@graph") or []:
                if node.get("@type") == "CollectionPage":
                    node["dateModified"] = modified
                    break

        page = _update_ld(page, enrich_ld)
    return page


def _house_bars(rows: list[dict[str, Any]], unit: str, digits: int = 1) -> str:
    top = max((abs(float(r["v"])) for r in rows), default=0.1) or 0.1
    parts = []
    for r in rows:
        v = float(r["v"])
        width = max(0.6, abs(v) / top * 100)
        label = f'<a href="{html.escape(str(r["href"]))}">{html.escape(str(r["l"]))}</a>' if r.get("href") else html.escape(str(r["l"]))
        sign = "+" if v > 0 else ""
        hot = " hot" if r.get("hot") else ""
        parts.append(
            f'<div class="hb{hot}"><span class="hb-l">{label}</span>'
            f'<span class="hb-t"><i style="width:{width:.2f}%"></i></span>'
            f'<span class="hb-v">{sign}{v:,.{digits}f}{html.escape(unit)}</span></div>'
        )
    return f'<div class="hbars">{"".join(parts)}</div>'


def _house_thermo(title: str, t: dict[str, Any] | None) -> str:
    if not t:
        return ""
    lamps = "".join(
        f'<span class="lamp-{lamp}{" on" if lamp == t.get("lamp") else ""}"></span>'
        for lamp in ("blue", "yellow-blue", "green", "yellow-red", "red")
    )
    factors = "".join(
        f'<div class="factor"><span>{html.escape(str(f.get("name") or ""))}</span>'
        f'<span class="fv">{html.escape(str(f.get("val") or ""))}（{round(float(f.get("score") or 0)):,}分）</span>'
        f'<div class="bar"><i style="width:{max(4, float(f.get("score") or 0)):g}%"></i></div></div>'
        for f in (t.get("factors") or [])
    )
    return (
        f'<div class="thermo-head"><div><h3 style="margin:0">{html.escape(title)} <small>0–100 綜合燈號</small></h3>'
        f'<div class="note" style="margin:2px 0 0">{html.escape(str(t.get("desc") or ""))}</div></div>'
        f'<div class="thermo-score"><span class="num">{round(float(t.get("score") or 0)):,}</span>'
        f'<span class="lbl {html.escape(str(t.get("lamp") or ""))}">{html.escape(str(t.get("label") or ""))}</span>'
        f'<div class="lamps" title="藍(冷卻) → 黃藍(偏冷) → 綠(盤整) → 黃紅(偏熱) → 紅(過熱)">{lamps}</div></div></div>'
        f'<div class="factors">{factors}</div>'
    )


def fill_house_home(page: str, overview: dict[str, Any], meta: dict[str, Any] | None = None) -> str:
    """Pre-render /house/ landing view (#view-overview) and JSON-LD dateModified for instant first paint, zero CLS and crawlability."""
    if not overview:
        return page
    meta = meta or {}
    updated = str(meta.get("updated") or "")
    latest = str(overview.get("latest") or "")
    ssr_key = f"{updated}|{latest}"
    updated_text = f"更新於 {updated[:16].replace('T', ' ')}{'，實價登錄沿用前次資料' if meta.get('lvr_stale') else ''}" if updated else ""

    insights = overview.get("insights") or []
    mix = overview.get("mix") or {}
    lead = next((i for i in insights if i.get("slug") == "price-truth"), None)
    window = overview.get("window") or ["", ""]

    replacements: list[tuple[str, str]] = [
        (r'(<span class="updated" id="updated">)[^<]*', html.escape(updated_text)),
        (r'(<section class="view active" id="view-overview")>', f' data-ssr="{html.escape(ssr_key)}">'),
    ]
    if lead and all(mix.get(k) is not None for k in ("raw", "fixed", "same")):
        fig_bars = _house_bars([
            {"l": "全部成交中位數", "v": mix["raw"]},
            {"l": "同一行政區相比", "v": mix["fixed"]},
            {"l": "同一建案相比", "v": mix["same"], "hot": True},
        ], "%")
        fig_html = (
            f'<div class="fig-cap">全國預售大樓單價，一年變動</div>{fig_bars}'
            f'<div class="fig-note">{html.escape(str(window[0]))} 至 {html.escape(str(window[1]))} 對比前一年，'
            f'同建案 {round(float(mix.get("n_same") or 0)):,} 案</div>'
        )
        replacements += [
            (r'(<h1 id="hm-title">)[^<]*', html.escape(str(lead["title"]))),
            (r'(<p class="hm-lead" id="hm-lead">)[^<]*', "中位數上漲，可能只是今年賣的房子比較貴，不代表同樣的房子變貴。我們用全台實價登錄，把兩件事分開算。"),
            (r'(<button type="button" class="btn outline" id="hm-share" data-share=")[^"]*"',
             f'{html.escape(str(lead["title"]))}" data-url="{SITE_URL}house/insight/price-truth.html"'),
            (r'(<div class="hm-fig" id="hm-fig">)[^<]*', fig_html),
        ]

    ins_html = "".join(
        f'<a class="ins-card" href="insight/{html.escape(str(i["slug"]))}.html"><span class="tag teal">{html.escape(str(i["tag"]))}</span>'
        f'<strong>{html.escape(str(i["title"]))}</strong><span class="ins-stat">{html.escape(str(i["stat"]))}'
        f'<small>{html.escape(str(i["stat_label"]))}</small></span></a>'
        for i in insights if i.get("slug") != "price-truth"
    )
    mv_u = (overview.get("movers") or {}).get("u") or {}
    up_html = _house_bars([{"l": t["l"], "v": t["v"], "href": f'area/{t["id"]}.html'} for t in (mv_u.get("up") or [])], "%")
    down_html = _house_bars([{"l": t["l"], "v": t["v"], "href": f'area/{t["id"]}.html'} for t in (mv_u.get("down") or [])], "%")
    hot_html = "".join(
        f'<li><span class="rk">{idx}</span><div><b>{html.escape(str(p["s"]))}</b>'
        f'<a href="area/{html.escape(str(p["t"]))}.html">{html.escape(str(p.get("town") or ""))}</a></div>'
        f'<div class="hot-n"><b>{round(float(p["r"])):,} 戶</b><span>{float(p["m"]):,.1f} 萬/坪</span></div></li>'
        for idx, p in enumerate(overview.get("hot") or [], 1)
    )
    today_str = updated[:10]
    news_items = []
    for item in overview.get("news") or []:
        badge = '<span class="new">NEW</span>' if today_str and str(item.get("first_seen") or "")[:10] == today_str else ""
        pub = str(item.get("published") or "")[:16].replace("T", " ")
        news_items.append(
            f'<div class="news-item"><div>{badge}{_safe_link(item.get("link"), str(item.get("title") or ""))}</div>'
            f'<div class="src">{html.escape(str(item.get("source") or ""))}<br>{html.escape(pub)}</div></div>'
        )
    news_html = "".join(news_items) or '<div class="skeleton">目前無此類別新聞</div>'
    thermo = overview.get("thermometer") or {}

    replacements += [
        (r'(<p class="note" id="hm-latest">)[^<]*', html.escape(f"預售成交資料到 {latest}，每月 1、11、21 日更新" if latest else "")),
        (r'(<div class="ins-grid" id="hm-insights">)[^<]*', ins_html),
        (r'(<div id="hm-up">)[^<]*', up_html),
        (r'(<div id="hm-down">)[^<]*', down_html),
        (r'(<p class="note" id="hm-mv-note">)[^<]*', "中古大樓單價中位數，近 12 月與前 12 月相比，只列成交 100 筆以上的行政區。"),
        (r'(<ol class="hot" id="hm-hot">)[^<]*', hot_html),
        (r'(<div class="news-list" id="ov-news">)[^<]*', news_html),
        (r'(<div class="card" id="thermo-nat">)[^<]*', _house_thermo("全台房市溫度計", thermo.get("national"))),
        (r'(<div class="card" id="thermo-ng">)[^<]*', _house_thermo("南港房市溫度計", thermo.get("nangang"))),
    ]
    pj = overview.get("project") or {}
    if pj.get("ref_price") is not None:
        pj_text = f"參考價 {float(pj['ref_price']):,.1f} 萬/坪，已揭露 {round(float(pj.get('sold') or 0)):,} 戶。逐戶銷控表、樓層價差、鑑價壓力試算。"
        replacements.append((r'(<p id="hm-project">)[^<]*', html.escape(pj_text)))

    for pattern, value in replacements:
        page, count = re.subn(pattern, lambda m, v=value: m[1] + v, page, count=1)
        if not count:
            raise ValueError(f"house/index.html no longer has {pattern}")

    modified = _iso_timestamp(updated) or latest
    if modified:
        def enrich_ld(ld: dict[str, Any]) -> None:
            for node in ld.get("@graph") or []:
                if node.get("@type") == "WebPage":
                    node["dateModified"] = modified
                    break

        page = _update_ld(page, enrich_ld)
    return page
