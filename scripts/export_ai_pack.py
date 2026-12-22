#!/usr/bin/env python3
"""Google AI Pro Optimizer exporter: builds NotebookLM HTML report + Sheets CSV (=AI() ready) + raw JSON backup."""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

from morning import store


def export_local_pack(out_dir: Path) -> None:
    data, day = store.load_editions(), store.load_daily()
    out_dir.mkdir(parents=True, exist_ok=True)
    edition = data["editions"][0]

    # 1. Native Google Docs / NotebookLM structured HTML report
    html_parts = [
        "<!doctype html><html lang='zh-Hant'><head><meta charset='utf-8'>",
        f"<title>{html.escape(edition['title'])}</title></head><body>",
        f"<h1>{html.escape(edition['title'])}</h1>",
        f"<p><strong>情報窗口：</strong>{html.escape(edition['periodLabel'])} ｜ <strong>最後同步：</strong>{html.escape(store.now_tst().strftime("%Y-%m-%d %H:%M"))}</p>",
        "<h2>總覽摘要</h2>",
    ]
    for para in edition.get("executiveSummary", []):
        html_parts.append(f"<p>{html.escape(para)}</p>")

    html_parts.append("<h2>一、權力核心訊號 vs. 雜訊判定表</h2><table border='1' cellpadding='6'><tr><th>發言人</th><th>原意</th><th>判定</th><th>驗證背景</th></tr>")
    for row in edition["powerCore"]["rows"]:
        html_parts.append(
            f"<tr><td>{html.escape(row['speaker'])} ({html.escape(row['dateContext'])})</td>"
            f"<td>{html.escape(row['quote'])}</td>"
            f"<td>{html.escape(row['verdictText'])}</td>"
            f"<td>{html.escape(row['verification'])}</td></tr>"
        )
    html_parts.append("</table>")

    html_parts.append("<h2>二、未來 3–6 個月二階效應勝負矩陣</h2><table border='1' cellpadding='6'><tr><th>結構定位</th><th>核心族群與標的</th><th>傳導機制</th></tr>")
    for row in edition["crossAxis"]["secondOrder"]["rows"]:
        html_parts.append(
            f"<tr><td>{html.escape(row['stance'])}</td><td>{html.escape(row['targets'])}</td><td>{html.escape(row['mechanism'])}</td></tr>"
        )
    html_parts.append("</table></body></html>")
    (out_dir / "01_AI_Macro_Intel_NotebookLM_Report.html").write_text("\n".join(html_parts), encoding="utf-8")

    # 2. UTF-8 BOM CSV for Google Sheets with =AI() helper formula column
    csv_path = out_dir / "02_Live_Market_and_Wire_Tracker.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Topic", "Date", "Source", "Outlets", "Title", "URL", "Gemini_AI_Impact_Formula"])
        labels = {t["id"]: t["label"] for t in day.get("topics", [])}
        for idx, item in enumerate(day.get("stories", []), start=2):
            # Feed text beginning with = + - @ would run as a formula in Sheets.
            title = "'" + item["title"] if item["title"][:1] in "=+-@" else item["title"]
            formula = f'=AI("以25字繁中評估此新聞對台積電、輝達或美債利率的短線影響", E{idx})'
            writer.writerow([labels.get(item["topic"], item["topic"]), item["publishedAt"], item["source"],
                             len(item["outlets"]), title, item["url"], formula])

    # 3. Raw snapshot JSON backup
    (out_dir / "03_briefing_snapshot.json").write_text(
        json.dumps({"daily": day, "weekly": data}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Exported Google AI Pro pack to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Export NotebookLM / Google Sheets / backup pack")
    parser.add_argument("--out-dir", default=str(store.ROOT / "exports"), help="Output directory")
    args = parser.parse_args()
    export_local_pack(Path(args.out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
