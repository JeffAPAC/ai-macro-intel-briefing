"""由 site/data/explore.json 產生可被搜尋引擎收錄、可單獨分享的靜態頁。

    site/area/<郵遞區號>.html   各行政區房價行情
    site/insight/<主題>.html    買房真相短文
    site/sitemap.xml、site/robots.txt

產出不進 git，由 GitHub Actions 在部署前重建。單獨執行：python3 scripts/build_pages.py
"""
from __future__ import annotations

import html
import json
import math
import re
import shutil
from collections import defaultdict
from urllib.parse import quote

from common import OUT, SITE, load_config, read_json, write_json

ROOMS = {"1": "1 房", "2": "2 房", "3": "3 房", "4": "4 房以上"}
VERSION = "20261231b"
CITY_ORDER = ["臺北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣", "苗栗縣", "臺中市", "彰化縣", "南投縣", "雲林縣",
              "嘉義市", "嘉義縣", "臺南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "臺東縣", "澎湖縣", "金門縣", "連江縣"]


def e(s) -> str:
    return html.escape(str(s), quote=True)


def n1(v) -> str:
    return "—" if v is None else f"{v:,.1f}"


def n0(v) -> str:
    return "—" if v is None else f"{v:,.0f}"


def chg(v, digits=1) -> str:
    if v is None:
        return "樣本不足"
    if round(v, digits) == 0:
        return "持平"
    return f"{'漲' if v > 0 else '跌'} {abs(v):.{digits}f}%"


def pct_html(v) -> str:
    if v is None:
        return '<span class="neutral">—</span>'
    return f'<span class="{"up" if v > 0 else "down"}">{v:+.1f}%</span>' if round(v, 1) else '<span class="neutral">0.0%</span>'


def full_name(t) -> str:
    return t["c"] if t["c"] == t["d"] else t["c"] + t["d"]


def month_label(m: str) -> str:
    return f"{m[:4]} 年 {int(m[5:])} 月"


def share_bar(text: str, url: str) -> str:
    line = f"https://social-plugins.line.me/lineit/share?url={quote(url, safe='')}"
    fb = f"https://www.facebook.com/sharer/sharer.php?u={quote(url, safe='')}"
    return (f'<div class="share-bar"><button type="button" class="btn" data-share="{e(text)}" data-url="{e(url)}">分享這頁</button>'
            f'<a class="btn ghost" href="{e(line)}" target="_blank" rel="noopener">傳到 LINE</a>'
            f'<a class="btn ghost" href="{e(fb)}" target="_blank" rel="noopener">Facebook</a></div>')


def shell(
    base: str,
    path: str,
    title: str,
    desc: str,
    body: str,
    crumbs: list,
    scripts: str = "",
    active: str = "",
    page_type: str = "WebPage",
    modified: str = "",
    published: str = "",
) -> str:
    page_url = base + path
    site_root = base.removesuffix("house/")
    image_url = f"{base}og.png"
    image = {"@type": "ImageObject", "url": image_url, "width": 1200, "height": 630}
    ld_crumbs = ([("醒來就知道", site_root)] if site_root != base else []) + [
        ("台灣房價真相" if name == "首頁" and p == "" else name, base + p) for name, p in crumbs
    ]
    node = {
        "@type": page_type,
        "@id": f"{page_url}#page",
        "url": page_url,
        "name": title,
        "description": desc,
        "inLanguage": "zh-Hant-TW",
        "isPartOf": {"@id": f"{site_root}#website"},
        "publisher": {"@id": f"{site_root}#org"},
    }
    if modified:
        node["dateModified"] = modified
    article_meta = ""
    if page_type == "Article":
        pub = published or modified
        if pub:
            node["datePublished"] = pub
            article_meta += f'<meta property="article:published_time" content="{e(pub)}">\n'
        if modified:
            article_meta += f'<meta property="article:modified_time" content="{e(modified)}">\n'
        node["headline"] = title[:110]
        node["mainEntityOfPage"] = page_url
        node["author"] = {"@id": f"{site_root}#org"}
        node["image"] = image
    else:
        node["breadcrumb"] = {"@id": f"{page_url}#breadcrumb"}
        node["primaryImageOfPage"] = image
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            node,
            {
                "@type": "BreadcrumbList",
                "@id": f"{page_url}#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": name, "item": item_url}
                    for i, (name, item_url) in enumerate(ld_crumbs)
                ],
            },
            {"@type": "WebSite", "@id": f"{site_root}#website", "url": site_root, "name": "醒來就知道"},
            {
                "@type": "Organization",
                "@id": f"{site_root}#org",
                "name": "醒來就知道 WakeBriefing",
                "url": site_root,
                "sameAs": ["https://github.com/JeffAPAC/ai-macro-intel-briefing"],
            },
        ],
    }
    og_type = "article" if page_type == "Article" else "website"
    nav = [("../index.html#overview", "首頁", ""), ("../index.html#budget", "預算找房", ""), ("../index.html#rank", "建案排行", ""),
           ("../area/index.html", "各區房價", "area"), ("../insight/index.html", "買房真相", "insight"),
           ("../index.html#rates", "利率・政策", ""), ("../index.html#news", "新聞", "")]
    def nav_link(href: str, label: str, key: str) -> str:
        attrs = []
        if key and key == active:
            attrs.append('class="active"')
        if href == f"../{path}":
            attrs.append('aria-current="page"')
        extra = (" " + " ".join(attrs)) if attrs else ""
        return f'<a href="{href}"{extra}>{label}</a>'

    links = "".join(nav_link(h, t, k) for h, t, k in nav)
    trail = " › ".join(f'<a href="{e(base + p)}">{e(name)}</a>' for name, p in crumbs[:-1])
    ld_json = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(page_url)}">
<meta name="robots" content="max-image-preview:large">
<meta property="og:type" content="{og_type}">
<meta property="og:locale" content="zh_TW">
<meta property="og:site_name" content="台灣房價真相">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(page_url)}">
<meta property="og:image" content="{e(image_url)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
{article_meta}<link rel="icon" href="../favicon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@600;700&display=swap" media="print" onload="this.media='all'">
<noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@600;700&display=swap"></noscript>
<link rel="stylesheet" href="../style.css?v={VERSION}">
<script type="application/ld+json">{ld_json}</script>
<script src="../share.js?v={VERSION}" defer></script>
{scripts}</head>
<body>
<a class="skip" href="#main">跳到主要內容</a>
<header class="topbar"><div class="topbar-inner">
<div class="brand"><a class="home-link" href="../../">← 醒來就知道</a><a class="brand-name" href="../index.html">台灣房價真相</a><span class="sub">用實價登錄，把行情講清楚</span></div>
<nav class="tabs" aria-label="主選單">{links}</nav>
</div></header>
<main id="main" class="static" tabindex="-1">
<nav class="crumbs" aria-label="麵包屑">{trail}</nav>
{body}
</main>
<footer>資料來源：內政部實價登錄開放資料、中央銀行。單價已扣除車位，排除特殊交易與已解約案件。僅供參考，不構成投資建議。<a href="../../about.html">關於我們</a></footer>
</body>
</html>
"""


def bars(rows: list, unit: str, digits=1, signed=False) -> str:
    """rows: (標籤, 數值, 是否強調, 連結或 None)。純 HTML 長條，數值直接標在旁邊。"""
    vals = [v for _, v, *_ in rows if v is not None]
    top = max(map(abs, vals), default=1) or 1
    split = signed and min(vals, default=0) < 0 < max(vals, default=0)  # 有正有負時以中線為零
    out = []
    for label, v, hot, href in rows:
        name = f'<a href="{e(href)}">{e(label)}</a>' if href else e(label)
        val = "—" if v is None else (f"{v:+.{digits}f}" if signed and round(v, digits) else f"{v:,.{digits}f}")
        width = 0 if v is None else max(0.6, abs(v) / top * 100)
        cls = "hot" if hot else ""
        style = f"width:{width:.1f}%"
        if split:
            style = f"width:{width / 2:.1f}%;margin-left:{50 - width / 2 if v < 0 else 50:.1f}%"
            cls += " split"
        out.append(f'<div class="hb {cls}"><span class="hb-l">{name}</span>'
                   f'<span class="hb-t"><i style="{style}"></i></span><span class="hb-v">{val}{unit}</span></div>')
    return f'<div class="hbars">{"".join(out)}</div>'


def table(head: list, rows: list) -> str:
    th = "".join(f'<th scope="col"{" class=n" if num else ""}>{e(h)}</th>' for h, num in head)
    body = "".join("<tr>" + "".join(f'<td{" class=n" if head[i][1] else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tbl-wrap"><table class="plain"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def _fmt_tick(v: float) -> str:
    return f"{v:.0f}" if abs(v - round(v)) < 1e-6 else f"{v:.1f}"


def trend_svg(name: str, labels: list[str], series: list[dict]) -> str:
    """以純 inline SVG 繪製行政區每季單價走勢，取代 205 KB 的 Chart.js，首繪即顯示且支援無障礙。"""
    vals = [v for s in series for v in s["data"] if v is not None]
    if not labels or not vals:
        return ""
    width, height = 680, 260
    left, right, top, bottom = 48.0, 18.0, 16.0, 34.0
    plot_w, plot_h = width - left - right, height - top - bottom

    lo, hi = min(vals), max(vals)
    if hi == lo:
        pad = max(1.0, abs(lo) * 0.1)
        lo, hi = max(0.0, lo - pad), hi + pad
    raw_step = (hi - lo) / 4
    mag = 10 ** math.floor(math.log10(raw_step))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw_step)
    y_min = max(0.0, math.floor(lo / step) * step)
    y_max = math.ceil(hi / step) * step
    if y_max <= y_min:
        y_max = y_min + step

    y_ticks = []
    k = 0
    while y_min + k * step <= y_max + step * 1e-6:
        y_ticks.append(round(y_min + k * step, 4))
        k += 1

    n = len(labels)
    if n <= 7:
        x_ticks = list(range(n))
    else:
        step_x = max(1, math.ceil((n - 1) / 6))
        x_ticks = list(range(0, n, step_x))
        if x_ticks[-1] != n - 1:
            if (n - 1) - x_ticks[-1] < step_x / 2:
                x_ticks[-1] = n - 1
            else:
                x_ticks.append(n - 1)

    def x_at(idx: int) -> float:
        return left + (plot_w / 2 if n == 1 else idx / (n - 1) * plot_w)

    def y_at(v: float) -> float:
        return top + (1.0 - (v - y_min) / (y_max - y_min)) * plot_h

    parts: list[str] = []
    for tick in y_ticks:
        yp = y_at(tick)
        parts.append(f'<line class="trend-grid" x1="{left:.0f}" y1="{yp:.1f}" x2="{width - right:.0f}" y2="{yp:.1f}" />')
        parts.append(f'<text class="trend-y" x="{left - 8:.0f}" y="{yp + 4:.1f}" text-anchor="end">{e(_fmt_tick(tick))}</text>')
    for idx in x_ticks:
        xp = x_at(idx)
        anchor = "start" if idx == 0 else "end" if idx == n - 1 else "middle"
        parts.append(f'<text class="trend-x" x="{xp:.1f}" y="{height - 10:.0f}" text-anchor="{anchor}">{e(labels[idx])}</text>')

    parts.append(f'<line class="trend-guide" x1="{left:.0f}" y1="{top:.0f}" x2="{left:.0f}" y2="{height - bottom:.0f}" />')

    cls_for = {"預售屋": "s-pre", "中古大樓": "s-used"}
    summaries: list[str] = []
    for s_idx, s in enumerate(series):
        cls = cls_for.get(s["label"], "s-pre" if s_idx == 0 else "s-used")
        pts = [(i, v) for i, v in enumerate(s["data"]) if v is not None]
        if not pts:
            continue
        d_path = " ".join(f'{"M" if j == 0 else "L"}{x_at(i):.1f} {y_at(v):.1f}' for j, (i, v) in enumerate(pts))
        if len(pts) >= 2:
            parts.append(f'<path class="trend-line {cls}" d="{d_path}" />')
        for i, v in pts:
            parts.append(f'<circle class="trend-dot {cls}" cx="{x_at(i):.1f}" cy="{y_at(v):.1f}" r="3.2" data-i="{i}" />')
        s_vals = [v for _, v in pts]
        last_i, last_v = pts[-1]
        summaries.append(f'{s["label"]} {n1(min(s_vals))}–{n1(max(s_vals))} 萬/坪（最新 {labels[last_i]} 為 {n1(last_v)} 萬/坪）')

    aria = f'{name}每季單價走勢（{labels[0]} 至 {labels[-1]}）：{"；".join(summaries)}'
    last_idx = max((i for s in series for i, v in enumerate(s["data"]) if v is not None), default=n - 1)
    latest_bits = [f'{s["label"]} {n1(s["data"][last_idx])} 萬/坪' for s in series if s["data"][last_idx] is not None]
    default_readout = f'{labels[last_idx]}：{" · ".join(latest_bits)}'
    legend = (
        '<ul class="trend-legend" aria-hidden="true">'
        + "".join(f'<li><i class="{cls_for.get(s["label"], "s-pre" if idx == 0 else "s-used")}"></i>{e(s["label"])}</li>' for idx, s in enumerate(series))
        + "</ul>"
        if len(series) > 1
        else ""
    )
    svg = (
        f'<svg id="trend-svg" class="trend-svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" tabindex="0" aria-label="{e(aria)}" data-plot="{left:.0f},{width - right:.0f}" '
        f'xmlns="http://www.w3.org/2000/svg"><title>{e(aria)}</title>{"".join(parts)}</svg>'
    )
    return (
        f'<div class="trend-chart" id="trend">'
        f'<p class="trend-readout" id="trend-readout" aria-live="polite" data-default="{e(default_readout)}">{e(default_readout)}</p>'
        f'{svg}{legend}</div>'
    )


# ---------------------------------------------------------------- 行政區頁
def area_page(t: dict, x: dict, base: str) -> tuple[str, str]:
    name, year = full_name(t), x["window"][1][:4]
    p, u, nw, same = t["p"], t["u"], t["n"], t["same"]
    span = f"{month_label(x['window'][0])}至 {month_label(x['window'][1])}"
    parts = ([f"預售 {n1(p['m'])} 萬/坪"] if p else []) + ([f"中古大樓 {n1(u['m'])} 萬/坪"] if u else [])
    title = f"{name}房價 {year}｜{'、'.join(parts)}"
    projects = [q for q in x["projects"] if q["t"] == t["id"]]
    desc = f"{name}近 12 個月實價登錄行情：{'，'.join(parts)}。"
    if p and p["t"].get("2"):
        desc += f"預售 2 房總價中位數 {n0(p['t']['2'][3])} 萬。"
    if projects:
        desc += f"含 {'、'.join(q['s'] for q in projects[:3])} 等 {len(projects)} 個建案成交價。"

    def kpi(k, v, unit, d):
        return f'<div class="card kpi"><div class="k">{k}</div><div class="v">{v}<small>{unit}</small></div><div class="d">{d}</div></div>'

    tiles = []
    for lbl, k in (("預售屋單價", p), ("中古大樓單價", u), ("新成屋單價（屋齡 3 年內）", nw)):
        if k:
            tiles.append(kpi(lbl, n1(k["m"]), "萬/坪", f"{n0(k['n'])} 筆，年變動 {pct_html(k['y'])}"))
    if same:
        tiles.append(kpi("同建案年變動", f"{same['v']:+.1f}" if same['v'] else "0.0", "%", f"{same['n']} 個建案前後期相比，排除新案拉高或拉低"))
    body = [f"<h1>{e(name)}房價行情</h1>", f'<p class="lede">{span}的實價登錄統計，單價已扣車位。</p>',
            f'<div class="grid g{min(4, max(2, len(tiles)))}">{"".join(tiles)}</div>']

    if p and same and p["y"] is not None and abs(p["y"] - same["v"]) >= 5:
        body.append(f'<div class="callout mt"><b>先別被中位數騙了</b><p>{e(name)}預售單價中位數一年{chg(p["y"])}，但拿同一個建案前後期相比，'
                    f'中位數是{chg(same["v"])}（{same["n"]} 案）。差距多半來自這一年賣的建案不同，而不是同樣的房子變貴或變便宜。'
                    f'<a href="../insight/price-truth.html">看全台拆解</a></p></div>')

    series = [s for s in ({"label": "預售屋", "data": p["q"]} if p else None, {"label": "中古大樓", "data": u["q"]} if u else None)
              if s and sum(v is not None for v in s["data"]) >= 4]
    if series:
        payload = json.dumps({"labels": x["quarters"], "series": series}, ensure_ascii=False).replace("<", "\\u003c")
        rows = [[q, *(n1(s["data"][i]) for s in series)] for i, q in enumerate(x["quarters"])]
        body.append(f'<section class="card mt"><h2>單價走勢 <small>每季中位數，萬/坪</small></h2>{trend_svg(name, x["quarters"], series)}'
                    f'<script type="application/json" id="trend-data">{payload}</script>'
                    f'<details class="data-table"><summary>看數字表</summary>{table([("季", 0), *((s["label"], 1) for s in series)], rows[::-1])}</details>'
                    f'<p class="note">單季不足 5 筆不顯示，最近一季尚未申報完整。滑鼠移過或聚焦圖表後按左右方向鍵可檢視各季數字。</p></section>')

    rows = []
    for lbl, k in (("預售屋", p), ("中古大樓", u)):
        for rm, v in ((k or {}).get("t") or {}).items():
            rows.append([f"{lbl} {ROOMS[rm]}", f"<b>{n0(v[3])}</b>", f"{n0(v[2])}–{n0(v[4])}", n1(v[6]), n0(v[0])])
    if rows:
        body.append(f'<section class="card mt"><h2>在{e(t["d"])}買房要準備多少？ <small>總價，萬元</small></h2>'
                    + table([("類型", 0), ("中位總價", 1), ("一半成交落在", 1), ("坪數", 1), ("筆數", 1)], rows)
                    + '<p class="note">總價依申報金額，含車位時一併計入。坪數為扣車位後權狀坪數。</p>'
                    f'<p><a class="btn" href="../index.html#budget?c={quote(t["c"])}">用我的預算試算能買哪一區</a></p></section>')

    if projects:
        rows = [[f"<b>{e(q['s'])}</b>", n1(q["m"]), f"{n0(q['lo'])}–{n0(q['hi'])}", n0(q["p"]), n1(q["a"]), n0(q["n"]), pct_html(q["y"])]
                for q in projects[:25]]
        body.append(f'<section class="card mt"><h2>{e(t["d"])}預售建案實登 <small>近一年成交 5 筆以上，依筆數排序</small></h2>'
                    + table([("建案", 0), ("中位單價", 1), ("常見區間", 1), ("總價(萬)", 1), ("坪數", 1), ("近一年筆數", 1), ("同案年變動", 1)], rows)
                    + '<p class="note">常見區間為第 10 到第 90 百分位。□ 為內政部開放資料無法顯示的罕用字。</p></section>')

    kind = "p" if p else "u"
    peers = sorted((q for q in x["towns"] if q["c"] == t["c"] and q[kind]), key=lambda q: -q[kind]["m"])
    if len(peers) > 1:
        body.append(f'<section class="card mt"><h2>{e(t["c"])}各區比較 <small>{"預售屋" if kind == "p" else "中古大樓"}中位單價</small></h2>'
                    + bars([(q["d"], q[kind]["m"], q["id"] == t["id"], f"{q['id']}.html") for q in peers], " 萬") + "</section>")
    path = f"area/{t['id']}.html"
    body.append(share_bar(f"{name}房價：{'、'.join(parts)}", base + path))
    scripts = f'<script src="../area.js?v={VERSION}" defer></script>\n' if series else ""
    crumbs = [("首頁", ""), ("各區房價", "area/index.html"), (name, path)]
    return path, shell(base, path, title, desc, "\n".join(body), crumbs, scripts, "area", modified=x["latest"])


def area_index(x: dict, base: str) -> tuple[str, str]:
    groups = defaultdict(list)
    for t in x["towns"]:
        groups[t["c"]].append(t)
    body = ["<h1>全台各區房價</h1>",
            f'<p class="lede">{len(x["towns"])} 個行政區的預售屋與中古大樓行情，近 12 個月成交不足 10 筆的行政區不列入。</p>']
    for c in CITY_ORDER:
        ts = sorted(groups.get(c, []), key=lambda t: -((t["p"] or t["u"])["m"]))
        if ts:
            cells = "".join(f'<a class="town" href="{t["id"]}.html"><b>{e(t["d"])}</b>'
                            f'<span>{"預售 " + n1(t["p"]["m"]) if t["p"] else "中古 " + n1(t["u"]["m"])} 萬</span></a>' for t in ts)
            body.append(f'<section class="mt"><h2>{e(c)}</h2><div class="towns">{cells}</div></section>')
    path = "area/index.html"
    return path, shell(base, path, "全台各行政區房價查詢｜預售屋、中古大樓實價登錄行情",
                       f"查詢全台 {len(x['towns'])} 個行政區的預售屋與中古大樓每坪單價、總價與熱銷建案，依內政部實價登錄計算。",
                       "\n".join(body), [("首頁", ""), ("各區房價", path)], active="area", page_type="CollectionPage", modified=x["latest"])


# ---------------------------------------------------------------- 買房真相
def payment(price_wan: float, rate: float, ltv=.8, years=30) -> float:
    r, n = rate / 1200, years * 12
    return price_wan * ltv * 10000 * r * (1 + r) ** n / ((1 + r) ** n - 1)


def insights(x: dict, rates: dict | None) -> list[dict]:
    lab, out = x["lab"], []
    towns = {t["id"]: t for t in x["towns"]}
    mix = lab["mix"]
    m = mix["national"]
    if m["raw"] is not None and m["same"] is not None:
        gap = abs(m["raw"] - m["same"]) >= 3
        ex = max((t for t in towns.values() if t["same"] and t["p"] and t["p"]["y"] is not None and t["p"]["n"] >= 100),
                 key=lambda t: abs(t["p"]["y"] - t["same"]["v"]), default=None)
        ex_html = (f"<p>近一年預售成交 100 筆以上的行政區裡，差距最大的是{e(full_name(ex))}：預售單價中位數一年{chg(ex['p']['y'])}，"
                   f"同建案比卻是{chg(ex['same']['v'])}（{ex['same']['n']} 案）。</p>" if ex else "")
        out.append({
            "slug": "price-truth", "tag": "漲幅拆解",
            "title": f"預售屋一年{chg(m['raw'])}？同一個建案其實{chg(m['same'])}" if gap else f"預售屋一年{chg(m['raw'])}，同建案{chg(m['same'])}",
            "lead": f"全國預售大樓單價中位數一年{chg(m['raw'])}。但只比同一個行政區是{chg(m['fixed'])}，只比同一個建案是{chg(m['same'])}。",
            "stat": f"{m['same']:+.1f}%", "stat_label": f"同建案年變動，{n0(m['n_same'])} 案中位數",
            "html": "<h2>三種算法，三個答案</h2>"
                    + bars([("全部成交的中位數", m["raw"], False, None), ("同一行政區相比", m["fixed"], False, None),
                            ("同一建案相比", m["same"], True, None)], "%", signed=True)
                    + "<p>中位數是把這一年賣掉的房子排隊取中間那間。如果今年高價區、高價案賣得比較多，中位數自然往上跑，就算每一間房子的價格都沒變。</p>"
                    + ex_html + "<h2>各都會區</h2>"
                    + table([("縣市", 0), ("全部中位數", 1), ("同行政區", 1), ("同建案", 1), ("比較案數", 1)],
                            [[c["city"], pct_html(c["raw"]), pct_html(c["fixed"]), f"<b>{pct_html(c['same'])}</b>", n0(c["n_same"])] for c in mix["cities"]]),
            "method": f"比較 {x['window'][0]} 至 {x['window'][1]} 與前一年同期。同行政區以兩期成交筆數加權；同建案只拿同一棟前後期相比，兩期各至少 5 筆，計算每案變動後取中位數。"
                      "同建案比較也有限制：越晚賣的戶別條件可能較差，會低估實際調價；同案只有部分建案跨越兩期。"})
    fl = lab["floor"]
    if fl:
        four = fl["four"]
        cheap = four["v"] < 0
        ex_diff = abs(1500 * four["v"] / 100)
        out.append({
            "slug": "fourth-floor", "tag": "四樓折價",
            "title": f"買四樓真的比較便宜嗎？只差 {abs(four['v']):.1f}%" if cheap else "買四樓比較便宜？資料說沒有",
            "lead": f"同一建案、同樣坪數，四樓單價與三樓、五樓的平均相比{'便宜' if cheap else '貴'} {abs(four['v']):.2f}%，1,500 萬的房子約差 {ex_diff:.0f} 萬。",
            "stat": f"{four['v']:+.2f}%", "stat_label": f"四樓相對上下樓，{n0(four['n'])} 組比較",
            "html": "<h2>各樓層與上下樓平均的差距</h2>"
                    + bars([(f"{r['f']} 樓", r["v"], r["f"] == 4, None) for r in fl["relative"]], "%", 2, True)
                    + f"<p>比較 {n0(four['n'])} 組同建案、同坪數的上下樓後，{four['cheaper']}% 的四樓確實比較便宜，但幅度很小。其他樓層幾乎貼著零。</p>"
                    + "<h2>哪裡最在意四樓？</h2>"
                    + bars([(c["city"], c["v"], False, None) for c in sorted(fl["four_city"], key=lambda c: c["v"])], "%", 2, True),
            "method": "資料為 2021 年 7 月起的預售大樓與華廈。以同建案且扣車位坪數相同者視為同一垂直戶型，每組須同時有該樓層與上下各一層的成交，取差距中位數。"})
        s = fl["slope"]
        out.append({
            "slug": "floor-premium", "tag": "樓層溢價",
            "title": f"高樓層貴多少？每高一層約多 {s:.1f}%",
            "lead": f"同一建案、同樣坪數，每往上一層單價約多 {s:.2f}%。5 樓換到 15 樓，1,500 萬的房子大約多 {1500 * ((1 + s / 100) ** 10 - 1):.0f} 萬。",
            "stat": f"+{s:.2f}%", "stat_label": f"每高一層，{n0(fl['slope_n'])} 組垂直戶型",
            "html": "<h2>各都會區每高一層的價差</h2>"
                    + bars([(c["city"], c["v"], False, None) for c in sorted(fl["slope_city"], key=lambda c: -c["v"])], "%", 2)
                    + "<p>看屋時可以拿這個數字當基準：如果建商的樓層價差明顯高於當地水準，就有議價的理由；如果差不多，選低樓層省下的錢其實有限。</p>",
            "method": "同建案且同坪數的戶型，須有 4 個以上樓層成交、最高與最低相差 5 層以上，以對數迴歸估計每層變動率後取中位數。景觀、採光等條件未另外調整。"})
    age = lab["age"]
    if len(age) >= 5:
        label = lambda a: "40 年以上" if a == 40 else f"{a}–{a + 4} 年"  # noqa: E731
        a25 = next((a for a in age if a["age"] == 25), age[-1])
        out.append({
            "slug": "building-age", "tag": "屋齡折價",
            "title": f"老房子便宜多少？屋齡 {label(a25['age'])}比新大樓低約 {100 - round(a25['v'])}%",
            "lead": f"同一行政區裡，屋齡 {label(a25['age'])}的大樓單價大約是 5 年內新大樓的 {round(a25['v'])}%。",
            "stat": f"{round(a25['v'])}%", "stat_label": f"屋齡 {label(a25['age'])}，新大樓 = 100%",
            "html": "<h2>各屋齡單價相對同區新大樓</h2>"
                    + bars([(label(a["age"]), a["v"], a["age"] == a25["age"], None) for a in age], "%", 0)
                    + "<p>這是不同房子之間的比較，不是同一棟房子變老的紀錄。老房子常在較早發展、地段較好的位置，單看屋齡可能低估折舊；老大樓公設比通常較低，"
                      "同樣權狀坪數室內更大，實際可用空間的價差會再小一些。</p>",
            "method": "近兩年電梯大樓與華廈買賣成交，各行政區須有 20 筆以上 5 年內新大樓作為基準。"})
    if rates and rates.get("rate"):
        by_y = defaultdict(list)
        for mth, r in zip(rates["months"], rates["rate"]):
            if r is not None:
                by_y[mth[:4]].append(r)
        rows = [(y["y"], y["price"], y["area"], sum(by_y[y["y"]]) / len(by_y[y["y"]])) for y in lab["year"] if by_y.get(y["y"])]
        if len(rows) >= 3:
            pay = [(y, payment(p, r)) for y, p, _, r in rows]
            first, last = pay[0], pay[-1]
            out.append({
                "slug": "monthly-payment", "tag": "月付壓力",
                "title": f"買一間中位數預售屋，月付從 {first[1] / 10000:.1f} 萬變 {last[1] / 10000:.1f} 萬",
                "lead": f"{first[0]} 年全國預售大樓總價中位數 {n0(rows[0][1])} 萬，{last[0]} 年是 {n0(rows[-1][1])} 萬。以貸八成、30 年計算，月付{'增加' if last[1] > first[1] else '減少'} {abs(last[1] / first[1] - 1) * 100:.0f}%。",
                "stat": f"{n0(last[1])} 元", "stat_label": f"{last[0]} 年中位數預售屋月付",
                "html": "<h2>各年度月付金 <small>元／月</small></h2>" + bars([(f"{y} 年", v, y == last[0], None) for y, v in pay], " 元", 0)
                        + table([("年度", 0), ("總價中位數(萬)", 1), ("坪數中位數", 1), ("平均房貸利率", 1), ("月付(元)", 1)],
                                [[y, n0(p), n1(a), f"{r:.2f}%", n0(payment(p, r))] for y, p, a, r in rows])
                        + "<p>總價中位數會受每年推案地點影響，不等於同一間房子的漲幅。預售屋要到交屋才開始繳房貸，實際利率以屆時為準。</p>",
                "method": f"{rows[0][0]} 年只含 7 月以後；{last[0]} 年統計至 {x['latest']}。利率為央行五大銀行新承做購屋貸款利率的年平均，本息平均攤還、無寬限期。"})
    return out


def insight_page(i: dict, items: list, base: str, modified: str = "") -> tuple[str, str]:
    path = f"insight/{i['slug']}.html"
    more = "".join(card(o, "") for o in items if o is not i)
    body = (f'<article class="article"><span class="tag teal">{e(i["tag"])}</span><h1>{e(i["title"])}</h1><p class="lede">{e(i["lead"])}</p>'
            f'{i["html"]}<div class="method-box"><b>怎麼算的</b><p>{e(i["method"])}</p></div>{share_bar(i["title"], base + path)}</article>'
            f'<h2 class="mt">繼續看</h2><div class="ins-grid">{more}</div>')
    return path, shell(base, path, i["title"] + "｜台灣房價真相", i["lead"], body,
                       [("首頁", ""), ("買房真相", "insight/index.html"), (i["tag"], path)], active="insight", page_type="Article", modified=modified)


def card(i: dict, prefix: str) -> str:
    return (f'<a class="ins-card" href="{prefix}{i["slug"]}.html"><span class="tag teal">{e(i["tag"])}</span>'
            f'<strong>{e(i["title"])}</strong><span class="ins-stat">{e(i["stat"])}<small>{e(i["stat_label"])}</small></span></a>')


def overview_data(
    x: dict,
    items: list,
    thermometer: dict | None = None,
    project: dict | None = None,
    news: dict | None = None,
) -> dict:
    """精簡首頁載入資料，免在首頁下載完整 explore.json、news.json 與 project.json。"""
    towns_by_id = {t["id"]: full_name(t) for t in x.get("towns", [])}
    movers = {}
    for kind in ("u", "p"):
        eligible = [t for t in x.get("towns", []) if (t.get(kind) or {}).get("y") is not None and t[kind].get("n", 0) >= 100]
        up = sorted((t for t in eligible if t[kind]["y"] > 0), key=lambda t: t[kind]["y"], reverse=True)[:7]
        down = sorted((t for t in eligible if t[kind]["y"] < 0), key=lambda t: t[kind]["y"])[:7]
        movers[kind] = {
            "up": [{"id": t["id"], "l": full_name(t), "v": t[kind]["y"]} for t in up],
            "down": [{"id": t["id"], "l": full_name(t), "v": t[kind]["y"]} for t in down],
        }
    hot = [
        {"s": p["s"], "t": p["t"], "town": towns_by_id.get(p["t"], ""), "r": p["r"], "m": p["m"]}
        for p in sorted(x.get("projects", []), key=lambda p: p["r"], reverse=True)[:8]
    ]
    seen: set[str] = set()
    top_news: list[dict] = []
    if isinstance(news, dict):
        for item in [*(news.get("全台房市") or [])[:14], *(news.get("政策利率") or [])[:10]]:
            key = re.sub(r"\s+", "", item.get("title") or "")
            if key and key not in seen:
                seen.add(key)
                top_news.append({k: item[k] for k in ("title", "link", "source", "published", "first_seen") if k in item})
        top_news.sort(key=lambda i: i.get("published") or "", reverse=True)
    pj = {"ref_price": project.get("ref_price"), "sold": project.get("sold")} if isinstance(project, dict) else None
    return {
        "window": x.get("window", []),
        "latest": x.get("latest", ""),
        "mix": ((x.get("lab") or {}).get("mix") or {}).get("national", {}),
        "insights": [{k: i[k] for k in ("slug", "tag", "title", "stat", "stat_label")} for i in items],
        "movers": movers,
        "hot": hot,
        "thermometer": thermometer,
        "project": pj,
        "news": top_news[:8],
    }


def main() -> None:
    base = load_config()["site_url"]
    x = read_json(OUT / "explore.json")
    items = insights(x, read_json(OUT / "rates.json"))
    pages = [area_index(x, base), *(area_page(t, x, base) for t in x["towns"]), *(insight_page(i, items, base, x["latest"]) for i in items)]
    path = "insight/index.html"
    pages.append((path, shell(base, path, "買房真相｜用全台實價登錄破解房價迷思",
                              "四樓真的比較便宜？高樓層貴多少？預售屋漲幅是真的嗎？用全台實價登錄逐題計算。",
                              '<h1>買房真相</h1><p class="lede">大家常說的買房經驗，用全台實價登錄算一次。</p>'
                              f'<div class="ins-grid">{"".join(card(i, "") for i in items)}</div>',
                              [("首頁", ""), ("買房真相", path)], active="insight", page_type="CollectionPage", modified=x["latest"])))
    for d in ("area", "insight"):
        shutil.rmtree(SITE / d, ignore_errors=True)
        (SITE / d).mkdir(parents=True)
    for p, text in pages:
        (SITE / p).write_text(text, encoding="utf-8")
    write_json(SITE / "insight" / "list.json", [{k: i[k] for k in ("slug", "tag", "title", "stat", "stat_label")} for i in items])
    write_json(
        SITE / "insight" / "overview.json",
        overview_data(
            x,
            items,
            read_json(OUT / "thermometer.json"),
            read_json(OUT / "project.json"),
            read_json(OUT / "news.json"),
        ),
    )
    urls = "".join(f"<url><loc>{e(base + p)}</loc><lastmod>{x['latest']}</lastmod></url>" for p in ["", *(p for p, _ in pages)])
    (SITE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                      f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
    print(f"  static pages: {len(pages)}")


if __name__ == "__main__":
    main()
