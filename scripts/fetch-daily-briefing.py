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

from morning import compose, market, news, publish, store, tw_kols

# The Nasdaq composite prints its final value about 75 minutes after the winter close (05:00 in Taiwan).
READY_AT = (6, 20)


def is_ready(day: dict[str, Any], now: datetime) -> bool:
    """True when today's brief was built after the US close and its feeds worked."""
    built = store.parse_time(day.get("generatedAt"))
    if built is None or built.date() != now.date():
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

    start, end = compose.night_window(now)
    title, title_url = compose.headline(board, stories)
    day: dict[str, Any] = {
        "date": now.date().isoformat(), "generatedAt": now.isoformat(),
        "night": {"from": start.isoformat(), "to": end.isoformat(),
                  "us": compose.us_session(now, market.confirmed(board["quotes"]))},
        "headline": title, "headlineUrl": title_url,
        "summary": compose.summary(board, voices, stories, now, markets["us10yWarning"]),
        "brief": compose.thirty_seconds(board, voices, now, markets["us10yWarning"]),
        "watch": "", "writtenBy": "rules",
        "groups": people["groups"], "topics": feeds["topics"],
        "market": board, "voices": voices, "stories": stories,
        "weekly": latest_weekly(),
        "health": {"feedsOk": feeds_ok, "feedsTotal": feeds_total},
    }

    print("[3/4] Summary")
    written = compose.synthesize(board, voices, stories, api_key) if api_key else None
    if written:
        day.update(headline=written["headline"], headlineUrl="", summary=written["summary"], brief=written["brief"], watch=written["watch"], writtenBy=written["model"])
        for voice in voices:
            if voice["items"] and voice["id"] in written["voices"]:
                voice["note"] = written["voices"][voice["id"]]
        for story in stories:
            if story["lang"] == "en" and story["id"] in written["translations"]:
                story["titleZh"] = written["translations"][story["id"]]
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

    if args.skip_if_ready and is_ready(previous, now):
        print("Today's brief is already complete.")
        return 0
    api_key = "" if args.no_gemini else os.environ.get("GEMINI_API_KEY", "").strip()
    day = build(now, previous, api_key)
    print("[4/4] Taiwan finance YouTubers")
    tw_payload, ok, total = tw_kols.refresh(store.load_config("tw-kols"), store.load_tw_kols(), now)
    print(f"      {ok}/{total} channels, {len(tw_payload['recentVideos'])} archived videos")
    if args.dry_run:
        print("\n" + publish.digest(day))
        return 0
    publish.write_all(day, store.load_history())
    tw_kols.write(tw_payload)
    print(f"Wrote {store.DAILY_JS.relative_to(store.ROOT)}, {store.TW_KOLS_JS.relative_to(store.ROOT)} and archive/{day['date']}.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
