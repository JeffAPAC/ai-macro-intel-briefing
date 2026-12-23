#!/usr/bin/env python3
"""Refresh the news, announcements and prices behind 我的自選股. Runs after the brief and reuses its headlines.

    python3 scripts/update-stocks.py                  fetch and write src/data/stocks.json
    python3 scripts/update-stocks.py --dry-run        fetch and print a sample, write nothing
    python3 scripts/update-stocks.py --skip-if-ready  exit early when this morning's file is already there
"""

from __future__ import annotations

import argparse
import json

from morning import stocks, store

READY_AT = (5, 0)  # the US close, in winter


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-if-ready", action="store_true")
    args = parser.parse_args()

    now = store.now_tst()
    previous = json.loads(store.STOCKS_JSON.read_text(encoding="utf-8")) if store.STOCKS_JSON.exists() else {}
    if args.skip_if_ready and stocks.is_ready(previous, now, READY_AT):
        print("This morning's stock news is already there.")
        return 0
    data = stocks.build(store.load_config("stocks"), store.load_config("feeds"), store.load_daily(), previous, now)
    if data is None:
        print("No price list or no news search could be read; keeping the previous file.")
        return 1
    print(f"{data['health']['newsOk']}/{data['health']['newsTotal']} searches, {len(data['stocks'])} stocks, "
          f"{len(data['newsByCode'])} with news, {len(data['notices'])} announcements, prices {data['priceDates']}")
    if args.dry_run:
        for code in list(data["newsByCode"])[:40]:
            print(code, *(f"\n   {data['news'][i]['title']}（{data['news'][i]['source']}，{data['news'][i]['outlets']} 家）" for i in data["newsByCode"][code]))
        return 0
    # One entry per line keeps the daily diff readable.
    body = ",\n".join(f"{json.dumps(key)}: " + (
        "[\n" + ",\n".join(json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in value) + "\n]" if key in ("stocks", "news", "notices")
        else json.dumps(value, ensure_ascii=False, separators=(",", ":"))) for key, value in data.items())
    store.STOCKS_JSON.write_text("{" + body + "}\n", encoding="utf-8")
    print(f"Wrote {store.STOCKS_JSON.relative_to(store.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
