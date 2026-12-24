#!/usr/bin/env python3
"""Build 台股盤前, the news to read before the Taiwan market opens. Runs after the brief and the stock data.

    python3 scripts/update-premarket.py                   write today's edition to archive/premarket/
    python3 scripts/update-premarket.py --dry-run         print it, write nothing
    python3 scripts/update-premarket.py --skip-if-ready   exit early when this morning's edition is complete
    python3 scripts/update-premarket.py --learn FILE      add headlines and links pasted from a chat to the examples
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from morning import premarket, store


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-if-ready", action="store_true")
    parser.add_argument("--no-gemini", action="store_true")
    parser.add_argument("--learn", metavar="FILE")
    args = parser.parse_args()

    now = store.now_tst()
    picks = store.load_config("premarket-picks") if premarket.PICKS.exists() else []
    if args.learn:
        grown = premarket.add_picks(picks, premarket.read_paste(Path(args.learn).read_text(encoding="utf-8")), now.date().isoformat())
        premarket.PICKS.write_text("[\n" + ",\n".join("  " + json.dumps(p, ensure_ascii=False) for p in grown) + "\n]\n", encoding="utf-8")
        print(f"Learned {len(grown) - len(picks)} new examples, {len(grown)} in all.")
        return 0

    target = premarket.FOLDER / f"{now.date().isoformat()}.json"
    previous = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    api_key = "" if args.no_gemini else os.environ.get("GEMINI_API_KEY", "").strip()
    if args.skip_if_ready and premarket.is_ready(previous, now, bool(api_key)):
        print("This morning's edition is already complete.")
        return 0
    stock_data = json.loads(store.STOCKS_JSON.read_text(encoding="utf-8")) if store.STOCKS_JSON.exists() else {}
    config, feeds = store.load_config("premarket"), store.load_config("feeds")
    found = premarket.collect(config, feeds, now)
    if found[1] * 2 < found[2]:
        print("Too few searches could be read; keeping the previous edition.")
        return 1

    def make(key: str) -> dict[str, Any]:
        return premarket.edition(config, picks, store.load_daily(), stock_data, store.load_config("stocks"), previous, now, key, found)

    def save(edition: dict[str, Any]) -> None:
        premarket.FOLDER.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(edition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    if api_key and not previous and not args.dry_run:
        save(make(""))  # a slow model can run into the workflow's time limit; the day has an edition either way
    made = make(api_key)
    print(f"{made['health']['feedsOk']}/{made['health']['feedsTotal']} searches, {sum(len(s['items']) for s in made['sections'])} headlines, by {made['writtenBy']}")
    if args.dry_run:
        print(made["summary"])
        for section in [{"label": "總整理", "items": made["roundups"]}, *made["sections"]]:
            print(f"\n{section['label']}", *(f"\n  {i['title']}（{i['source']}，{i['outlets']} 家）{i['codes'] or ''}" for i in section["items"]))
        return 0
    save(made)
    print(f"Wrote {target.relative_to(store.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
