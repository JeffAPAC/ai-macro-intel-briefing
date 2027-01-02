"""Quotes: fetch, compare with the last run, and keep honest about freshness."""

from __future__ import annotations

import json
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .net import http_get
from .store import TST, parse_time

STATUSES = ("fetched", "unchanged", "cached", "unknown", "missing")
# A quote the source confirmed on this run, even if the market has not traded since.
CONFIRMED = ("fetched", "unchanged")


def format_price(value: float, fmt: str) -> str:
    return {
        "twd": f"NT${value:,.0f}", "usd": f"${value:,.2f}", "usd0": f"${value:,.0f}",
        "pct": f"{value:.2f}%", "num3": f"{value:.3f}",
    }.get(fmt, f"{value:,.2f}")


def format_change(value: float | None, fmt: str) -> str:
    if value is None:
        return "—"
    return f"{round(value * 100):+d} bps" if fmt == "pct" else f"{value:+.2f}%"


def change(price: float, reference: float | None, fmt: str) -> float | None:
    """Yields move in points; everything else in percent."""
    if not reference:
        return None
    return round(price - reference, 4) if fmt == "pct" else round((price / reference - 1) * 100, 2)


def source_stamp(value: Any) -> str | None:
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value, TST).isoformat(timespec="seconds")
    return None


def build_quote(spec: dict[str, str], price: float, day: float | None, week: float | None,
                as_of: str | None, closes: list[float]) -> dict[str, Any]:
    fmt = spec["fmt"]
    return {
        "symbol": spec["symbol"], "name": spec["name"], "group": spec["group"],
        "price": round(price, 3), "priceDisplay": format_price(price, fmt),
        "change1d": day, "change1dDisplay": format_change(day, fmt),
        "change5d": week, "change5dDisplay": format_change(week, fmt),
        "closes": [round(c, 3) for c in closes], "quoteAsOf": as_of,
    }


def fetch_yahoo(spec: dict[str, str]) -> dict[str, Any] | None:
    symbol = urllib.parse.quote(spec["symbol"], safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1mo&interval=1d"
    try:
        result = json.loads(http_get(url))["chart"]["result"][0]
        meta = result.get("meta", {})
        values = result["indicators"]["quote"][0].get("close", [])
        stamps = result.get("timestamp") or []
        closes = [c for c in values if c is not None]
        if not closes:
            return None
        tick = meta.get("regularMarketTime")
        price = float(meta.get("regularMarketPrice") or closes[-1])
        session = None
        # A live price can arrive before its daily bar. Align by exchange day, never by price.
        if tick and meta.get("regularMarketPrice") is not None:
            try:
                zone = ZoneInfo(meta["exchangeTimezoneName"])
                session = datetime.fromtimestamp(tick, zone).date()
                bars = {datetime.fromtimestamp(t, zone).date(): c for t, c in zip(stamps, values, strict=True)
                        if t and c is not None}
                if not bars or max(bars) > session:
                    raise ValueError("inconsistent daily bars")
                bars[session] = price
                closes = [bars[d] for d in sorted(bars)]
            except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
                # Keep the quote but do not invent a comparison period.
                closes = [price]
        day = change(price, closes[-2] if len(closes) > 1 else None, spec["fmt"])
        week = change(price, closes[-6] if len(closes) > 5 else None, spec["fmt"])
        quote = build_quote(spec, price, day, week, source_stamp(tick), closes[-20:])
        if session:
            quote["sessionDate"] = session.isoformat()
        return quote
    except Exception as exc:  # one bad symbol must not stop the brief
        print(f"  [warn] Yahoo {spec['symbol']}: {exc}", file=sys.stderr)
        return None


def fetch_coingecko(spec: dict[str, str]) -> dict[str, Any] | None:
    url = ("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd"
           "&include_24hr_change=true&include_last_updated_at=true")
    try:
        btc = json.loads(http_get(url))["bitcoin"]
        day = btc.get("usd_24h_change")
        return build_quote(spec, float(btc["usd"]), None if day is None else round(float(day), 2), None,
                           source_stamp(btc.get("last_updated_at")), [])
    except Exception as exc:
        print(f"  [warn] CoinGecko: {exc}", file=sys.stderr)
        return None


def fetch_quote(spec: dict[str, str]) -> dict[str, Any] | None:
    quote = fetch_yahoo(spec) or fetch_yahoo(spec)  # one retry: single symbols fail now and then
    return fetch_coingecko(spec) if quote is None and spec["symbol"] == "BTC-USD" else quote


def merge_quote(quote: dict[str, Any] | None, previous: dict[str, Any] | None) -> dict[str, Any] | None:
    """Pick the newer of two quotes by the source's own timestamp and label where it came from."""
    new_at = parse_time((quote or {}).get("quoteAsOf"))
    old_at = parse_time((previous or {}).get("quoteAsOf"))
    if quote and new_at and (old_at is None or new_at > old_at):
        return {**quote, "status": "fetched"}
    if (quote and previous and new_at and new_at == old_at and quote.get("price") == previous.get("price")
            and quote.get("sessionDate") and quote.get("change1d") is not None):
        # The same tick can be paired with corrected history on the next fetch.
        return {**previous, **quote, "status": "unchanged"}
    if quote and new_at and old_at:
        # The source answered with nothing newer. Yahoo sometimes moves a closing stamp back (05:43 to 05:00),
        # so an older stamp is not a failed fetch. Keep the saved price, but take the refreshed close history that came with it.
        return {**previous, **{k: quote[k] for k in ("closes", "group", "name") if quote.get(k)}, "status": "unchanged"}
    if previous:
        return {**previous, "status": "cached"}
    return {**quote, "status": "unknown"} if quote else None


def refresh(assets: list[dict[str, str]], previous: list[dict[str, Any]]) -> dict[str, Any]:
    known = {q["symbol"]: q for q in previous}
    with ThreadPoolExecutor(max_workers=4) as pool:
        fetched = list(pool.map(fetch_quote, assets))
    quotes = [q for q in (merge_quote(new, known.get(spec["symbol"])) for spec, new in zip(assets, fetched)) if q]
    coverage = {status: sum(q["status"] == status for q in quotes) for status in STATUSES}
    coverage["missing"] = len(assets) - len(quotes)
    return {"quotes": quotes, "coverage": coverage}


def confirmed(quotes: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Quotes fit to draw conclusions from. A value kept after a failed fetch is shown, never interpreted."""
    return {q["symbol"]: q for q in quotes if q.get("status") in CONFIRMED}
