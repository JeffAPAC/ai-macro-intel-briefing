#!/usr/bin/env python3
"""Build 國外 AI 新技術, the AI techniques the English-speaking world discussed overnight. Runs after the brief.

    python3 scripts/update-ai-learn.py                   write today's edition to archive/ai/
    python3 scripts/update-ai-learn.py --dry-run         print it, write nothing
    python3 scripts/update-ai-learn.py --skip-if-ready   exit early when this morning's edition is complete
"""

from __future__ import annotations

import argparse
import json
import os

from morning import ai_learn, store


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-if-ready", action="store_true")
    parser.add_argument("--no-gemini", action="store_true")
    args = parser.parse_args()

    now = store.now_tst()
    target = ai_learn.FOLDER / f"{now.date().isoformat()}.json"
    previous = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    api_key = "" if args.no_gemini else os.environ.get("GEMINI_API_KEY", "").strip()
    if args.skip_if_ready and ai_learn.is_ready(previous, now, bool(api_key)):
        if previous.get("writtenBy") != "rules" and ai_learn.add_diagrams(previous["items"], api_key) and not args.dry_run:
            target.write_text(json.dumps(previous, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"Added diagrams to {target.relative_to(store.ROOT)}")
            return 0
        print("This morning's edition is already complete.")
        return 0
    config = store.load_config("ai-learn")
    found = ai_learn.collect(config, now)
    if found[1] * 2 < found[2]:
        print(f"Only {found[1]}/{found[2]} sources could be read; keeping the previous edition.")
        return 1
    made = ai_learn.edition(config, found, now, api_key)
    if previous and made["writtenBy"] == "rules" and previous.get("writtenBy") != "rules":
        print("Gemini did not answer; keeping this morning's written edition.")
        return 0
    print(f"{made['health']['sourcesOk']}/{made['health']['sourcesTotal']} sources, {made['health']['candidates']} candidates, "
          f"{len(made['items'])} picked by {made['writtenBy']}")
    if args.dry_run:
        print(made["summary"])
        for item in made["items"]:
            print(f"\n[{item['audience']}・{item['tag']}] {item['title']}", *(f"\n  {s['name']}：{s['url']}" for s in item["sources"]))
        return 0
    ai_learn.FOLDER.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(made, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {target.relative_to(store.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
