"""Turn quotes, voices and stories into a brief that reads in thirty seconds."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .market import confirmed
from .news import shown, similarity
from .store import TST, parse_time


def moved(quote: dict[str, Any]) -> str:
    value = quote.get("change1d")
    if value is None:
        return f"{quote['name']} {quote['priceDisplay']}"
    if quote["symbol"] == "^TNX":
        return f"{quote['name']} {quote['priceDisplay']}（{quote['change1dDisplay']}）"
    gap = " " if quote["name"][-1].isascii() else ""
    return f"{quote['name']}{gap}" + (f"{'漲' if value > 0 else '跌'} {abs(value):.2f}%" if value else "持平")


US_INDICES = ("^GSPC", "^IXIC", "^DJI", "^SOX")


def night_window(now: datetime) -> tuple[datetime, datetime]:
    """The night this brief covers: 18:00 yesterday to 08:00 today, Taiwan time."""
    morning = now.replace(hour=8, minute=0, second=0)
    return morning - timedelta(hours=14), morning


def us_session(now: datetime, quotes: dict[str, dict[str, Any]]) -> dict[str, str] | None:
    """Open and close of the US session inside last night, in Taiwan time. None on a US holiday.

    Reads every index, because one failed quote must not turn a trading night into a holiday."""
    traded = max((at for i in US_INDICES if (at := parse_time(quotes.get(i, {}).get("quoteAsOf")))), default=None)
    start, end = night_window(now)
    if traded is None or not start <= traded <= end:
        return None
    day = traded.astimezone(ZoneInfo("America/New_York"))
    opened = day.replace(hour=9, minute=30, second=0).astimezone(TST)
    closed = day.replace(hour=16, minute=0, second=0).astimezone(TST)
    session = {"open": opened.isoformat()}
    if closed <= now:
        session["close"] = closed.isoformat()
    return session


def adr_line(quotes: dict[str, dict[str, Any]]) -> str | None:
    """One ADR is five Taipei shares, so the overnight price converts straight into New Taiwan dollars."""
    adr, local, fx = (quotes.get(s) for s in ("TSM", "2330.TW", "TWD=X"))
    if not adr:
        return None
    text = moved(adr)
    if local and fx:
        implied = adr["price"] * fx["price"] / 5
        gap = (implied / local["price"] - 1) * 100
        text += f"，換算台股約 NT${implied:,.0f}，比台北收盤{'高' if gap >= 0 else '低'} {abs(gap):.1f}%"
    return text + "。"


def loudest(voices: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    active = [v for v in voices if v["items"]]
    return sorted(active, key=lambda v: (sum(i["kind"] != "coverage" for i in v["items"]), v["mentions"]), reverse=True)[:limit]


def lead_stories(stories: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    """The biggest stories, each about something else. Chinese coverage first: most readers read Chinese."""
    news = [s for s in stories if s["topic"] != "creators"]
    news = [s for s in news if s["lang"] == "zh"] or news
    chosen: list[dict[str, Any]] = []
    for story in news:
        if len(chosen) < limit and all(similarity(story["title"], c["title"]) < 0.1 for c in chosen):
            chosen.append(story)
    return chosen


def us_tone(now: datetime, quotes: dict[str, dict[str, Any]]) -> str:
    """The US night in one phrase, counted from the four indices."""
    moves = [quotes[s]["change1d"] for s in US_INDICES if quotes.get(s, {}).get("change1d") is not None]
    if not moves:
        return ""
    if not us_session(now, quotes):
        return "美股昨夜休市"
    up, down = sum(m > 0 for m in moves), sum(m < 0 for m in moves)
    if not down and up:
        return "美股昨夜全面上漲"
    if not up and down:
        return "美股昨夜全面下跌"
    return f"美股昨夜{'漲多跌少' if up > down else '跌多漲少' if down > up else '漲跌互見'}"


def summary(market: dict[str, Any], voices: list[dict[str, Any]], stories: list[dict[str, Any]],
            now: datetime, us10y_warning: float) -> str:
    """The night in three short lines, read right after the headline. States only what the data shows; the reasons need a model or a person."""
    quotes = confirmed(market["quotes"])
    sentences = []
    money = [us_tone(now, quotes)]
    if bond := quotes.get("^TNX"):
        verb = {1: "升到", -1: "降到"}.get((bond["change1d"] or 0) and (1 if bond["change1d"] > 0 else -1), "維持在")
        money.append(f"美債 10 年殖利率{verb} {bond['priceDisplay']}" + ("，高於警戒線" if bond["price"] >= us10y_warning else ""))
    if any(money):
        sentences.append("，".join(m for m in money if m))
    title, _ = headline(market, stories)
    others = [shown(s) for s in lead_stories(stories) if shown(s) != title][:2]
    if others:
        intro = "除了上面這則頭條，還要知道：" if title in map(shown, stories) else "最多媒體報導的是："
        sentences.append(intro + "；".join(others))
    spoke = [v for v in voices if any(i["kind"] != "coverage" for i in v["items"])]
    if spoke:
        names = "、".join(v["name"] for v in loudest(spoke))
        sentences.append(f"{names}{f'等 {len(spoke)} 位' if len(spoke) > 3 else ''}有公開發言")
    return "\n".join(f"{x}。" for x in sentences)


def market_lines(market: dict[str, Any], now: datetime, us10y_warning: float) -> list[dict[str, str]]:
    quotes = confirmed(market["quotes"])
    lines: list[dict[str, str]] = []

    us = [quotes[s] for s in ("^GSPC", "^IXIC", "^SOX") if s in quotes]
    if us:
        at = parse_time(us[0]["quoteAsOf"])
        # The Taipei date after midnight is still the previous US trading day.
        day = at.astimezone(ZoneInfo("America/New_York"))
        prefix = "" if us_session(now, quotes) else f"昨夜沒有交易，{day.month}/{day.day} 收盤："
        lines.append({"label": "美股", "text": prefix + "、".join(moved(q) for q in us) + "。"})
    if adr := adr_line(quotes):
        lines.append({"label": "台股先看", "text": adr})
    money = [quotes[s] for s in ("^TNX", "DX-Y.NYB", "BTC-USD") if s in quotes]
    if money:
        text = "、".join(moved(q) for q in money) + "。"
        if quotes.get("^TNX", {}).get("price", 0) >= us10y_warning:
            text += f"殖利率高於 {us10y_warning}% 警戒線。"
        lines.append({"label": "資金", "text": text})
    return lines


# Read left to right: the US night, then Taiwan, then money.
TILES = ("^GSPC", "^IXIC", "^SOX", "NVDA", "TSM", "^TWII", "^TNX", "DX-Y.NYB", "TWD=X", "GC=F", "CL=F", "BTC-USD")


def tiles(market: dict[str, Any], us10y_warning: float) -> list[dict[str, Any]]:
    """The night as coloured tiles. `level` 1 to 3 is how strong the move was; a quote kept from an earlier run is left out."""
    quotes = confirmed(market["quotes"])
    out = []
    for quote in (quotes[s] for s in TILES if s in quotes):
        change = quote.get("change1d") or 0
        # The bond moves in percentage points: 5 bps is an ordinary day, 15 bps a violent one.
        size = abs(change) * 20 if quote["symbol"] == "^TNX" else abs(change)
        # Judge by what is printed, so a tile that reads 0 is never coloured.
        flat = not re.search(r"[1-9]", quote["change1dDisplay"])
        tile = {"name": quote["name"].removesuffix("殖利率").strip(), "price": quote["priceDisplay"], "change": quote["change1dDisplay"],
                "dir": "flat" if flat else "up" if change > 0 else "down", "level": 0 if flat else 1 if size < 1 else 2 if size < 3 else 3}
        if quote["symbol"] == "^TNX" and quote["price"] >= us10y_warning:
            tile["note"] = "高於警戒線"
        out.append(tile)
    return out


def thirty_seconds(market: dict[str, Any], voices: list[dict[str, Any]], now: datetime, us10y_warning: float) -> list[dict[str, str]]:
    lines = market_lines(market, now, us10y_warning)
    if top := loudest(voices):
        said_items = [i for i in top[0]["items"] if i["kind"] != "coverage"] or top[0]["items"]
        lead = next((i for i in said_items if i["lang"] == "zh"), said_items[0])
        text = shown(lead)
        said = text if top[0]["name"] in text else f"{top[0]['name']}：{text}"
        lines.append({"label": "誰說話了", "text": f"{'、'.join(v['name'] for v in top)}。{said}", "url": lead["url"]})
    return lines


def headline(market: dict[str, Any], stories: list[dict[str, Any]]) -> tuple[str, str]:
    """The biggest story and its link, or the market when no story was carried by several outlets."""
    top = lead_stories(stories, 1)
    if top and len(top[0]["outlets"]) >= 3:
        return shown(top[0]), top[0]["url"]
    quotes = confirmed(market["quotes"])
    return "，".join(moved(quotes[s]) for s in ("^IXIC", "^SOX") if s in quotes) or "今天的資料還沒抓齊", ""
