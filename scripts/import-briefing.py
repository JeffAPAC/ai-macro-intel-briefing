#!/usr/bin/env python3
"""Import a new full briefing edition JSON into src/data/briefing.js and rebuild ai_digest.md."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from briefing_lib import generate_ai_digest, load_briefing_data, now_tst_iso, save_briefing_data


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a new structured edition JSON into briefing.js")
    parser.add_argument("--from-json", required=True, help="Path to a JSON file matching the edition schema")
    args = parser.parse_args()

    edition_path = Path(args.from_json)
    edition = json.loads(edition_path.read_text(encoding="utf-8"))
    for req_key in ("id", "title", "periodLabel", "powerCore", "aiFrontier", "macroTech", "crossAxis"):
        if req_key not in edition:
            raise ValueError(f"Missing required edition field: {req_key}")

    data = load_briefing_data()
    editions = [e for e in data.get("editions", []) if e.get("id") != edition["id"]]
    editions.insert(0, edition)
    data["editions"] = editions
    data["meta"]["latestEditionId"] = edition["id"]
    data["meta"]["totalEditions"] = len(editions)
    data["meta"]["lastUpdated"] = now_tst_iso()

    save_briefing_data(data)
    generate_ai_digest(data)
    print(f"Imported edition {edition['id']} ({edition['title']}). Total editions: {len(editions)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
