#!/usr/bin/env python3
"""Build 台股趨勢, why the TAIEX rose or fell on each of the last three trading days. Runs after 台股盤前.

    python3 scripts/update-trend.py                   write today's edition to archive/trend/
    python3 scripts/update-trend.py --dry-run         print it, write nothing
    python3 scripts/update-trend.py --skip-if-ready   exit early when this morning's edition is complete
"""

from __future__ import annotations

import argparse
import json
import os

from morning import store, trend


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-if-ready", action="store_true")
    parser.add_argument("--no-gemini", action="store_true")
    args = parser.parse_args()

    now = store.now_tst()
    today = now.date().isoformat()
    previous = trend.load(today) or {}
    api_key = "" if args.no_gemini else os.environ.get("GEMINI_API_KEY", "").strip()
    if args.skip_if_ready and trend.is_ready(previous, now, bool(api_key)):
        print("This morning's edition is already complete.")
        return 0
    config = store.load_config("trend")
    try:
        days = trend.latest_days(now.date(), config["days"])
    except (ValueError, KeyError, IndexError) as exc:
        print(f"The exchange's files could not be read ({type(exc).__name__}: {exc}); keeping the previous edition.")
        return 1
    if len(days) < config["days"]:
        print(f"Only {len(days)} trading days could be read; keeping the previous edition.")
        return 1
    found = trend.collect(config)
    made = trend.edition(config, days, found, now, api_key, previous or trend.newest_before(today))
    print(f"{found[1]}/{found[2]} sources, headlines per day {made['health']['headlines']}, by {made['writtenBy']}")
    if previous and made["writtenBy"] == "rules" and previous.get("writtenBy") != "rules":
        print("Gemini did not answer; keeping this morning's written edition.")
        return 0
    if args.dry_run:
        print(made["summary"])
        for d in made["days"]:
            print(f"\n{d['date']}  {d['facts']}\n  {d['reason']}")
        return 0
    trend.FOLDER.mkdir(parents=True, exist_ok=True)
    (trend.FOLDER / f"{today}.json").write_text(json.dumps(made, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote archive/trend/{today}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
