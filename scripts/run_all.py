"""Entry point: fetch everything, analyze, write site/data/*.json and reports.

    python scripts/run_all.py            # full daily update
    python scripts/run_all.py --offline  # re-analyze existing raw data only (no downloads)
"""
from __future__ import annotations

import sys
import time

import analyze
import feeds
import lvr
import reports
from common import OUT, load_config, now_tw, read_json, write_json, DATA


def main():
    offline = "--offline" in sys.argv
    t0 = time.time()
    cfg = load_config()
    print("[1/5] 實價登錄 open data")
    state = read_json(lvr.STATE, {"sources": {}}) if offline else lvr.update_sources(cfg["history_start_season"])
    print("[2/5] 房貸利率")
    rates = read_json(DATA / "rates_cache.json") if offline else feeds.fetch_rates()
    print("[3/5] 新聞")
    news = read_json(feeds.NEWS_ARCHIVE, {}) if offline else feeds.fetch_news(cfg["news_queries"])
    print("[4/5] 分析")
    res = analyze.analyze(lvr.iter_records(state), cfg, state, rates)

    write_json(OUT / "national.json", res["national"])
    write_json(OUT / "districts.json", res["districts"])
    write_json(OUT / "nangang.json", res["nangang"])
    write_json(OUT / "project.json", res["project"])
    if rates:
        write_json(OUT / "rates.json", rates)
    write_json(OUT / "news.json", {cat: [{k: i[k] for k in ("title", "link", "source", "published", "first_seen")}
                                         for i in items[:80]] for cat, items in news.items()})
    write_json(OUT / "policies.json", sorted(cfg.get("policies", []), key=lambda p: p["date"], reverse=True))

    print("[5/5] 報告")
    reports.build(res, news, rates, state, cfg)
    write_json(OUT / "meta.json", {"updated": now_tw().isoformat(timespec="minutes"),
                                   "coverage": res["coverage"], "project": cfg["my_project"]["name"],
                                   "district": cfg["focus_district"]})
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
