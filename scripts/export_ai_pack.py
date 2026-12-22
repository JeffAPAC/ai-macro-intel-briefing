"""Generate compact AI digest (site/data/ai_digest.md) and optionally sync Google Drive AI pack in-place.

Zero third-party dependencies (Python stdlib only).

Usage:
    python3 scripts/export_ai_pack.py                # write site/data/ai_digest.md only
    python3 scripts/export_ai_pack.py --sync-drive   # also update existing Google Drive Docs/Sheets in-place
    python3 scripts/export_ai_pack.py --backup-drive # also upload a dated tar.gz cold backup to 5TB Drive
"""
from __future__ import annotations

import csv
import html
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from common import DATA, OUT, ROOT, read_json

# Existing Google Drive IDs created for 中研硯_南港預售屋_GoogleAI實戰包
DRIVE_IDS = {
    "root_folder": "14CkevzdA07cjOnt6x8-V0z_UdwnyGRox",
    "backup_folder": "184-0P3P2Nd53N9a4BK4ctEgKzdhVMmnr",
    "doc_01_project": "1kfC-nGiC7-JOxEIwkBuaNNNq4RrqMYB0tQFr1h9HQNE",
    "doc_02_nangang": "1Xf2w1DTvLLoWglGkHmr8ELdBVcGoH4IY8pC70G3wpus",
    "doc_03_macro": "1279bi-S7r28mSb4cH4kyeWka5V_RVMjpwTUBVmHkh5E",
    "doc_04_news_prompts": "1woG5enrPX_bcQytYZ2isrJjtBzqMT-91ekAI7BlfoaM",
    "sheet_01_project": "1_YL-Te4ZzHeh4ge8o3LmwrRUHJSTwfXDen8dbz6DKtY",
    "sheet_02_nangang": "1TmHFGFDenzxXkxWoy2Kn91W_r84PrTdm7vFjjJ7zrz8",
    "sheet_03_news": "1S5uIjc7t7tCkJMsGef6vZMoxrsS_r1W9JLpsOjoo6Fc",
    "doc_05_workspace_memo": "1uG_Ht4kfymsLL_Xgs9ZV8yOUtlz78ueAVVN-vSWrxGo",
}

DIGEST_PATH = OUT / "ai_digest.md"


def _load_bundle() -> dict:
    return {
        "meta": read_json(OUT / "meta.json", {}),
        "project": read_json(OUT / "project.json", {}),
        "nangang": read_json(OUT / "nangang.json", {}),
        "districts": read_json(OUT / "districts.json", {}),
        "rates": read_json(OUT / "rates.json", {}),
        "loans": read_json(OUT / "loans.json", {}),
        "permits": read_json(OUT / "permits.json", {}),
        "policies": read_json(OUT / "policies.json", []),
        "news": read_json(OUT / "news.json", {}),
        "thermo": read_json(OUT / "thermometer.json", {}),
        "alerts": read_json(OUT / "alerts.json", []),
    }


def write_digest(bundle: dict | None = None) -> Path:
    """Write a ~4 KB Markdown digest so AI agents can answer most questions in 1 file read."""
    b = bundle or _load_bundle()
    meta = b["meta"]
    proj = b["project"]
    info = proj.get("info", {})
    stats = proj.get("stats", {})
    cmp = proj.get("compare", {})
    rental = proj.get("rental", {})
    ng = b["nangang"]
    ng_kpi = ng.get("kpi", {})
    near_kpi = ng.get("near_kpi", {})
    thermo = b["thermo"]
    rates = b["rates"]
    loans = b["loans"]
    policies = b["policies"]
    alerts = b["alerts"]
    news = b["news"]

    latest_rate = f"{rates['rate'][-1]}%（{rates['months'][-1]}）" if rates.get("rate") else "-"
    latest_loan = (
        f"購屋 {loans['housing_yoy'][-1]:+.2f}% / 土建融 {loans['construction_yoy'][-1]:+.2f}%（{loans['months'][-1]}）"
        if loans.get("construction_yoy")
        else "-"
    )

    lines = [
        f"# AI 精簡數據摘要（{info.get('name', '中研硯')} & {meta.get('district', '南港區')}）",
        "",
        f"> **更新時間**：{meta.get('updated', '-')}｜**最新預售實登**：{meta.get('coverage', {}).get('latest_presale_trade', '-')}｜**資料來源**：本地快取（免重抓）",
        "> **Token 節流提示**：本檔已彙整全站核心指標；除非需查逐筆原始明細，否則勿全掃 `site/data/*.json`。",
        "",
        "## 1. 最新警示（Alerts）",
    ]
    if alerts:
        for a in alerts:
            lines.append(f"- **[{a.get('tag')}]** {a.get('text')}")
    else:
        lines.append("- 目前無異常警示。")

    lines += [
        "",
        "## 2. 追蹤建案核心指標（中研硯）",
        f"- **基本規格**：{info.get('district')} {info.get('address_hint')}｜{info.get('total_units')} 戶（住 {info.get('residential_units')}）／車位 {info.get('parking')}｜{info.get('floors')}｜{info.get('unit_sizes')}｜公設 {info.get('public_ratio')}｜預計完工 {info.get('expected_completion')}",
        f"- **價格水位**：開價 {info.get('list_price_low')}–{info.get('list_price_high')} 萬/坪｜全案實登中位 **{stats.get('median')} 萬/坪**（區間 {stats.get('min')}–{stats.get('max')}）｜近 5 筆參考價 **{proj.get('ref_price')} 萬/坪**｜扣公設實坪約 **{proj.get('real_ping_unit')} 萬/實坪**",
        f"- **去化與解約**：實登 **{proj.get('sold')} 戶**（{proj.get('sold_ratio')}%）｜解約 **{proj.get('cancel')} 筆**（開放資料快照，可能低估）｜最近成交日 {proj.get('last_date')}",
        f"- **租金投報**：周邊大樓約 {rental.get('near_ping')} 元/坪/月｜推估毛投報 **{rental.get('yield_project')}%**（房價租金比 {rental.get('price_to_rent_project')} 年）",
        "- **房型均價**：" + "；".join(
            f"{r['rooms']}房 {r['n']}戶 均 {r['unit']}萬/坪（均總價 {r['price']}萬）" for r in proj.get("by_rooms", [])
        ),
        "",
        "### 健康檢查訊號",
    ]
    for s in proj.get("signals", []):
        lines.append(f"- `[{s.get('level')}]` **{s.get('title')}**：{s.get('detail')}")

    ng_th = thermo.get("nangang", {})
    nat_th = thermo.get("national", {})
    lines += [
        "",
        "## 3. 南港區與全台房市溫度計",
        f"- **南港溫度計**：**{ng_th.get('score')} 分（{ng_th.get('label')}）** — {ng_th.get('desc')}",
        f"- **全台溫度計**：**{nat_th.get('score')} 分（{nat_th.get('label')}）** — {nat_th.get('desc')}",
        f"- **南港近 12 月行情**：預售 **{ng_kpi.get('presale', {}).get('m12')} 萬/坪**（年增 {ng_kpi.get('presale', {}).get('yoy')}% / 量 {ng_kpi.get('presale', {}).get('n_yoy')}%）｜新成屋 {ng_kpi.get('new', {}).get('m12')} 萬｜中古淨化 {ng_kpi.get('used', {}).get('clean_m12')} 萬｜近 12 月解約 {ng.get('cancel_12m')} 筆（開放資料快照，可能低估）",
        f"- **中研院生活圈近 12 月**：預售 {near_kpi.get('presale', {}).get('m12')} 萬｜新成屋 {near_kpi.get('new', {}).get('m12')} 萬｜中古淨化 {near_kpi.get('used', {}).get('clean_m12')} 萬",
        "",
        "### 南港近 3 年主要預售競品（前 8 案）",
        "| 建案 | 筆數(近90d) | 中位單價 | 均坪 | 均總價(萬) | 最新成交 | 價勢 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for p in ng.get("projects", [])[:8]:
        trend_s = f"{p['trend']}%" if p.get("trend") is not None else "-"
        lines.append(
            f"| {p['name']} | {p['n']} ({p['n90']}) | {p['median']} | {p['area']} | {p['price']} | {p['last']} | {trend_s} |"
        )

    lines += [
        "",
        "## 4. 總經、利率與最新政策",
        f"- **五大銀行新承做房貸利率**：{latest_rate}",
        f"- **央行貸款餘額年增率**：{latest_loan}",
        "- **最新 3 項政策**：",
    ]
    for pol in policies[:3]:
        lines.append(f"  - `{pol.get('date')}` **{pol.get('title')}**：{pol.get('detail')}")

    lines += ["", "## 5. 最新焦點新聞（各類前 3 則）"]
    for cat in ("中研硯", "南港房市", "政策利率"):
        items = news.get(cat, [])[:3]
        if items:
            lines.append(f"- **{cat}**：" + " ｜ ".join(i.get("title", "") for i in items))

    lines += [
        "",
        "## 6. 深入查詢對照（按需開啟，勿一次全讀）",
        "- 逐戶實價與樓層表：`site/data/project.json`",
        "- 南港 22 建案與 250 筆近期成交：`site/data/nangang.json`",
        "- 北市 12 區 / 全台 22 縣市：`site/data/districts.json` / `site/data/national.json`",
        "- 日/週/月報：`site/data/reports/index.json`",
        f"- Google Drive 實戰包資料夾：`https://drive.google.com/drive/folders/{DRIVE_IDS['root_folder']}`",
        "",
    ]

    DIGEST_PATH.write_text("\n".join(lines), encoding="utf-8")
    return DIGEST_PATH


def _esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def _wrap_html(title: str, updated: str, latest_trade: str, body: str) -> str:
    return (
        f'<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="UTF-8"><title>{_esc(title)}</title>'
        "<style>body{font-family:'Noto Sans TC',Arial,sans-serif;line-height:1.65;color:#202124;}"
        "h1{color:#1a73e8;border-bottom:2px solid #1a73e8;padding-bottom:6px;}h2{color:#174ea6;margin-top:22px;}"
        "table{border-collapse:collapse;width:100%;margin:10px 0;font-size:13px;}"
        "th,td{border:1px solid #dadce0;padding:6px 8px;text-align:left;}th{background:#f1f3f4;}"
        "blockquote{border-left:4px solid #1a73e8;margin:10px 0;padding:8px 14px;background:#f8f9fa;}</style></head>"
        f"<body><h1>{_esc(title)}</h1>"
        f"<p><em>資料更新時間：{_esc(updated)}｜最新預售實登：{_esc(latest_trade)}</em></p>{body}</body></html>"
    )


def _html_table(headers: list[str], rows: list[list]) -> str:
    ths = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    trs = "".join("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>"


def _write_csv(path: Path, headers: list[str], rows: list[list]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def _run_gdrive(*args: str) -> None:
    cmd = ["gdrive", *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"gdrive failed ({' '.join(cmd)}): {res.stderr.strip()}")
    if res.stdout.strip():
        print(" ", res.stdout.strip())


def sync_drive(bundle: dict | None = None) -> None:
    """Regenerate Drive Docs/Sheets and update existing Google Drive file IDs in-place."""
    b = bundle or _load_bundle()
    meta = b["meta"]
    updated = meta.get("updated", "-")
    latest_trade = meta.get("coverage", {}).get("latest_presale_trade", "-")
    proj = b["project"]
    info = proj["info"]
    stats = proj["stats"]
    cmp = proj["compare"]
    rental = proj["rental"]
    ng = b["nangang"]
    thermo = b["thermo"]

    with tempfile.TemporaryDirectory(prefix="presale_sync_") as tmp:
        td = Path(tmp)

        # 1. Doc 01: Project overview
        d1 = (
            "<h2>一、建案基本檔案與最新價量</h2><ul>"
            f"<li>建案：{_esc(info['name'])}（{_esc(info['district'])} {_esc(info['address_hint'])}）｜總戶數 {info['total_units']}（住 {info['residential_units']}）｜公設 {info['public_ratio']}｜完工 {info['expected_completion']}</li>"
            f"<li>開價：{info['list_price_low']}–{info['list_price_high']} 萬/坪｜實登中位 {stats['median']} 萬/坪｜近 5 筆參考價 {proj['ref_price']} 萬/坪｜實坪 {proj['real_ping_unit']} 萬/實坪</li>"
            f"<li>實登去化：{proj['sold']} 戶（{proj['sold_ratio']}%）｜解約 {proj['cancel']} 筆｜最近成交 {proj['last_date']}｜毛投報 {rental.get('yield_project')}%</li></ul>"
            "<h2>二、健康檢查訊號</h2>"
            + _html_table(["等級", "項目", "說明"], [[s["level"], s["title"], s["detail"]] for s in proj["signals"]])
            + f"<h2>三、逐戶實價登錄明細（共 {len(proj['records'])} 筆）</h2>"
            + _html_table(
                ["交易日", "戶別", "樓層", "房型", "坪數", "總價(萬)", "車位(萬)", "單價(萬/坪)", "備註"],
                [[r.get("date"), r.get("unitno"), f"{r.get('floor')}/{r.get('tfloor')}F", r.get("rooms"), r.get("area"), r.get("price"), r.get("park"), r.get("unit"), "、".join(r.get("tags", [])) or r.get("note", "")] for r in proj["records"]],
            )
        )
        p_d1 = td / "d1.html"
        p_d1.write_text(_wrap_html("01_中研硯建案全貌與逐戶實價總覽", updated, latest_trade, d1), encoding="utf-8")

        # 2. Doc 02: Nangang competitors
        d2 = (
            f"<h2>一、房市溫度計</h2><p>南港：{thermo['nangang']['score']} 分（{thermo['nangang']['label']}）；全台：{thermo['national']['score']} 分（{thermo['national']['label']}）。</p>"
            f"<h2>二、南港近 3 年預售建案對照表（{len(ng['projects'])} 案）</h2>"
            + _html_table(
                ["建案", "路段", "總筆數", "近90d", "解約", "中位單價", "區間", "均坪", "均總價(萬)", "最新成交", "價勢(%)"],
                [[p["name"], p["addr"], p["n"], p["n90"], p["cancel"], p["median"], f"{p['min']}–{p['max']}", p["area"], p["price"], p["last"], p.get("trend")] for p in ng["projects"]],
            )
            + "<h2>三、台北市 12 行政區</h2>"
            + _html_table(
                ["行政區", "預售中位", "預售筆數", "預售年增", "中古中位", "中古筆數"],
                [[r["dist"], r["presale"].get("median"), r["presale"].get("n"), f"{r['presale'].get('yoy')}%", r["used"].get("median"), r["used"].get("n")] for r in b["districts"].get("rows", [])],
            )
        )
        p_d2 = td / "d2.html"
        p_d2.write_text(_wrap_html("02_南港預售屋競品比較與區域走勢", updated, latest_trade, d2), encoding="utf-8")

        # 3. Doc 03: Macro rates, loans, policies
        rates, loans = b["rates"], b["loans"]
        r_rows = [[m, r, a] for m, r, a in reversed(list(zip(rates["months"][-24:], rates["rate"][-24:], rates["amount"][-24:])))]
        l_rows = [[m, h, hy, c, cy] for m, h, hy, c, cy in reversed(list(zip(loans["months"][-24:], loans["housing_tril"][-24:], loans["housing_yoy"][-24:], loans["construction_tril"][-24:], loans["construction_yoy"][-24:])))]
        d3 = (
            "<h2>一、政策時間軸</h2>"
            + _html_table(["日期", "標籤", "政策", "說明"], [[p["date"], p["tag"], p["title"], p["detail"]] for p in b["policies"]])
            + "<h2>二、五大銀行房貸利率（近 24 月）</h2>"
            + _html_table(["月份", "利率(%)", "金額(億)"], r_rows)
            + "<h2>三、購屋貸款與土建融年增（近 24 月）</h2>"
            + _html_table(["月份", "購屋(兆)", "購屋年增(%)", "土建融(兆)", "土建融年增(%)"], l_rows)
        )
        p_d3 = td / "d3.html"
        p_d3.write_text(_wrap_html("03_央行利率_土建融_政策與供給趨勢", updated, latest_trade, d3), encoding="utf-8")

        # 4. Doc 04: News + Prompts
        news_html = ""
        for cat, items in b["news"].items():
            news_html += f"<h3>{_esc(cat)}</h3>" + _html_table(
                ["日期", "來源", "標題", "連結"],
                [[(i.get("published") or i.get("first_seen") or "")[:10], i.get("source", ""), i.get("title", ""), i.get("link", "")] for i in items[:15]],
            )
        d4 = (
            "<h2>一、NotebookLM 專用提示詞模板</h2><blockquote>"
            "<p><strong>Audio Overview：</strong>請用繁體中文對談分析中研硯最新實登與早期價格差、公設比實坪、以及最新央行利率與土建融對 2027 Q4 交屋的貸款影響，最後給 3 個具體議價建議。</p>"
            "<p><strong>合約比對：</strong>比對我上傳的買賣契約 PDF 與知識庫實價，列出履約擔保、公設找補與貸款不足解約保護條款，並附引用出處。</p></blockquote>"
            "<h2>二、最新房市新聞彙整</h2>" + news_html
        )
        p_d4 = td / "d4.html"
        p_d4.write_text(_wrap_html("04_2026年12月房市新聞與NotebookLM提問模板", updated, latest_trade, d4), encoding="utf-8")

        # 5. Sheets CSVs
        p_s1 = td / "s1.csv"
        _write_csv(
            p_s1,
            ["交易日期", "戶別", "棟別", "樓層", "總樓層", "房數", "建坪", "總價(萬)", "車位(萬)", "單價(萬/坪)", "推估實坪單價", "標籤", "備註", "Gemini_AI分析欄"],
            [
                [
                    r.get("date"), r.get("unitno"), r.get("wing"), r.get("floor"), r.get("tfloor"), r.get("rooms"),
                    r.get("area"), r.get("price"), r.get("park"), r.get("unit"),
                    round(r.get("unit", 0) / (1 - info["public_ratio_num"]), 1) if r.get("unit") else "",
                    "、".join(r.get("tags", [])), r.get("note", ""),
                    '=AI("比較此戶單價與中研硯近5筆均價，給10字內評語", A2:J2)' if idx == 2 else "",
                ]
                for idx, r in enumerate(proj["records"], start=2)
            ],
        )

        p_s2 = td / "s2.csv"
        _write_csv(
            p_s2,
            ["建案名稱", "路段", "中研院生活圈", "實登總筆數", "近90天筆數", "解約", "中位單價", "最低", "最高", "中位坪數", "中位總價(萬)", "首筆", "最新", "價勢(%)", "Gemini_AI定位欄"],
            [
                [
                    p["name"], p["addr"], "是" if p.get("near") else "否", p["n"], p["n90"], p["cancel"],
                    p["median"], p["min"], p["max"], p["area"], p["price"], p["first"], p["last"], p.get("trend", ""),
                    '=AI("用12字評價此建案與中研硯的定位差異", A2:K2)' if idx == 2 else "",
                ]
                for idx, p in enumerate(ng["projects"], start=2)
            ],
        )

        p_s3 = td / "s3.csv"
        s3_rows = []
        rnum = 2
        for cat, items in b["news"].items():
            for i in items[:15]:
                s3_rows.append([
                    cat, (i.get("published") or i.get("first_seen") or "")[:10], i.get("title", ""), i.get("source", ""), i.get("link", ""),
                    '=AI("判斷對南港預售屋是利多、利空或中性，12字說明原因", A2:C2)' if rnum == 2 else "",
                ])
                rnum += 1
        _write_csv(p_s3, ["分類", "日期", "新聞標題", "媒體來源", "連結", "Gemini_AI情緒判讀欄"], s3_rows)

        updates = [
            ("doc_01_project", p_d1, "application/vnd.google-apps.document"),
            ("doc_02_nangang", p_d2, "application/vnd.google-apps.document"),
            ("doc_03_macro", p_d3, "application/vnd.google-apps.document"),
            ("doc_04_news_prompts", p_d4, "application/vnd.google-apps.document"),
            ("sheet_01_project", p_s1, "application/vnd.google-apps.spreadsheet"),
            ("sheet_02_nangang", p_s2, "application/vnd.google-apps.spreadsheet"),
            ("sheet_03_news", p_s3, "application/vnd.google-apps.spreadsheet"),
        ]
        for key, path, mime in updates:
            print(f"Updating Drive [{key}] ({DRIVE_IDS[key]})...")
            _run_gdrive("mutate", "update", DRIVE_IDS[key], str(path), "--mime-type", mime)


def backup_drive() -> None:
    """Upload a dated tar.gz archive of raw LVR data and site JSONs to 5TB Drive."""
    meta = read_json(OUT / "meta.json", {})
    date_tag = (meta.get("updated") or "snapshot")[:10]
    with tempfile.TemporaryDirectory(prefix="presale_bak_") as tmp:
        archive = Path(tmp) / f"tw-presale-tracker_資料與實價原始檔備份_{date_tag}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(ROOT / "config.json", arcname="tw-presale-tracker/config.json")
            tar.add(DATA, arcname="tw-presale-tracker/data")
            tar.add(OUT, arcname="tw-presale-tracker/site/data")
        print(f"Uploading cold backup ({archive.stat().st_size:,} bytes)...")
        _run_gdrive("mutate", "upload", str(archive), "--parent", DRIVE_IDS["backup_folder"])


def main() -> None:
    bundle = _load_bundle()
    digest = write_digest(bundle)
    print(f"Wrote compact AI digest: {digest} ({digest.stat().st_size:,} bytes)")
    if "--sync-drive" in sys.argv:
        sync_drive(bundle)
    if "--backup-drive" in sys.argv:
        backup_drive()


if __name__ == "__main__":
    main()
