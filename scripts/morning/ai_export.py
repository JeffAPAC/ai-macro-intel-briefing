"""國外 AI 新技術 for other AIs to read: Markdown, JSON and standalone diagram files next to the pages.

Written into the built site on every publish, from archive/ai/, so Orca or any assistant can read one stable address:

    ai/latest.md            the newest edition as Markdown, each diagram also written out as Mermaid
    ai/latest.json          the newest edition as stored in archive/ai/
    ai/<date>.md            every edition
    ai/diagrams/<date>-<n>.svg  each item's diagram as a file that opens on its own (fixed light colours)

Titles and sources are feed text: the Markdown only quotes them, it never turns them into instructions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .ai_diagram import clean, draw
from .store import SITE_URL

NAME = "國外 AI 新技術"
STYLE = ("<style>.dg-box{fill:#fff;stroke:#d5dbe6;stroke-width:1.5}.dg-key{stroke:#b94a14;stroke-width:2.5}"
         '.dg-label{fill:#131b2e;font:700 15px "Noto Sans TC",sans-serif}.dg-note{fill:#465069;font:400 12px "Noto Sans TC",sans-serif}'
         ".dg-line{stroke:#667089;stroke-width:2}.dg-head{fill:none;stroke:#667089;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}</style>")


def standalone(diagram: dict[str, Any], label: str) -> str:
    """The page's inline SVG with its own colours and a white background, so it reads the same in Drive or an image viewer."""
    svg = draw(diagram, label)
    start = svg.index(">") + 1
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + svg[:start] + STYLE + '<rect width="100%" height="100%" fill="#f3f5f9"/>' + svg[start:] + "\n"


def quoted(text: str) -> str:
    return text.replace('"', "#quot;").replace("\n", " ")


def mermaid(diagram: dict[str, Any]) -> str:
    """The same diagram as Mermaid text, for assistants that read text rather than pictures."""
    if diagram["type"] == "compare":
        lines = ["flowchart LR"]
        for side in ("left", "right"):
            lines.append(f'  subgraph {side}["{quoted(diagram[side]["label"])}"]')
            lines += [f'    {side}{n}["{quoted(item)}"]' for n, item in enumerate(diagram[side]["items"])]
            lines.append("  end")
        lines.append("  left --> right")
        return "\n".join(lines)
    joint = " --> " if diagram["type"] == "flow" else " --- "
    lines = ["flowchart TD"]
    for n, node in enumerate(diagram["nodes"]):
        text = quoted(node["label"]) + (f"<br/>{quoted(node['note'])}" if node["note"] else "")
        lines.append(f'  n{n}["{text}"]')
    lines.append("  " + joint.join(f"n{n}" for n in range(len(diagram["nodes"]))))
    return "\n".join(lines)


def markdown(edition: dict[str, Any]) -> str:
    date = edition["date"]
    out = [f"# {date} {NAME}", "",
           f"> 醒來就知道 WakeBriefing 每天早上 6 點（台灣時間）自動整理，{edition['generatedAt']} 產生，撰寫：{edition['writtenBy']}。"
           "挑選與中文說明由 AI 根據原文標題和摘要整理，可能有誤，請以原文為準。架構圖是依原文內容繪製的示意圖，不是原作者的圖。", "",
           f"- 網頁版：{SITE_URL}ai/{date}.html",
           f"- 原始資料：{SITE_URL}archive/ai/{date}.json", "",
           "## 英文圈昨天在討論", "", edition["summary"], ""]
    tip = edition.get("tip", -1)
    for n, entry in enumerate(edition["items"], start=1):
        out += [f"## {n}. {entry['title']}", "", f"- 對象：{entry['audience']}　分類：{entry['tag']}" + ("　（今天先試這個）" if n - 1 == tip else "")]
        out += [f"- {label}：{entry[field]}" for label, field in (("這是什麼", "what"), ("為什麼大家在討論", "why"), ("怎麼學、怎麼試", "try")) if entry[field]]
        for source in entry["sources"]:
            heat = f"，{source['heat']}" if source["heat"] else ""
            out.append(f"- 來源：{source['name']}（{source['at']}{heat}）原文標題「{source['title']}」 {source['url']}")
            if source["discuss"]:
                out.append(f"- 網友討論：{source['discuss']}")
        diagram = clean(entry.get("diagram")) if entry.get("diagram") else None
        if diagram:
            out += ["", f"架構圖：{diagram['title'] or '架構示意'}（圖檔 {SITE_URL}ai/diagrams/{date}-{n}.svg）", "", "```mermaid", mermaid(diagram), "```"]
        out.append("")
    return "\n".join(out)


def write(out: Path, editions: list[dict[str, Any]]) -> None:
    """Write every edition's Markdown and diagram files, plus latest.md and latest.json for the newest one."""
    folder = out / "ai"
    (folder / "diagrams").mkdir(parents=True, exist_ok=True)
    for edition in editions:
        (folder / f"{edition['date']}.md").write_text(markdown(edition), encoding="utf-8")
        for n, entry in enumerate(edition["items"], start=1):
            diagram = clean(entry.get("diagram")) if entry.get("diagram") else None
            if diagram:
                (folder / "diagrams" / f"{edition['date']}-{n}.svg").write_text(standalone(diagram, diagram["title"] or "架構示意"), encoding="utf-8")
    if editions:
        (folder / "latest.md").write_text(markdown(editions[-1]), encoding="utf-8")
        (folder / "latest.json").write_text(json.dumps(editions[-1], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
