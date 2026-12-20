#!/usr/bin/env python3
"""Shared serialization, validation, and AI digest builder for AI Macro Intel Briefing."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

TST = timezone(timedelta(hours=8))

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_JS_PATH = REPO_ROOT / "src" / "data" / "briefing.js"
DIGEST_MD_PATH = REPO_ROOT / "src" / "data" / "ai_digest.md"

JS_PREFIX = "window.INTEL_BRIEFING_DATA = "
JS_SUFFIX = ";\n"


def now_tst_iso() -> str:
    return datetime.now(TST).strftime("%Y-%m-%d %H:%M TST")


def today_tst() -> str:
    return datetime.now(TST).strftime("%Y-%m-%d")


def load_briefing_data(path: Path = DATA_JS_PATH) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8").strip()
    match = re.search(r"window\.INTEL_BRIEFING_DATA\s*=\s*(\{.*\})\s*;?\s*$", raw, re.DOTALL)
    if not match:
        raise ValueError(f"Could not parse window.INTEL_BRIEFING_DATA from {path}")
    return json.loads(match.group(1))


def save_briefing_data(data: dict[str, Any], path: Path = DATA_JS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "// Auto-managed dataset for Global AI & Macro Intelligence Briefing\n"
        f"// Last written: {now_tst_iso()}\n"
    )
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    path.write_text(f"{header}{JS_PREFIX}{payload}{JS_SUFFIX}", encoding="utf-8")


def generate_ai_digest(data: dict[str, Any], path: Path = DIGEST_MD_PATH) -> str:
    """Build a compact ~3-6 KB Markdown digest for low-token AI reading."""
    meta = data.get("meta", {})
    live = data.get("liveMarket", {})
    wire = data.get("dailyWire", {})
    editions = data.get("editions", [])
    latest = editions[0] if editions else {}

    lines: list[str] = [
        f"# AI & Macro Intelligence Digest — {meta.get('lastUpdated', today_tst())}",
        "",
        "> Compact AI-first summary (~4 KB). Read this file BEFORE opening `src/data/briefing.js`.",
        "",
        "## 1. Live Cross-Asset Market Pulse",
        f"- **Updated**: {live.get('updatedAt', 'N/A')} ({live.get('status', 'cached')})",
        f"- **Divergence Signal**: {live.get('divergenceNote', 'N/A')}",
    ]
    coverage = live.get("quoteCoverage")
    if coverage:
        labels = (("fetched", "新報價"), ("unchanged", "時間未變"), ("cached", "沿用"),
                  ("unknown", "時間未確認"), ("missing", "缺項"))
        parts = " · ".join(f"{label} {coverage[key]}" for key, label in labels)
        lines.append(f"- **報價覆蓋**：{parts}。時間未變不等於抓取失敗。")
    lines.extend([
        "",
        "| Asset | Symbol | Price | 1D % | 5D % | Note |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
    ])

    for item in live.get("indices", []):
        age = {"cached": "沿用舊值 · ", "unchanged": "來源時間未變 · ", "unknown": "來源時間未確認 · "}.get(item.get("quoteStatus"), "")
        as_of = item.get("quoteAsOf") or "未知"
        lines.append(
            f"| {item.get('name')} | `{item.get('symbol')}` | {item.get('priceDisplay')} | "
            f"{item.get('change1dDisplay', '—')} | {item.get('change5dDisplay', '—')} | "
            f"{age}報價時間：{as_of} · {item.get('note', '')} |"
        )

    alerts = live.get("alerts", [])
    if alerts:
        lines.extend(["", "### Active Macro & Risk Alerts"])
        for alert in alerts:
            lines.append(f"- **{alert.get('label')}**: `{alert.get('value')}` — {alert.get('detail')}")

    lines.extend([
        "",
        f"## 2. Latest Deep Briefing Edition ({latest.get('id', 'N/A')})",
        f"- **Title**: {latest.get('title', 'N/A')}",
        f"- **Window**: {latest.get('periodLabel', 'N/A')}",
        f"- **Total Archived Editions**: {len(editions)}",
        f"- **Total Verified Sources in Latest Edition**: {len(latest.get('sources', []))}",
        "",
        "### Executive Takeaways",
    ])
    for para in latest.get("executiveSummary", [])[:2]:
        lines.append(f"- {para[:260]}{'...' if len(para) > 260 else ''}")

    watchlist = latest.get("crossAxis", {}).get("watchlist", {}).get("items", [])
    if watchlist:
        lines.extend(["", "### Key Watchlist Catalysts"])
        for w in watchlist:
            lines.append(f"- **{w.get('dateLabel')} — {w.get('title')}**: {w.get('threshold', w.get('summary', '')[:120])}")

    wire_items = wire.get("items", [])
    lines.extend([
        "",
        f"## 3. Daily Auto-Fetched Intelligence Wire ({len(wire_items)} items, updated {wire.get('updatedAt', 'N/A')})",
    ])
    for w in wire_items[:12]:
        lines.append(
            f"- [{w.get('pillarLabel', w.get('pillar'))}] {w.get('signalTag', '')} "
            f"**{w.get('title')}** ({w.get('source')}, {w.get('publishedAt', '')})"
        )

    lines.extend([
        "",
        "## 4. Deep-Dive File Pointers",
        "- Full structured web dataset: `src/data/briefing.js`",
        "- Daily updater script: `scripts/fetch-daily-briefing.py` (`--dry-run`, `--offline`)",
        "- Manual briefing importer: `scripts/import-briefing.py`",
        "- Google AI Pro / Drive exporter: `scripts/export_ai_pack.py`",
        "",
    ])

    content = "\n".join(lines)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return content
