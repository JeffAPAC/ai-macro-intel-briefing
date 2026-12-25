"""Paths, clock and file formats shared by every step."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TST = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"
DAILY_JS = ROOT / "src" / "data" / "daily.js"
EDITIONS_JS = ROOT / "src" / "data" / "editions.js"
TW_KOLS_JS = ROOT / "src" / "data" / "tw-kols.js"
STOCKS_JSON = ROOT / "src" / "data" / "stocks.json"
SCORECARD_JS = ROOT / "src" / "data" / "tw-scorecard.js"
HISTORY_JSON = ROOT / "src" / "data" / "history.json"
DIGEST_MD = ROOT / "src" / "data" / "ai_digest.md"
ARCHIVE_DIR = ROOT / "archive"
FEED_XML = ROOT / "feed.xml"
README_MD = ROOT / "README.md"

# scripts/build-site.py swaps these addresses for the real one when it publishes.
# Forks publish under their own address without editing code.
DEFAULT_SITE_URL = "https://wakebriefing.com/"  # written in index.html and house/config.json
OWNER, _, REPO = (os.environ.get("GITHUB_REPOSITORY") or "JeffAPAC/ai-macro-intel-briefing").partition("/")
SITE_URL = DEFAULT_SITE_URL if OWNER.lower() == "jeffapac" else f"https://{OWNER.lower()}.github.io/{REPO}/"
REPO_URL = f"https://github.com/{OWNER}/{REPO}"


def now_tst() -> datetime:
    return datetime.now(TST).replace(microsecond=0)


def parse_time(value: Any) -> datetime | None:
    """Parse an ISO timestamp; naive or malformed values are rejected."""
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.astimezone(TST) if moment.tzinfo else None


def load_config(name: str) -> dict[str, Any]:
    return json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))


def save_config(name: str, data: dict[str, Any]) -> None:
    (CONFIG / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_js(path: Path) -> dict[str, Any]:
    """Read a `window.NAME = {...};` data file."""
    match = re.search(r"window\.\w+\s*=\s*(\{.*\})\s*;?\s*$", path.read_text(encoding="utf-8"), re.DOTALL)
    if not match:
        raise ValueError(f"No window.* data object in {path}")
    return json.loads(match.group(1))


def write_js(path: Path, name: str, data: dict[str, Any], compact: bool = False) -> None:
    """Write a `window.NAME = {...};` data file. `compact` drops the indentation, for files every visitor downloads."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")) if compact else json.dumps(data, ensure_ascii=False, indent=1)
    path.write_text(f"window.{name} = {payload};\n", encoding="utf-8")


def load_daily() -> dict[str, Any]:
    return read_js(DAILY_JS) if DAILY_JS.exists() else {}


def load_editions() -> dict[str, Any]:
    return read_js(EDITIONS_JS)


def load_tw_kols() -> dict[str, Any]:
    return read_js(TW_KOLS_JS) if TW_KOLS_JS.exists() else {}


def load_scorecard() -> dict[str, Any]:
    return read_js(SCORECARD_JS) if SCORECARD_JS.exists() else {}


def load_history() -> list[dict[str, Any]]:
    return json.loads(HISTORY_JSON.read_text(encoding="utf-8")) if HISTORY_JSON.exists() else []
