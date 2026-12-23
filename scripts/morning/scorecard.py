"""How often each YouTuber's bullish or bearish view turned out right.

Every weekend review that found a view in a video adds one entry, dated by that video. Four weeks later the entry is
settled against the market's closing price. Entries are only ever added: a settled result is never worked out again.
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from typing import Any

from . import store
from .net import http_get

# Views without a direction (cautious, neutral, hold) are recorded but cannot be right or wrong.
DIRECTION = {"bullish": 1, "bearish": -1}
DAYS = 28
# Below this many settled entries the page shows the count but no hit rate.
MINIMUM = 5
TAIWAN, NASDAQ = "^TWII", "^IXIC"
MARKETS = {TAIWAN: "台股加權指數", NASDAQ: "那斯達克指數"}
# The closing value is final about 75 minutes after the US close.
SETTLING = 90 * 60
# Yahoo leaves the newest days empty for a while. Wait for them; an older gap is there to stay.
GAP_DAYS = 7

Close = tuple[str, float | None]


def market_for(profile: dict[str, Any]) -> str:
    return NASDAQ if profile["category"] == "usTech" else TAIWAN


def record(calls: list[dict[str, Any]], config: dict[str, Any]) -> None:
    """Add the view each channel's latest review found. One review adds at most one entry per channel."""
    known = {(c["id"], c["review"]) for c in calls}
    for profile in config["profiles"]:
        check, evidence = profile.get("stanceCheck", {}), profile.get("stanceEvidence")
        if check.get("status") != "updated" or not evidence or (profile["id"], check["on"]) in known:
            continue
        newest = max(evidence, key=lambda e: e["date"])
        calls.append({"id": profile["id"], "review": check["on"], "date": newest["date"], "group": profile["stanceMap"]["group"],
                      "said": newest["said"], "url": newest["url"], "market": market_for(profile)})


def closes(result: dict[str, Any], now: datetime) -> list[Close]:
    """Final daily closes from a Yahoo chart answer, dated where the exchange is. A session under way is left out.

    A recent day whose close is not in yet is kept as None, so nothing is scored with a neighbouring day by mistake.
    """
    meta = result["meta"]
    zone = timezone(timedelta(seconds=meta["gmtoffset"]))
    session = meta["currentTradingPeriod"]["regular"]
    running = now.timestamp() < session["end"] + SETTLING
    recent = now.timestamp() - GAP_DAYS * 86400
    return [(datetime.fromtimestamp(at, zone).date().isoformat(), None if close is None else round(close, 2))
            for at, close in zip(result["timestamp"], result["indicators"]["quote"][0]["close"])
            if (close is not None or at > recent) and not (running and at >= session["start"])]


def fetch(symbol: str, now: datetime) -> list[Close]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol, safe='')}?range=6mo&interval=1d"
    for _ in range(2):  # single requests fail now and then
        try:
            return closes(json.loads(http_get(url))["chart"]["result"][0], now)
        except Exception as exc:
            print(f"  [warn] scorecard {symbol}: {exc}", file=sys.stderr)
    return []


def percent(start: float, end: float) -> float:
    return round((end / start - 1) * 100, 2)


def settle(call: dict[str, Any], prices: list[Close]) -> None:
    """Fill in the starting close, then the result once four weeks have passed. Whatever is already there stays."""
    direction = DIRECTION.get(call["group"])
    if not direction or "hit" in call or not prices:
        return
    if "start" not in call:
        before = [p for p in prices if p[0] <= call["date"]]
        # A later close proves that the day itself is complete, or that the market was shut.
        if not before or before[-1][1] is None or prices[-1][0] <= call["date"]:
            return
        call["start"] = list(before[-1])
    due = (date.fromisoformat(call["date"]) + timedelta(days=DAYS)).isoformat()
    end = next((p for p in prices if p[0] >= due), None)
    if end and end[1] is None:
        return
    latest = end or next(p for p in reversed(prices) if p[1] is not None)
    call["latest"], call["change"] = list(latest), percent(call["start"][1], latest[1])
    if end:
        call["hit"] = (latest[1] - call["start"][1]) * direction > 0


def update(config: dict[str, Any], now: datetime) -> dict[str, Any]:
    """The saved scorecard with new views added and due ones settled."""
    calls = store.load_scorecard().get("calls", [])
    record(calls, config)
    waiting = {c["market"] for c in calls if c["group"] in DIRECTION and "hit" not in c}
    prices = {symbol: fetch(symbol, now) for symbol in sorted(waiting)}
    for call in calls:
        settle(call, prices.get(call["market"], []))
    return {"days": DAYS, "minimum": MINIMUM, "markets": MARKETS,
            "channels": {p["id"]: market_for(p) for p in config["profiles"]}, "calls": calls}


def write(card: dict[str, Any]) -> None:
    store.write_js(store.SCORECARD_JS, "TW_SCORECARD", card)
