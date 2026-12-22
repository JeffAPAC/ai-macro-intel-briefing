"""Daily / weekly / monthly reports.

Daily   : what changed since the previous run (new 實登 batch, new Nangang & 中研硯 records,
          new cancellations, new headlines, rate changes).
Weekly  : ISO-week roll-up of the daily reports + records published that week + metric deltas.
Monthly : month roll-up + market statistics (台北/南港/全國 預售價量, 房貸利率).
"""
from __future__ import annotations

import datetime as dt

from common import DATA, REPORTS, add_months, now_tw, pct, read_json, today_tw, write_json

STATE = DATA / "tracker_state.json"
SNAP = DATA / "snapshots.json"


def _src_date(src: str, today: dt.date) -> dt.date:
    if src.startswith("B"):
        return dt.date(int(src[1:5]), int(src[5:7]), int(src[7:9]))
    if src.startswith("S"):
        y, q = int(src[1:4]) + 1911, int(src[-1])
        return dt.date(y + (q == 4), 1 if q == 4 else q * 3 + 1, 1)
    # CUR: most recent 1/11/21 publication date
    d = today
    while d.day not in (1, 11, 21):
        d -= dt.timedelta(days=1)
    return d


def _series_last(series_med, series_cnt, months, upto):
    """value at month `upto` and the previous month / previous year."""
    if upto not in months:
        return {}
    i = months.index(upto)
    g = lambda k: series_med[k] if 0 <= k < len(series_med) else None  # noqa: E731
    return {"month": upto, "median": g(i), "count": series_cnt[i],
            "mom": pct(g(i), g(i - 1)), "yoy": pct(g(i), g(i - 12)),
            "count_yoy": pct(series_cnt[i], series_cnt[i - 12] if i >= 12 else None)}


def snapshot(res, rates) -> dict:
    p, ng, nat = res["project"], res["nangang"], res["national"]
    return {
        "ref_price": p["ref_price"], "sold": p["sold"], "cancel": p["cancel"],
        "ng_presale_m12": ng["kpi"]["presale"]["m12"], "ng_used_m12": ng["kpi"]["used"]["m12"],
        "near_used_m12": ng["near_kpi"]["used"]["m12"],
        "rate": next((x for x in reversed(rates["rate"]) if x is not None), None) if rates else None,
        "rate_month": rates["months"][-1] if rates else None,
    }


def build(res, news, rates, lvr_state, cfg, log=print):
    today = today_tw()
    tstr = today.isoformat()
    state = read_json(STATE, {})
    first_run = not state
    # Same-day reruns (e.g. the afternoon backup run) diff against the start-of-day baseline,
    # so they don't overwrite the morning report with "nothing new".
    if state.get("base_day") == tstr:
        prev_serials = state.get("base_serials", {})
        first_run = bool(state.get("base_first"))
    else:
        prev_serials = state.get("ng_serials", {})
        state.update(base_day=tstr, base_serials=prev_serials, base_first=first_run, base_lvr_changed=False)
    if lvr_state.get("current_changed"):
        state["base_lvr_changed"] = True
    lvr_state["current_changed"] = bool(state.get("base_lvr_changed"))  # sticky for the day (also used by alerts)
    cur_serials = res["_ng_serials"]
    lookup = res["_ng_lookup"]
    aliases = set(cfg["my_project"]["aliases"])

    new_ng, new_cancel = [], []
    if not first_run:
        for s, canc in cur_serials.items():
            if s not in prev_serials:
                new_ng.append(lookup[s])
            elif canc and not prev_serials.get(s):
                new_cancel.append(lookup[s])
    new_ng.sort(key=lambda r: r["date"], reverse=True)
    new_mine = [r for r in new_ng if r["project"] in aliases]

    news_today = {}
    for cat, items in news.items():
        news_today[cat] = [_slim(i) for i in items if i["first_seen"][:10] == tstr][:15]

    snaps = read_json(SNAP, {})
    snap = snapshot(res, rates)
    prev_key = max((k for k in snaps if k < tstr), default=None)
    prev = snaps.get(prev_key, {}) if prev_key else {}
    snaps[tstr] = snap
    write_json(SNAP, snaps)

    head = []
    if first_run:
        head.append("首次執行：已建立南港預售屋成交基準資料，之後每天會比對新增成交與解約。")
    if lvr_state.get("current_changed") and not first_run:
        head.append("內政部實價登錄已發布新一期資料（每月 1、11、21 日發布）。")
    if new_mine:
        head.append(f"中研硯新增 {len(new_mine)} 筆實登成交！")
    if new_ng:
        head.append(f"南港區新增 {len(new_ng)} 筆預售屋成交登錄。")
    if new_cancel:
        head.append(f"南港區新增 {len(new_cancel)} 筆預售屋解約紀錄"
                    + ("（含中研硯）" if any(r["project"] in aliases for r in new_cancel) else "") + "。")
    if prev.get("rate") is not None and snap["rate"] is not None and snap["rate_month"] != prev.get("rate_month"):
        head.append(f"央行公布 {snap['rate_month']} 五大銀行房貸利率 {snap['rate']:.3f}%（前月 {prev['rate']:.3f}%）。")
    n_news = sum(len(v) for v in news_today.values())
    if n_news:
        head.append(f"今日新增 {n_news} 則相關新聞（中研硯 {len(news_today.get('中研硯', []))}、南港 {len(news_today.get('南港房市', []))}）。")
    if not head:
        head.append("今日無新的實價登錄或重大變化；實價登錄每 10 天更新一次。")

    daily = {"type": "daily", "id": tstr, "title": f"{tstr} 每日報告", "generated": now_tw().isoformat(timespec="minutes"),
             "headline": head, "new_mine": new_mine, "new_ng": new_ng[:100], "new_cancel": new_cancel,
             "news": news_today, "snapshot": snap, "prev_snapshot": prev,
             "lvr_build": lvr_state.get("current_build", "")}
    write_json(REPORTS / "daily" / f"{tstr}.json", daily)

    # ---------- weekly & monthly roll-ups ----------
    iso = today.isocalendar()
    wk_start = today - dt.timedelta(days=iso.weekday - 1)
    wk_id = f"{iso.year}-W{iso.week:02d}"
    _rollup("weekly", wk_id, f"{wk_id} 週報（{wk_start:%m/%d}–{wk_start + dt.timedelta(days=6):%m/%d}）",
            wk_start, today, res, news, rates, snaps, lookup, aliases)
    m_start = today.replace(day=1)
    _rollup("monthly", f"{today:%Y-%m}", f"{today:%Y 年 %m 月} 月報", m_start, today,
            res, news, rates, snaps, lookup, aliases)

    # index
    idx = {}
    for kind in ("daily", "weekly", "monthly"):
        files = sorted((p.stem for p in (REPORTS / kind).glob("*.json")), reverse=True)
        idx[kind] = files
    write_json(REPORTS / "index.json", idx)

    state["ng_serials"] = cur_serials
    state["last_run"] = now_tw().isoformat(timespec="minutes")
    write_json(STATE, state)
    log(f"  reports: daily {tstr}, weekly {wk_id}, new_ng={len(new_ng)} new_mine={len(new_mine)}")


def _slim(i):
    return {k: i[k] for k in ("title", "link", "source", "published")}


def _rollup(kind, rid, title, start, end, res, news, rates, snaps, lookup, aliases):
    today = end
    # records newly *published* in the period (by 實登 batch date)
    pub = [r for r in lookup.values() if start <= _src_date(r["src"], today) <= end]
    pub.sort(key=lambda r: r["date"], reverse=True)
    mine = [r for r in pub if r["project"] in aliases]
    canc = [r for r in pub if r["cancel"]]
    s0 = snaps.get(min((k for k in snaps if k >= start.isoformat()), default=end.isoformat()), {})
    s1 = snaps.get(end.isoformat(), {})
    lo = start.isoformat()
    top_news = {cat: [_slim(i) for i in items if i["published"][:10] >= lo][:20] for cat, items in news.items()}

    nat, ng = res["national"], res["nangang"]
    months = nat["months"]
    ref_m = add_months(f"{today:%Y-%m}", -2)  # latest month with (mostly) complete filings
    tp = nat["cities"].get("臺北市", {})
    allc = nat["cities"].get("全國", {})
    market = {
        "ref_month": ref_m,
        "taipei_presale": _series_last(tp.get("presale", {}).get("median", []), tp.get("presale", {}).get("count", []), months, ref_m),
        "taipei_used": _series_last(tp.get("used", {}).get("median", []), tp.get("used", {}).get("count", []), months, ref_m),
        "nangang_presale": _series_last(ng["monthly"]["presale"]["median"], ng["monthly"]["presale"]["count"], months, ref_m),
        "nangang_used": _series_last(ng["monthly"]["used"]["median"], ng["monthly"]["used"]["count"], months, ref_m),
        "national_presale": _series_last(allc.get("presale", {}).get("median", []), allc.get("presale", {}).get("count", []), months, ref_m),
        "national_used": _series_last(allc.get("used", {}).get("median", []), allc.get("used", {}).get("count", []), months, ref_m),
    }
    head = []
    if mine:
        head.append(f"本期中研硯新揭露 {len(mine)} 筆成交，中位數 {sorted(r['unit'] for r in mine)[len(mine)//2]:.1f} 萬/坪。")
    head.append(f"本期南港新揭露預售成交 {len(pub)} 筆、解約 {len(canc)} 筆。")
    if s0.get("ref_price") and s1.get("ref_price"):
        head.append(f"中研硯參考價 {s1['ref_price']:.1f} 萬/坪（期初 {s0['ref_price']:.1f}，{pct(s1['ref_price'], s0['ref_price']) or 0:+.1f}%）。")
    npre = market["nangang_presale"]
    if npre.get("median"):
        head.append(f"{ref_m} 南港預售中位數 {npre['median']:.1f} 萬/坪、{npre['count']} 筆"
                    + (f"，年增 {npre['yoy']:+.1f}%" if npre.get("yoy") is not None else "") + "。")
    tpp = market["taipei_presale"]
    if tpp.get("median"):
        head.append(f"{ref_m} 台北市預售中位數 {tpp['median']:.1f} 萬/坪、{tpp['count']} 筆"
                    + (f"，成交量年增 {tpp['count_yoy']:+.1f}%" if tpp.get("count_yoy") is not None else "") + "。")
    if rates and rates.get("rate"):
        head.append(f"最新五大銀行房貸利率 {rates['rate'][-1]:.3f}%（{rates['months'][-1]}）。")
    rep = {"type": kind, "id": rid, "title": title, "generated": now_tw().isoformat(timespec="minutes"),
           "period": [start.isoformat(), end.isoformat()], "headline": head,
           "published_mine": mine, "published_ng": pub[:150], "published_cancel": canc,
           "news": top_news, "snapshot_start": s0, "snapshot_end": s1, "market": market}
    write_json(REPORTS / kind / f"{rid}.json", rep)
