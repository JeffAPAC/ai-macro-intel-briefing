#!/usr/bin/env python3
"""Weekly review of the YouTubers' stances: config/tw-kols.json in, the same file and the page data out.

    python3 scripts/update-stances.py                 review every channel still due in this review
    python3 scripts/update-stances.py --only gooaye   review one channel (comma-separated for more)
    python3 scripts/update-stances.py --dry-run       print the result, write nothing

Needs GEMINI_API_KEY. The rules are in scripts/morning/stances.py.
"""

from __future__ import annotations

import argparse
import json
import os

from morning import scorecard, stances, store, tw_kols


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GEMINI_API_KEY is not set; the stances stay as they are.")

    now, config = store.now_tst(), store.load_config("tw-kols")
    results = stances.run(config, now, api_key, args.only, store.load_tw_kols().get("recentVideos"))
    if not results:
        print("No channel was reviewed: all are done, or it is too late in the day.")
        return 0
    if args.dry_run:
        print(json.dumps([p for p in config["profiles"] if p["id"] in results], ensure_ascii=False, indent=1))
        return 0
    store.save_config("tw-kols", config)
    payload = {**store.load_tw_kols(), "profiles": config["profiles"], "stanceReview": config.get("stanceReview", {})}
    tw_kols.write(payload)
    scorecard.write(scorecard.update(config, now))
    failed = [k for k, status in results.items() if status == "failed"]
    print(f"Reviewed {len(results) - len(failed)}/{len(results)}" + (f"; still due: {', '.join(failed)}" if failed else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
