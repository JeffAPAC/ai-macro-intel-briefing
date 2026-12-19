"""Shared helpers: paths, HTTP, JSON IO, date utils."""
from __future__ import annotations

import datetime as dt
import json
import os
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"            # persistent working data (committed)
RAW = DATA / "raw"              # compact 實價登錄 extracts per source
SITE = ROOT / "site"
OUT = SITE / "data"             # JSON consumed by the web page
REPORTS = OUT / "reports"

for p in (DATA, RAW, OUT, REPORTS):
    p.mkdir(parents=True, exist_ok=True)

TZ = dt.timezone(dt.timedelta(hours=8))  # Asia/Taipei
UA = "Mozilla/5.0 (tw-presale-tracker; +https://github.com/)"
PING = 3.30579  # 1 坪 = 3.30579 m²


def now_tw() -> dt.datetime:
    return dt.datetime.now(TZ)


def today_tw() -> dt.date:
    override = os.environ.get("TRACKER_TODAY")  # for testing, YYYY-MM-DD
    if override:
        return dt.date.fromisoformat(override)
    return now_tw().date()


def load_config() -> dict:
    with open(ROOT / "config.json", encoding="utf-8") as f:
        return json.load(f)


def http_get(url: str, timeout: int = 120, retries: int = 3) -> bytes:
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(path)


def read_json(path: Path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def roc_to_date(s: str) -> dt.date | None:
    """'1151021' -> 2026-10-21 ; returns None if invalid."""
    s = (s or "").strip()
    if not s.isdigit() or len(s) < 6:
        return None
    try:
        y = int(s[:-4]) + 1911
        m = int(s[-4:-2])
        d = int(s[-2:]) or 1
        return dt.date(y, m, min(d, 28) if m == 2 and d > 28 else d)
    except ValueError:
        try:
            return dt.date(int(s[:-4]) + 1911, int(s[-4:-2]), 1)
        except ValueError:
            return None


def ym(d: dt.date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def month_range(start: str, end: str) -> list[str]:
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def add_months(ymstr: str, n: int) -> str:
    y, m = map(int, ymstr.split("-"))
    t = y * 12 + (m - 1) + n
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def median(vals):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    n = len(v)
    mid = n // 2
    return v[mid] if n % 2 else (v[mid - 1] + v[mid]) / 2


def quantile(vals, q):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    k = (len(v) - 1) * q
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def r1(x):
    return None if x is None else round(x, 1)


def pct(a, b):
    """percentage change a vs b"""
    if a is None or b in (None, 0):
        return None
    return round((a / b - 1) * 100, 1)
