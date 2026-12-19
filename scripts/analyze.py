"""Turn compact 實價登錄 records into the JSON the dashboard reads."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter, defaultdict

from common import add_months, median, month_range, pct, quantile, r1, today_tw, ym

CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def cn_floor(s: str):
    """'八層' -> 8, '二十三層' -> 23, '十二層' -> 12; first floor only for multi-floor."""
    if not s:
        return None
    s = re.split(r"[，,、]", s)[0].replace("層", "").replace("樓", "")
    if s.isdigit():
        return int(s)
    if not s or any(c not in CN for c in s):
        return None
    if "十" in s:
        a, _, b = s.partition("十")
        return (CN.get(a, 1) if a else 1) * 10 + (CN.get(b, 0) if b else 0)
    return CN.get(s)


def classify(r) -> str:
    if r["kind"] == "b":
        return "presale"
    age = r.get("age")
    if age not in ("", None) and int(age) <= 3:
        return "new"
    return "used"


def _valid(r) -> bool:
    return not r["cancel"] and r["special"] in ("0", 0)


def _stats(rows, key="unit"):
    v = [float(r[key]) for r in rows]
    if not v:
        return {"n": 0}
    return {"n": len(v), "median": r1(median(v)), "p25": r1(quantile(v, .25)),
            "p75": r1(quantile(v, .75)), "min": r1(min(v)), "max": r1(max(v)),
            "mean": r1(sum(v) / len(v))}


def _date(s):
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def _rec(r, cfg_names=()):
    return {
        "date": f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:]}",
        "project": r["project"], "unitno": r["unitno"], "floor": cn_floor(r["floor"]),
        "tfloor": r["tfloor"], "area": float(r["area"]), "rooms": r["rooms"],
        "price": float(r["price"]), "park": float(r["park"]), "unit": float(r["unit"]),
        "cancel": r["cancel"], "special": int(r["special"]), "btype": r["btype"],
        "addr": r["addr"], "kind": classify(r), "age": r["age"],
    }


# ------------------------------------------------------------------ main entry
def analyze(records_iter, cfg: dict, lvr_state: dict, rates: dict | None) -> dict:
    today = today_tw()
    start_month = "2021-07"
    end_month = ym(today)
    months = month_range(start_month, end_month)
    focus_city = cfg["focus_city"]
    focus_dist = cfg["focus_district"]
    proj_cfg = cfg["my_project"]
    aliases = set(proj_cfg["aliases"])
    near_kw = cfg["nearby_keywords"]

    # ---- pass 1: dedupe (later sources override earlier) ----
    slim = {}      # serial -> (city, cls, ym, unit, valid)  for national stats
    taipei = {}    # serial -> full row (focus city only)
    for r in records_iter:
        s = r["serial"] or f"{r['src']}-{r['date']}-{r['addr']}-{r['price']}"
        m = f"{r['date'][:4]}-{r['date'][4:6]}"
        slim[s] = (r["city"], classify(r), m, float(r["unit"]), _valid(r))
        if r["city"] == focus_city:
            taipei[s] = r

    # ---- national monthly series ----
    from lvr import CITY
    buckets = defaultdict(list)
    for city, cls, m, unit, valid in slim.values():
        if not valid or m < start_month:
            continue
        buckets[(city, cls, m)].append(unit)
        buckets[("ALL", cls, m)].append(unit)
    del slim
    national = {"months": months, "cities": {}}
    for code, name in [("ALL", "全國")] + list(CITY.items()):
        entry = {}
        for cls in ("presale", "new", "used"):
            med, cnt = [], []
            for m in months:
                v = buckets.get((code, cls, m), [])
                med.append(r1(median(v)) if len(v) >= 3 else None)
                cnt.append(len(v))
            entry[cls] = {"median": med, "count": cnt}
        if sum(entry["presale"]["count"]) + sum(entry["used"]["count"]) > 0:
            national["cities"][name] = entry
    # last 2 months are always under-reported (30-day filing + 10-day publication cycle)
    national["incomplete_from"] = add_months(end_month, -1)

    # city league table: last 12 complete months vs previous 12
    last12 = month_range(add_months(end_month, -13), add_months(end_month, -2))
    prev12 = month_range(add_months(end_month, -25), add_months(end_month, -14))
    league = []
    for code, name in [("ALL", "全國")] + list(CITY.items()):
        row = {"city": name}
        for cls in ("presale", "new", "used"):
            a = sum((buckets.get((code, cls, m), []) for m in last12), [])
            b = sum((buckets.get((code, cls, m), []) for m in prev12), [])
            row[cls] = {"median": r1(median(a)), "n": len(a), "yoy": pct(median(a), median(b)),
                        "n_yoy": pct(len(a), len(b))}
        if row["used"]["n"] or row["presale"]["n"]:
            league.append(row)
    national["league"] = league
    national["league_window"] = [last12[0], last12[-1]]
    del buckets

    # ---- Taipei districts ----
    tp = list(taipei.values())
    dist_rows = defaultdict(lambda: defaultdict(list))
    for r in tp:
        if not _valid(r):
            continue
        m = f"{r['date'][:4]}-{r['date'][4:6]}"
        win = "a" if m in last12 else ("b" if m in prev12 else None)
        if win:
            dist_rows[r["dist"]][(classify(r), win)].append(float(r["unit"]))
    districts = []
    for d, g in dist_rows.items():
        row = {"dist": d}
        for cls in ("presale", "new", "used"):
            a, b = g.get((cls, "a"), []), g.get((cls, "b"), [])
            row[cls] = {"median": r1(median(a)), "n": len(a), "yoy": pct(median(a), median(b))}
        pm, um = row["presale"]["median"], row["used"]["median"]
        row["premium"] = pct(pm, um)
        districts.append(row)
    districts.sort(key=lambda x: -(x["presale"]["median"] or 0))

    # ---- Nangang ----
    ng = [r for r in tp if r["dist"] == focus_dist]
    ng_monthly = {}
    for cls in ("presale", "new", "used"):
        med, cnt, canc = [], [], []
        by_m = defaultdict(list)
        by_mc = Counter()
        for r in ng:
            if classify(r) != cls:
                continue
            m = f"{r['date'][:4]}-{r['date'][4:6]}"
            if r["cancel"]:
                by_mc[m] += 1
            elif _valid(r):
                by_m[m].append(float(r["unit"]))
        for m in months:
            v = by_m.get(m, [])
            med.append(r1(median(v)) if v else None)
            cnt.append(len(v))
            canc.append(by_mc.get(m, 0))
        ng_monthly[cls] = {"median": med, "count": cnt, "cancel": canc}

    def quarter(m):
        y, mo = m.split("-")
        return f"{y}Q{(int(mo) - 1) // 3 + 1}"

    quarters = sorted({quarter(m) for m in months})

    def qseries(rows):
        out = {}
        for cls in ("presale", "new", "used"):
            by_q = defaultdict(list)
            for r in rows:
                if classify(r) == cls and _valid(r):
                    by_q[quarter(f"{r['date'][:4]}-{r['date'][4:6]}")].append(float(r["unit"]))
            out[cls] = {"median": [r1(median(by_q.get(q, []))) for q in quarters],
                        "count": [len(by_q.get(q, [])) for q in quarters]}
        return out

    near = [r for r in ng if any(k in (r["addr"] or "") for k in near_kw)]

    # projects table (presale, last 36 months)
    cutoff36 = (today - dt.timedelta(days=365 * 3)).strftime("%Y%m%d")
    d90 = (today - dt.timedelta(days=90)).strftime("%Y%m%d")
    proj_rows = defaultdict(list)
    for r in ng:
        if r["kind"] == "b" and r["date"] >= cutoff36 and r["project"]:
            proj_rows[r["project"]].append(r)
    projects = []
    for name, rows in proj_rows.items():
        valid = [r for r in rows if _valid(r)]
        rows_sorted = sorted(valid, key=lambda r: r["date"])
        half = len(rows_sorted) // 2
        early = median([float(r["unit"]) for r in rows_sorted[:half]]) if half >= 2 else None
        late = median([float(r["unit"]) for r in rows_sorted[half:]]) if half >= 2 else None
        addr = Counter(r["addr"] for r in rows).most_common(1)[0][0]
        projects.append({
            "name": name, "addr": addr, "n": len(valid), "cancel": sum(1 for r in rows if r["cancel"]),
            "n90": sum(1 for r in valid if r["date"] >= d90),
            "median": r1(median([float(r["unit"]) for r in valid])),
            "min": r1(min((float(r["unit"]) for r in valid), default=None)) if valid else None,
            "max": r1(max((float(r["unit"]) for r in valid), default=None)) if valid else None,
            "area": r1(median([float(r["area"]) for r in valid])),
            "price": r1(median([float(r["price"]) for r in valid])),
            "first": min(r["date"] for r in rows), "last": max(r["date"] for r in rows),
            "trend": pct(late, early),
            "near": any(k in addr for k in near_kw),
            "mine": name in aliases,
        })
    projects.sort(key=lambda p: p["last"], reverse=True)

    ng_recent = sorted((r for r in ng if r["kind"] == "b"), key=lambda r: r["date"], reverse=True)[:250]
    ng_cancels = sorted((r for r in ng if r["cancel"]), key=lambda r: r["date"], reverse=True)[:100]

    def win_median(rows, cls, months_back):
        lo = (today - dt.timedelta(days=30 * months_back)).strftime("%Y%m%d")
        v = [float(r["unit"]) for r in rows if classify(r) == cls and _valid(r) and r["date"] >= lo]
        return r1(median(v)), len(v)

    ng_kpi = {}
    for cls in ("presale", "new", "used"):
        m6, n6 = win_median(ng, cls, 6)
        m12, n12 = win_median(ng, cls, 12)
        ng_kpi[cls] = {"m6": m6, "n6": n6, "m12": m12, "n12": n12}
    # yoy of 12m window
    lo24 = (today - dt.timedelta(days=730)).strftime("%Y%m%d")
    lo12 = (today - dt.timedelta(days=365)).strftime("%Y%m%d")
    for cls in ("presale", "used"):
        prev = [float(r["unit"]) for r in ng if classify(r) == cls and _valid(r) and lo24 <= r["date"] < lo12]
        ng_kpi[cls]["yoy"] = pct(ng_kpi[cls]["m12"], median(prev))
    near_kpi = {cls: dict(zip(("m12", "n12"), win_median(near, cls, 12))) for cls in ("presale", "new", "used")}

    nangang = {
        "months": months, "monthly": ng_monthly, "quarters": quarters,
        "quarterly": qseries(ng), "near_quarterly": qseries(near),
        "kpi": ng_kpi, "near_kpi": near_kpi, "projects": projects,
        "recent": [_rec(r) for r in ng_recent], "cancels": [_rec(r) for r in ng_cancels],
        "premium_presale_vs_used": pct(ng_kpi["presale"]["m12"], ng_kpi["used"]["m12"]),
        "incomplete_from": national["incomplete_from"],
    }

    # ---- my project ----
    mine = sorted((r for r in tp if r["kind"] == "b" and (r["project"] in aliases)),
                  key=lambda r: r["date"])
    valid = [r for r in mine if _valid(r)]
    units = [float(r["unit"]) for r in valid]
    st = _stats(valid)
    list_mid = (proj_cfg["list_price_low"] + proj_cfg["list_price_high"]) / 2
    by_floor = defaultdict(list)
    by_rooms = defaultdict(list)
    for r in valid:
        f = cn_floor(r["floor"])
        if f:
            by_floor[f].append(float(r["unit"]))
        by_rooms[r["rooms"] or "?"].append(r)
    by_month = defaultdict(list)
    for r in valid:
        by_month[f"{r['date'][:4]}-{r['date'][4:6]}"].append(float(r["unit"]))
    first5 = median(units[:5]) if len(units) >= 6 else None
    last5 = median(units[-5:]) if len(units) >= 6 else None
    recent12 = [float(r["unit"]) for r in valid if r["date"] >= lo12]
    ref_price = r1(median(recent12)) if len(recent12) >= 3 else st.get("median")
    sold = len(valid)
    n_cancel = sum(1 for r in mine if r["cancel"])
    last_date = mine[-1]["date"] if mine else None
    days_since = (today - _date(last_date)).days if last_date else None

    rate_now = rate_prev = None
    if rates and rates.get("rate"):
        rr = [x for x in rates["rate"] if x is not None]
        if len(rr) >= 13:
            rate_now, rate_prev = rr[-1], rr[-13]

    signals = []

    def sig(level, title, detail):
        signals.append({"level": level, "title": title, "detail": detail})

    if first5 and last5:
        ch = pct(last5, first5)
        sig("good" if ch >= 0 else "warn", "建案成交價走勢",
            f"最近 5 筆成交中位數 {last5:.1f} 萬/坪，較最早 5 筆 {first5:.1f} 萬/坪 {'上漲' if ch >= 0 else '下跌'} {abs(ch):.1f}%。")
    if st.get("median"):
        disc = pct(st["median"], list_mid)
        sig("info", "開價 vs 實際成交",
            f"開價 {proj_cfg['list_price_low']}–{proj_cfg['list_price_high']} 萬/坪，實登中位數 {st['median']:.1f} 萬/坪（與開價中值差 {disc:+.1f}%）。")
    if sold:
        ratio = sold / proj_cfg["residential_units"] * 100
        sig("good" if ratio >= 60 else ("info" if ratio >= 30 else "warn"), "銷售進度（依實登推估）",
            f"實登有效成交 {sold} 戶 / 住家 {proj_cfg['residential_units']} 戶 ≈ {ratio:.0f}%。最近一筆登錄成交日 {_fmt(last_date)}"
            + (f"（{days_since} 天前）" if days_since is not None else "") + "。實登有申報時間差，實際去化可能更高。")
    sig("good" if n_cancel == 0 else ("warn" if n_cancel <= 2 else "bad"), "解約紀錄",
        f"實登揭露的解約筆數：{n_cancel} 筆。" + ("目前無解約紀錄。" if n_cancel == 0 else "請留意是否集中於特定期間或樓層。"))
    if ref_price and ng_kpi["presale"]["m12"]:
        gap = pct(ref_price, ng_kpi["presale"]["m12"])
        sig("info", "與南港預售行情比較",
            f"本案參考價 {ref_price:.1f} 萬/坪，南港近 12 月預售中位數 {ng_kpi['presale']['m12']:.1f} 萬/坪（本案 {gap:+.1f}%）。"
            "南港車站/經貿區新案拉高全區均價，中研院生活圈本來就較低，宜同時參考周邊行情。")
    if ref_price and near_kpi["used"]["m12"]:
        prem = pct(ref_price, near_kpi["used"]["m12"])
        sig("warn" if prem and prem > 45 else "info", "與周邊中古屋價差（交屋風險指標）",
            f"中研院周邊近 12 月中古/成屋中位數 {near_kpi['used']['m12']:.1f} 萬/坪，本案溢價 {prem:+.1f}%。"
            "預售與中古價差越大，交屋時銀行鑑價不足、需補自備款的風險越高。")
    if rate_now is not None:
        d = rate_now - rate_prev
        sig("warn" if d > 0.05 else ("good" if d < -0.05 else "info"), "房貸利率",
            f"五大銀行新承做房貸利率 {rate_now:.3f}%（一年前 {rate_prev:.3f}%，{d:+.3f} 個百分點）。")
    pols = sorted(cfg.get("policies", []), key=lambda p: p["date"])
    if pols:
        p = pols[-1]
        sig("info", f"最新政策：{p['title']}", f"{p['date']}　{p['detail']}")

    project = {
        "info": proj_cfg, "stats": st, "ref_price": ref_price, "sold": sold,
        "cancel": n_cancel, "sold_ratio": r1(sold / proj_cfg["residential_units"] * 100) if sold else 0,
        "records": [_rec(r) for r in mine],
        "by_floor": [{"floor": f, "median": r1(median(v)), "n": len(v)} for f, v in sorted(by_floor.items())],
        "by_rooms": [{"rooms": k, "n": len(v), "unit": r1(median([float(r["unit"]) for r in v])),
                      "area": r1(median([float(r["area"]) for r in v])),
                      "price": r1(median([float(r["price"]) for r in v]))} for k, v in sorted(by_rooms.items())],
        "by_month": [{"month": m, "median": r1(median(v)), "n": len(v)} for m, v in sorted(by_month.items())],
        "compare": {"nangang_presale_12m": ng_kpi["presale"]["m12"], "nangang_used_12m": ng_kpi["used"]["m12"],
                    "near_presale_12m": near_kpi["presale"]["m12"], "near_new_12m": near_kpi["new"]["m12"],
                    "near_used_12m": near_kpi["used"]["m12"], "list_mid": list_mid},
        "signals": signals, "last_date": last_date,
    }

    # latest data coverage
    presale_dates = [r["date"] for r in tp if r["kind"] == "b"]
    coverage = {"latest_presale_trade": _fmt(max(presale_dates)) if presale_dates else None,
                "current_build": lvr_state.get("current_build", ""),
                "latest_season": lvr_state.get("latest_season"),
                "sources": len(lvr_state.get("sources", {}))}

    return {"national": national, "districts": {"rows": districts, "window": [last12[0], last12[-1]]},
            "nangang": nangang, "project": project, "coverage": coverage,
            "_ng_serials": {s: r["cancel"] for s, r in taipei.items() if r["dist"] == focus_dist and r["kind"] == "b"},
            "_ng_lookup": {s: {**_rec(r), "serial": s, "src": r["src"]}
                           for s, r in taipei.items() if r["dist"] == focus_dist and r["kind"] == "b"}}


def _fmt(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}" if d else None
