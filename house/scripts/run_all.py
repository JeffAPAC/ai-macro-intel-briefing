"""Entry point: fetch everything, analyze, build alerts + reports, write site/data/*.json.

    python scripts/run_all.py            # full daily update
    python scripts/run_all.py --offline  # re-analyze existing raw data only (no downloads)
"""
from __future__ import annotations

import sys
import time

import analyze
import build_pages
import explore
import export_ai_pack
import feeds
import home_brief
import lvr
import reports
from common import DATA, OUT, load_config, now_tw, read_json, write_json


def build_alerts(res, news, rates, loans, lvr_state, daily_report, cfg):
    """Build prominent Watchlist Alert banners for the top of the Overview page."""
    alerts = []
    tstr = (daily_report or {}).get("id", "")
    new_mine = (daily_report or {}).get("new_mine", [])
    new_cancel = (daily_report or {}).get("new_cancel", [])
    aliases = set(cfg["my_project"]["aliases"])

    if new_mine:
        alerts.append({"level": "good", "tag": "中研硯新成交",
                       "text": f"今日實登新揭露中研硯 {len(new_mine)} 筆成交！最新單價 {new_mine[0]['unit']:.1f} 萬/坪（{new_mine[0]['unitno']}）。",
                       "href": "#project"})
    if any(r["project"] in aliases for r in new_cancel):
        alerts.append({"level": "bad", "tag": "中研硯解約警示",
                       "text": "今日實登揭露中研硯新增解約紀錄，請立即至中研硯分頁確認戶別。",
                       "href": "#project"})
    elif new_cancel:
        alerts.append({"level": "warn", "tag": "南港解約動態",
                       "text": f"今日南港區新揭露 {len(new_cancel)} 筆預售屋解約紀錄。",
                       "href": "#nangang"})
    if lvr_state.get("current_changed"):
        alerts.append({"level": "info", "tag": "實登新一期發布",
                       "text": f"內政部實價登錄已更新：{lvr_state.get('current_build', '')[:70]}",
                       "href": "#reports"})
    if loans and loans.get("construction_yoy"):
        cy = loans["construction_yoy"][-1]
        cm = loans["months"][-1]
        if cy is not None and cy < 0:
            alerts.append({"level": "warn", "tag": "土建融負成長",
                           "text": f"央行 {cm} 建築貸款（土建融）餘額年增率 {cy:+.2f}%（建商推案縮手、銀行控管不動產放款訊號）。",
                           "href": "#rates"})
    mine_news = [i for i in news.get("中研硯", []) if i.get("first_seen", "")[:10] == tstr]
    if mine_news:
        alerts.append({"level": "info", "tag": "中研硯新新聞",
                       "text": f"今日新收錄 {len(mine_news)} 則中研硯相關新聞：{mine_news[0]['title']}",
                       "href": "#news"})
    return alerts


def main():
    offline = "--offline" in sys.argv
    t0 = time.time()
    cfg = load_config()
    print("[1/6] 實價登錄 open data + 台北租賃/實坪/備註")
    lvr_stale = False
    if offline:
        state = read_json(lvr.STATE, {"sources": {}})
    else:
        try:
            state = lvr.update_sources(cfg["history_start_season"])
        except Exception as e:  # noqa: BLE001 — keep news/rates/report updating when MOI is down
            print(f"  ⚠ 實價登錄更新失敗，沿用上次資料繼續：{e}")
            state = read_json(lvr.STATE, {"sources": {}})
            state["current_changed"] = False
            lvr_stale = True
    extras = lvr.load_focus_extras(state)
    print(f"  extras loaded: {len(extras['notes'])} notes, {len(extras['indoor'])} indoor, {len(extras['rentals'])} rentals")

    print("[2/6] 央行利率與貸款餘額（房貸 / 建築貸款）")
    rates = read_json(DATA / "rates_cache.json") if offline else feeds.fetch_rates()
    loans = read_json(DATA / "loans_cache.json") if offline else feeds.fetch_loans()

    print("[3/6] 內政部建照／使照（供給與交屋潮）")
    permits = read_json(DATA / "permits_cache.json") if offline else feeds.fetch_permits()

    print("[4/6] 房市新聞")
    news = read_json(feeds.NEWS_ARCHIVE, {}) if offline else feeds.fetch_news(cfg["news_queries"])

    print("[5/6] 分析與房市溫度計")
    collector = explore.Collector(cfg.get("name_fixes"))
    res = analyze.analyze(collector.tap(lvr.iter_records(state)), cfg, state, rates, loans, permits, extras)

    write_json(OUT / "explore.json", explore.build(list(collector.rows.values())))
    write_json(OUT / "national.json", res["national"])
    write_json(OUT / "districts.json", res["districts"])
    write_json(OUT / "nangang.json", res["nangang"])
    write_json(OUT / "project.json", res["project"])
    write_json(OUT / "thermometer.json", res["thermometer"])
    if rates:
        write_json(OUT / "rates.json", rates)
    if loans:
        write_json(OUT / "loans.json", loans)
    if permits:
        write_json(OUT / "permits.json", permits)
    write_json(OUT / "news.json", {cat: [{k: i[k] for k in ("title", "link", "source", "published", "first_seen")}
                                         for i in items[:80]] for cat, items in news.items()})
    write_json(OUT / "policies.json", sorted(cfg.get("policies", []), key=lambda p: p["date"], reverse=True))

    print("[6/6] 日/週/月報與異動提醒")
    reports.build(res, news, rates, state, cfg)
    rep_idx = read_json(OUT / "reports" / "index.json", {})
    daily_rep = read_json(OUT / "reports" / "daily" / f"{rep_idx['daily'][0]}.json") if rep_idx.get("daily") else None
    alerts = build_alerts(res, news, rates, loans, state, daily_rep, cfg)
    write_json(OUT / "alerts.json", alerts)

    write_json(OUT / "meta.json", {"updated": now_tw().isoformat(timespec="minutes"),
                                   "coverage": res["coverage"], "project": cfg["my_project"]["name"],
                                   "district": cfg["focus_district"], "lvr_stale": lvr_stale})
    home_brief.main()
    export_ai_pack.write_digest()
    build_pages.main()
    print(f"done in {time.time() - t0:.0f}s" + ("（實價登錄沿用舊資料）" if lvr_stale else ""))


if __name__ == "__main__":
    main()
