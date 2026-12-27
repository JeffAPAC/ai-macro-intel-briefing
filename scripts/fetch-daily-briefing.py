#!/usr/bin/env python3
"""Build this morning's brief. No packages, no API key required.

    python3 scripts/fetch-daily-briefing.py                  fetch and write everything
    python3 scripts/fetch-daily-briefing.py --dry-run        fetch, print the brief, write nothing
    python3 scripts/fetch-daily-briefing.py --skip-if-ready  exit early when today's brief already has the US close

Set GEMINI_API_KEY to have Gemini write the summary and translate English headlines.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime
from typing import Any

from morning import compose, gemini, market, news, publish, scorecard, store, tw_kols

# The automatic build starts at 06:00, an hour after the winter close (05:00 in Taiwan). Closing prices have settled by
# then: on 2026-12-23 the quotes at 05:56 and 06:22 were the same, only the Nasdaq time stamp still moved.
READY_AT = (6, 0)


def is_ready(day: dict[str, Any], now: datetime, wants_ai: bool = False) -> bool:
    """True when today's brief was built after the US close, its feeds worked and the AI summary, if wanted, is there."""
    built = store.parse_time(day.get("generatedAt"))
    if built is None or built.date() != now.date():
        return False
    if wants_ai and day.get("writtenBy") == "rules":
        return False
    health = day.get("health", {})
    return (built.hour, built.minute) >= READY_AT and health.get("feedsOk", 0) * 2 >= health.get("feedsTotal", 1)


def latest_weekly() -> dict[str, str]:
    edition = store.load_editions()["editions"][0]
    return {"title": edition["title"], "subtitle": edition["subtitle"], "period": edition["periodLabel"], "image": edition["coverImage"]}


def build(now: datetime, previous: dict[str, Any], api_key: str) -> dict[str, Any]:
    people = store.load_config("people")
    feeds = store.load_config("feeds")
    markets = store.load_config("markets")

    print("[1/4] Quotes")
    board = market.refresh(markets["assets"], previous.get("market", {}).get("quotes", []))
    print(f"      {board['coverage']}")
    print("[2/4] Voices and stories")
    voices, voices_ok, voices_total = news.fetch_voices(people["people"], feeds, now)
    stories, stories_ok, stories_total = news.fetch_stories(feeds, people["people"], now)
    feeds_ok, feeds_total = voices_ok + stories_ok, voices_total + stories_total
    print(f"      {feeds_ok}/{feeds_total} feeds, {sum(bool(v['items']) for v in voices)} people, {len(stories)} stories")
    if feeds_ok == 0:
        raise SystemExit("No news feed could be read; keeping the previous brief.")

    items = [i for v in voices for i in v["items"]] + stories
    gemini.reuse_translations(items, previous)
    if api_key:
        gemini.translate(items, people["people"], api_key)
    gemini.localise(items)

    start, end = compose.night_window(now)
    title, title_url = compose.headline(board, stories)
    day: dict[str, Any] = {
        "date": now.date().isoformat(), "generatedAt": now.isoformat(),
        "night": {"from": start.isoformat(), "to": end.isoformat(),
                  "us": compose.us_session(now, market.confirmed(board["quotes"]))},
        "headline": title, "headlineUrl": title_url,
        "summary": compose.summary(board, voices, stories, now, markets["us10yWarning"]),
        "brief": compose.thirty_seconds(board, voices, now, markets["us10yWarning"]),
        "tiles": compose.tiles(board, markets["us10yWarning"]),
        "watch": "", "writtenBy": "rules",
        "groups": people["groups"], "topics": feeds["topics"],
        "market": board, "voices": voices, "stories": stories,
        "weekly": latest_weekly(),
        "health": {"feedsOk": feeds_ok, "feedsTotal": feeds_total},
    }

    print("[3/4] Summary")
    ai_voices, ai_stories = news.for_ai(voices, stories, feeds)
    written = gemini.write_summary(board, ai_voices, ai_stories, api_key) if api_key else None
    if written:
        day.update(headline=written["headline"], headlineUrl="", summary=written["summary"], brief=compose.market_lines(board, now, markets["us10yWarning"]) + written["brief"],
                   watch=written["watch"], writtenBy=written["model"])
        for voice in voices:
            if voice["items"] and voice["id"] in written["voices"]:
                voice["note"] = written["voices"][voice["id"]]
    elif api_key and previous.get("writtenBy", "rules") != "rules" and is_ready(previous, now):
        # Gemini is busy, but it already wrote about this same night after the US close.
        day.update({key: previous[key] for key in ("headline", "headlineUrl", "summary", "brief", "watch", "writtenBy")})
    print(f"      by {day['writtenBy']}: {day['headline']}")
    return day


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-if-ready", action="store_true")
    parser.add_argument("--no-gemini", action="store_true")
    parser.add_argument("--kols-only", action="store_true", help="Refresh only Taiwan finance YouTubers RSS feed")
    args = parser.parse_args()

    now, previous = store.now_tst(), store.load_daily()
    if args.kols_only:
        print("[1/1] Taiwan finance YouTubers")
        tw_payload, ok, total = tw_kols.refresh(store.load_config("tw-kols"), store.load_tw_kols(), now)
        print(f"      {ok}/{total} channels, {len(tw_payload['recentVideos'])} archived videos")
        if not args.dry_run:
            tw_kols.write(tw_payload)
            print(f"Wrote {store.TW_KOLS_JS.relative_to(store.ROOT)}")
        return 0

    api_key = "" if args.no_gemini else os.environ.get("GEMINI_API_KEY", "").strip()
    if args.skip_if_ready and is_ready(previous, now, bool(api_key)):
        print("Today's brief is already complete.")
        return 0
    day = build(now, previous, api_key)
    print("[4/4] Taiwan finance YouTubers")
    kols = store.load_config("tw-kols")
    tw_payload, ok, total = tw_kols.refresh(kols, store.load_tw_kols(), now)
    card = scorecard.update(kols, now)
    print(f"      {ok}/{total} channels, {len(tw_payload['recentVideos'])} archived videos")
    if args.dry_run:
        print("\n" + publish.digest(day))
        return 0
    publish.write_all(day, store.load_history())
    tw_kols.write(tw_payload)
    scorecard.write(card)
    print(f"Wrote {store.DAILY_JS.relative_to(store.ROOT)}, {store.TW_KOLS_JS.relative_to(store.ROOT)} and archive/{day['date']}.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
