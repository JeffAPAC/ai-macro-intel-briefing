"""The picture next to each 國外 AI 新技術 item: a small architecture or flow diagram, drawn here as inline SVG.

Gemini only describes the diagram (a few short labels in a fixed shape); this module checks the description and
draws it, so no outside image, licence or tracking comes with it, and it follows the page's light and dark colours.
Three shapes cover what the items need:

    flow     steps from input to result, top to bottom, with arrows
    layers   the parts of a system stacked from the user down to the model
    compare  the old way and the new way side by side
"""

from __future__ import annotations

import html
import re
from typing import Any

TYPES = ("flow", "layers", "compare")
LABEL, NOTE, TITLE = 24, 32, 30  # longest kept text, in characters; the prompt asks for less, wrap() breaks lines
WIDTH = 480
SHAPE = (
    '{"type": "flow、layers、compare 三選一", "title": "圖說，24 字內", '
    '"nodes": [{"label": "方塊名稱，14 字內", "note": "補充一句，20 字內，可省略"}], '
    '"left": {"label": "以前的做法", "items": ["14 字內"]}, "right": {"label": "新的做法", "items": ["14 字內"]}}'
)
SCHEMA = f'"diagram": {SHAPE}'
GUIDE = (
    "每則都要附一張 diagram，讓讀者一眼看懂架構或流程：flow 是由上往下的步驟（3 到 6 個節點，例如 使用者需求 → Agent 規劃 → 呼叫工具 → 結果）；"
    "layers 是系統的層次（3 到 5 層，最上面是使用者看到的，最下面是模型或資料）；compare 是以前與新做法的對照（左右各 2 到 4 點，只填 left、right，不填 nodes）。"
    "flow 和 layers 只填 nodes。方塊文字要短、要具體，只能用候選標題和摘要寫到的東西，沒寫到的元件不要自己加。"
)


def cut(value: Any, limit: int) -> str:
    text = re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def clean(raw: Any) -> dict[str, Any] | None:
    """The diagram as drawn, or None when Gemini's description does not fit one of the shapes."""
    if not isinstance(raw, dict) or raw.get("type") not in TYPES:
        return None
    kind, title = raw["type"], cut(raw.get("title"), TITLE)
    if kind == "compare":
        sides = {}
        for side in ("left", "right"):
            part = raw.get(side) if isinstance(raw.get(side), dict) else {}
            items = [cut(i, LABEL) for i in part.get("items") or [] if cut(i, LABEL)][:4]
            if not cut(part.get("label"), LABEL) or len(items) < 1:
                return None
            sides[side] = {"label": cut(part["label"], LABEL), "items": items}
        return {"type": kind, "title": title, **sides}
    nodes = [{"label": cut(n.get("label"), LABEL), "note": cut(n.get("note"), NOTE)}
             for n in raw.get("nodes") or [] if isinstance(n, dict) and cut(n.get("label"), LABEL)]
    lo, hi = (3, 6) if kind == "flow" else (2, 5)
    if not lo <= len(nodes) <= hi + 2:
        return None
    return {"type": kind, "title": title, "nodes": nodes[:hi]}


# --- Drawing ----------------------------------------------------------------------------------------------------

def width_of(text: str, size: float) -> float:
    """Rough rendered width: Chinese characters are square, Latin letters about half as wide."""
    return sum(size if re.match(r"[\u2e80-\uffff]", ch) else size * 0.56 for ch in text)


def wrap(text: str, size: float, room: float) -> list[str]:
    """Break into lines that fit, keeping Latin words whole."""
    lines, line = [], ""
    for piece in re.findall(r"[A-Za-z0-9][\w.+#/-]*|\s+|.", text):
        if line and width_of(line + piece, size) > room:
            lines.append(line.rstrip())
            line = piece.lstrip()
        else:
            line += piece
    return [x for x in [*lines, line.rstrip()] if x][:3]


def text_lines(lines: list[str], x: float, y: float, size: int, cls: str) -> str:
    return "".join(f'<text x="{x:.0f}" y="{y + i * size * 1.35:.0f}" class="{cls}" text-anchor="middle">{html.escape(t)}</text>'
                   for i, t in enumerate(lines))


def box(x: float, y: float, w: float, label: str, note: str = "", accent: bool = False) -> tuple[str, float]:
    """One rounded box with a bold label and an optional note; returns the markup and its height."""
    room = w - 24
    top, bottom = wrap(label, 15, room), wrap(note, 12, room) if note else []
    h = 18 + len(top) * 20 + (len(bottom) * 16 + 4 if bottom else 0) + 8
    markup = (f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="9" class="{"dg-box dg-key" if accent else "dg-box"}"/>'
              + text_lines(top, x + w / 2, y + 30, 15, "dg-label")
              + text_lines(bottom, x + w / 2, y + 30 + len(top) * 20 + 2, 12, "dg-note"))
    return markup, h


def arrow(x: float, y1: float, y2: float) -> str:
    return (f'<line x1="{x:.0f}" y1="{y1:.0f}" x2="{x:.0f}" y2="{y2 - 6:.0f}" class="dg-line"/>'
            f'<path d="M{x - 6:.0f} {y2 - 8:.0f} L{x:.0f} {y2:.0f} L{x + 6:.0f} {y2 - 8:.0f}" class="dg-head"/>')


def draw(diagram: dict[str, Any], label: str) -> str:
    """Inline SVG for a cleaned diagram. Colours come from the page's CSS, so it works in light and dark."""
    parts, y = [], 8.0
    if diagram["type"] == "compare":
        col, gap = (WIDTH - 52) / 2, 36
        bottoms = []
        for n, side in enumerate(("left", "right")):
            x, sy = 8 + n * (col + gap), y
            head, h = box(x, sy, col, diagram[side]["label"], accent=n == 1)
            parts.append(head)
            sy += h + 8
            for item in diagram[side]["items"]:
                piece, h = box(x, sy, col, item)
                parts.append(piece)
                sy += h + 6
            bottoms.append(sy)
        mid = 8 + col + gap / 2
        parts.append(f'<path d="M{mid - 9:.0f} 24 L{mid + 7:.0f} 32 L{mid - 9:.0f} 40" class="dg-head"/>')
        y = max(bottoms)
    else:
        gap = 30 if diagram["type"] == "flow" else 6
        for n, node in enumerate(diagram["nodes"]):
            if n and gap > 6:
                parts.append(arrow(WIDTH / 2, y - gap + 2, y - 2))
            piece, h = box(48, y, WIDTH - 96, node["label"], node["note"], accent=n == 0 if diagram["type"] == "flow" else n == len(diagram["nodes"]) - 1)
            parts.append(piece)
            y += h + gap
        y -= gap
    height = y + 8
    words = [*(n["label"] for n in diagram.get("nodes", [])), *(i for s in ("left", "right") if s in diagram for i in [diagram[s]["label"], *diagram[s]["items"]])]
    described = html.escape(f"{label}：{'、'.join(words)}")
    return (f'<svg class="dg" viewBox="0 0 {WIDTH} {height:.0f}" width="{WIDTH}" height="{height:.0f}" role="img" aria-label="{described}" '
            f'xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>')


def figure(diagram: dict[str, Any] | None) -> str:
    """The figure for an item, or nothing when it has no usable diagram."""
    cleaned = clean(diagram) if diagram else None
    if not cleaned:
        return ""
    caption = cleaned["title"] or "架構示意"
    return (f'<figure class="ai-figure">{draw(cleaned, caption)}'
            f'<figcaption>{html.escape(caption)}<span>醒來就知道依原文內容繪製的示意圖，不是原作者的圖。</span></figcaption></figure>')
