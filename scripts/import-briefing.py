#!/usr/bin/env python3
"""Add a weekly deep-dive edition (JSON) to src/data/editions.js."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from morning import store


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a new structured edition JSON into editions.js")
    parser.add_argument("--from-json", required=True, help="Path to a JSON file matching the edition schema")
    args = parser.parse_args()

    edition_path = Path(args.from_json)
    edition = json.loads(edition_path.read_text(encoding="utf-8"))
    for req_key in ("id", "title", "periodLabel", "powerCore", "aiFrontier", "macroTech", "crossAxis"):
        if req_key not in edition:
            raise ValueError(f"Missing required edition field: {req_key}")

    data = store.load_editions()
    editions = [edition] + [e for e in data["editions"] if e.get("id") != edition["id"]]
    data["editions"] = editions
    data["meta"]["latestEditionId"] = edition["id"]
    store.write_js(store.EDITIONS_JS, "INTEL_EDITIONS", data)
    print(f"Imported edition {edition['id']} ({edition['title']}). Total editions: {len(editions)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
