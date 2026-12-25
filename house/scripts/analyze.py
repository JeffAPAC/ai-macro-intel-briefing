"""Turn compact 實價登錄 + Taipei extras + CBC loans + MOI permits into dashboard JSON."""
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


def _clean_elevator(r, note: str = "") -> bool:
    """樂居/永慶純住宅大樓淨化口徑：排除一樓、透天、公寓、套房、特殊交易、露台戶與解約。"""
    if not _valid(r):
        return False
    if r["btype"] not in ("大樓", "華廈"):
        return False
    fl = cn_floor(r["floor"])
    if fl == 1:
        return False
    if "露台" in note or "毛胚" in note:
        return False
    return True


def _note_tags(note: str) -> list[str]:
    if not note:
        return []
    tags = []
    if "露台" in note:
        tags.append("露台戶")
    if "家電" in note:
        tags.append("含家電")
    if "裝潢" in note or "裝修" in note:
        tags.append("含裝潢")
    if "毛胚" in note:
        tags.append("毛胚")
    if "優惠" in note or "折讓" in note:
        tags.append("含折讓")
    return tags


def _parse_wing(unitno: str) -> str:
    if not unitno:
        return "?"
    m = re.match(r"([A-Za-z0-9]+)\s*棟", unitno)
    if m:
        return m.group(1).upper()
    m2 = re.match(r"([A-Za-z])[-_]", unitno)
    return m2.group(1).upper() if m2 else "?"


def _stats(rows, key="unit"):
    v = [float(r[key]) for r in rows]
    if not v:
        return {"n": 0}
    return {"n": len(v), "median": r1(median(v)), "p25": r1(quantile(v, .25)),
            "p75": r1(quantile(v, .75)), "min": r1(min(v)), "max": r1(max(v)),
            "mean": r1(sum(v) / len(v))}


def _date(s):
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def _clamp(v, lo=0.0, hi=100.0):
    return max(lo, min(hi, v))


def _lin(val, lo_val, hi_val):
    """Linearly map [lo_val, hi_val] -> [0, 100], clamped."""
    if val is None or hi_val == lo_val:
        return 50.0
    return _clamp((val - lo_val) / (hi_val - lo_val) * 100.0)


def _lamp(score: float) -> dict:
    if score <= 30:
        return {"label": "冷卻", "lamp": "blue", "desc": "買氣明顯降溫、融資偏緊，議價與觀望氣氛濃"}
    if score <= 45:
        return {"label": "偏冷", "lamp": "yellow-blue", "desc": "量能偏弱或資金收縮，價格趨於盤整"}
    if score <= 60:
        return {"label": "盤整", "lamp": "green", "desc": "價量與資金相對均衡，屬穩健整理格局"}
    if score <= 75:
        return {"label": "偏熱", "lamp": "yellow-red", "desc": "需求與價格動能偏強，留意追價風險"}
    return {"label": "過熱", "lamp": "red", "desc": "價量與融資皆處高檔，政策干預風險高"}


def _fmt(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}" if d else None


def _rec(r, name_fixes=None, notes_map=None):
    proj = (name_fixes or {}).get(r["project"], r["project"])
    note = (notes_map or {}).get(r["serial"], "")
    return {
        "date": f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:]}",
        "project": proj, "unitno": r["unitno"], "wing": _parse_wing(r["unitno"]),
        "floor": cn_floor(r["floor"]), "tfloor": r["tfloor"],
        "area": float(r["area"]), "rooms": r["rooms"],
        "price": float(r["price"]), "park": float(r["park"]), "unit": float(r["unit"]),
        "cancel": r["cancel"], "special": int(r["special"]), "btype": r["btype"],
        "addr": r["addr"], "kind": classify(r), "age": r["age"],
        "note": note, "tags": _note_tags(note),
    }


def _zone(addr: str, proj: str, zones_cfg: dict) -> str:
    for text in (addr or "", proj or ""):
        for z in ("core", "outer", "mid"):
            kws = zones_cfg.get(z, {}).get("keywords", [])
            if any(k and k in text for k in kws):
                return z
    return "unknown"


# ------------------------------------------------------------------ main entry
def analyze(records_iter, cfg: dict, lvr_state: dict, rates: dict | None,
            loans: dict | None = None, permits: dict | None = None,
            extras: dict | None = None) -> dict:
    today = today_tw()
    start_month = "2021-07"
    end_month = ym(today)
    months = month_range(start_month, end_month)
    focus_city = cfg["focus_city"]
    focus_dist = cfg["focus_district"]
    proj_cfg = cfg["my_project"]
    aliases = set(proj_cfg["aliases"])
    near_kw = cfg["nearby_keywords"]
    zones_cfg = cfg.get("nangang_zones", {})
    border_kw = cfg.get("border_xizhi_keywords", [])
    name_fixes = cfg.get("name_fixes", {})
    notes_map = (extras or {}).get("notes", {})
    indoor_map = (extras or {}).get("indoor", {})
    rentals_all = (extras or {}).get("rentals", [])

    # ---- pass 1: dedupe (later sources override earlier) ----
    slim = {}      # serial -> (city, cls, ym, unit, valid)  for national stats
    taipei = {}    # serial -> full row (focus city only)
    border_xz = {} # serial -> full row (New Taipei Xizhi-Hengke presales adjacent to 中研院)
    for r in records_iter:
        if r["project"] in name_fixes:
            r["project"] = name_fixes[r["project"]]
        s = r["serial"] or f"{r['src']}-{r['date']}-{r['addr']}-{r['price']}"
        m = f"{r['date'][:4]}-{r['date'][4:6]}"
        slim[s] = (r["city"], classify(r), m, float(r["unit"]), _valid(r))
        if r["city"] == focus_city:
            taipei[s] = r
        elif r["city"] == "f" and r["dist"] == "汐止區" and r["kind"] == "b" and border_kw:
            if any(k in (r["addr"] or "") for k in border_kw):
                border_xz[s] = r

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
    national["incomplete_from"] = add_months(end_month, -1)

    # city league table: last 12 complete months vs previous 12
    last12 = month_range(add_months(end_month, -13), add_months(end_month, -2))
    prev12 = month_range(add_months(end_month, -25), add_months(end_month, -14))
    league = []
    for code, name in [("ALL", "全國")] + list(CITY.items()):
        row = {"city": name}
        for cls in ("presale", "new", "used"):
            a = [x for m in last12 for x in buckets.get((code, cls, m), [])]
            b = [x for m in prev12 for x in buckets.get((code, cls, m), [])]
            row[cls] = {"median": r1(median(a)), "n": len(a), "yoy": pct(median(a), median(b)),
                        "n_yoy": pct(len(a), len(b))}
        if row["used"]["n"] or row["presale"]["n"]:
            league.append(row)
    national["league"] = league
    national["league_window"] = [last12[0], last12[-1]]
    del buckets

    # ---- Taipei districts (with price & volume YoY for 4-quadrant chart) ----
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
            row[cls] = {"median": r1(median(a)), "n": len(a),
                        "yoy": pct(median(a), median(b)), "n_yoy": pct(len(a), len(b))}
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
    z_label = {k: v["label"] for k, v in zones_cfg.items()}
    z_label["unknown"] = "未分類"
    ng_by_zone = defaultdict(list)
    for r in ng:
        z = _zone(r["addr"], r["project"], zones_cfg)
        r["_zone"] = z
        ng_by_zone[z].append(r)

    def mseries(rows, cls="presale"):
        by_m = defaultdict(list)
        for r in rows:
            if classify(r) == cls and _valid(r):
                by_m[f"{r['date'][:4]}-{r['date'][4:6]}"].append(float(r["unit"]))
        return {"median": [r1(median(by_m.get(m, []))) if by_m.get(m) else None for m in months],
                "count": [len(by_m.get(m, [])) for m in months]}

    # projects table (presale, last 36 months; keep 60 months for outer peers so 中研首席 2024 is included)
    cutoff36 = (today - dt.timedelta(days=365 * 3)).strftime("%Y%m%d")
    cutoff60 = (today - dt.timedelta(days=365 * 5)).strftime("%Y%m%d")
    d90 = (today - dt.timedelta(days=90)).strftime("%Y%m%d")

    def summarize_projects(rows_src, cutoff, default_zone=None, default_zlabel=None):
        p_map = defaultdict(list)
        for r in rows_src:
            if r["kind"] == "b" and r["date"] >= cutoff and r["project"]:
                p_map[r["project"]].append(r)
        out = []
        for name, rows in p_map.items():
            valid = [r for r in rows if _valid(r)]
            if not valid:
                continue
            rows_sorted = sorted(valid, key=lambda r: r["date"])
            half = len(rows_sorted) // 2
            early = median([float(r["unit"]) for r in rows_sorted[:half]]) if half >= 2 else None
            late = median([float(r["unit"]) for r in rows_sorted[half:]]) if half >= 2 else None
            addr = Counter(r["addr"] for r in rows).most_common(1)[0][0]
            z = default_zone or _zone(addr, name, zones_cfg)
            out.append({
                "name": name, "addr": addr, "zone": z,
                "zone_label": default_zlabel or z_label.get(z, "其他"),
                "n": len(valid), "cancel": sum(1 for r in rows if r["cancel"]),
                "n90": sum(1 for r in valid if r["date"] >= d90),
                "median": r1(median([float(r["unit"]) for r in valid])),
                "min": r1(min((float(r["unit"]) for r in valid), default=None)),
                "max": r1(max((float(r["unit"]) for r in valid), default=None)),
                "area": r1(median([float(r["area"]) for r in valid])),
                "price": r1(median([float(r["price"]) for r in valid])),
                "first": min(r["date"] for r in rows), "last": max(r["date"] for r in rows),
                "trend": pct(late, early),
                "near": any(k in addr for k in near_kw),
                "mine": name in aliases,
            })
        out.sort(key=lambda p: p["last"], reverse=True)
        return out

    projects = summarize_projects(ng, cutoff36)
    outer_ng_projects = summarize_projects(ng_by_zone["outer"], cutoff60, "outer", z_label.get("outer", "南港外圍"))
    border_projects = summarize_projects(list(border_xz.values()), cutoff36, "border", "跨溪新北・橫科")

    ng_recent = sorted((r for r in ng if r["kind"] == "b"), key=lambda r: r["date"], reverse=True)[:250]
    ng_cancels = sorted((r for r in ng if r["cancel"]), key=lambda r: r["date"], reverse=True)[:100]

    def win_median(rows, cls, months_back, clean=False):
        lo = (today - dt.timedelta(days=30 * months_back)).strftime("%Y%m%d")
        v = [float(r["unit"]) for r in rows
             if classify(r) == cls and r["date"] >= lo
             and (_clean_elevator(r, notes_map.get(r["serial"], "")) if clean else _valid(r))]
        return r1(median(v)), len(v)

    ng_kpi = {}
    for cls in ("presale", "new", "used"):
        m6, n6 = win_median(ng, cls, 6)
        m12, n12 = win_median(ng, cls, 12)
        cm12, cn12 = win_median(ng, cls, 12, clean=True)
        ng_kpi[cls] = {"m6": m6, "n6": n6, "m12": m12, "n12": n12, "clean_m12": cm12, "clean_n12": cn12}
    lo24 = (today - dt.timedelta(days=730)).strftime("%Y%m%d")
    lo12 = (today - dt.timedelta(days=365)).strftime("%Y%m%d")
    for cls in ("presale", "used"):
        prev = [float(r["unit"]) for r in ng if classify(r) == cls and _valid(r) and lo24 <= r["date"] < lo12]
        ng_kpi[cls]["yoy"] = pct(ng_kpi[cls]["m12"], median(prev))
        ng_kpi[cls]["n_yoy"] = pct(ng_kpi[cls]["n12"], len(prev))
    near_kpi = {}
    for cls in ("presale", "new", "used"):
        m12, n12 = win_median(near, cls, 12)
        cm12, cn12 = win_median(near, cls, 12, clean=True)
        near_kpi[cls] = {"m12": m12, "n12": n12, "clean_m12": cm12, "clean_n12": cn12}

    # Per-zone KPIs & trends (outer / mid / core)
    zones_data = {}
    for zk in ("outer", "mid", "core"):
        zrows = ng_by_zone[zk]
        zkpi = {}
        for cls in ("presale", "new", "used"):
            m12, n12 = win_median(zrows, cls, 12)
            cm12, cn12 = win_median(zrows, cls, 12, clean=True)
            prev = [float(r["unit"]) for r in zrows if classify(r) == cls and _valid(r) and lo24 <= r["date"] < lo12]
            zkpi[cls] = {"m12": m12, "n12": n12, "clean_m12": cm12, "clean_n12": cn12,
                         "yoy": pct(m12, median(prev)), "n_yoy": pct(n12, len(prev))}
        zones_data[zk] = {
            "label": zones_cfg.get(zk, {}).get("label", zk),
            "sub": zones_cfg.get(zk, {}).get("sub", ""),
            "kpi": zkpi,
            "quarterly": qseries(zrows),
            "monthly_presale": mseries(zrows, "presale"),
            "cancel_12m": sum(1 for r in zrows if r["kind"] == "b" and r["cancel"] and r["date"] >= lo12),
        }
    border_m12, border_n12 = win_median(list(border_xz.values()), "presale", 12)
    _, unknown_presale_n12 = win_median(ng_by_zone["unknown"], "presale", 12)

    # ---- Indoor real-ping & actual public ratio (for Taipei resale with main_area) ----
    def indoor_stats(rows, cls):
        real_units, pub_ratios = [], []
        for r in rows:
            if classify(r) != cls or not _clean_elevator(r):
                continue
            if r["date"] < lo24:
                continue
            ind = indoor_map.get(r["serial"])
            if not ind:
                continue
            main_p, sub_p = ind
            indoor_p = main_p + sub_p
            area_p = float(r["area"])
            if indoor_p <= 5 or area_p <= indoor_p or indoor_p / area_p < 0.45:
                continue
            house_price = float(r["price"]) - float(r["park"])
            if house_price <= 0:
                continue
            ru = house_price / indoor_p
            if 20 <= ru <= 400:
                real_units.append(ru)
                pub_ratios.append((1 - indoor_p / area_p) * 100)
        return {"real_unit": r1(median(real_units)), "pub_ratio": r1(median(pub_ratios)), "n": len(real_units)}

    ng_indoor = {
        "nangang_new": indoor_stats(ng, "new"),
        "nangang_used": indoor_stats(ng, "used"),
        "near_new": indoor_stats(near, "new"),
        "near_used": indoor_stats(near, "used"),
    }

    # ---- Rental market & gross yield (from a_lvr_land_c.csv) ----
    lo24_r = (today - dt.timedelta(days=730)).strftime("%Y%m%d")
    r_tp = [x for x in rentals_all if x["date"] >= lo24_r]
    r_ng = [x for x in r_tp if x["dist"] == focus_dist]
    r_ng_elev = [x for x in r_ng if x["btype"] in ("大樓", "華廈")]
    r_near = [x for x in r_ng if any(k in (x.get("addr") or "") for k in near_kw)]
    r_near_elev = [x for x in r_near if x["btype"] in ("大樓", "華廈")]
    r_ng_23 = [x for x in r_ng_elev if str(x.get("rooms", "")) in ("2", "3")]

    def _yield(rent_ping, price_wan):
        if not rent_ping or not price_wan:
            return None
        return round((rent_ping * 12) / (price_wan * 10000) * 100, 2)

    rent_ng_ping = r1(median([x["unit_rent"] for x in r_ng_elev])) or r1(median([x["unit_rent"] for x in r_ng]))
    rent_near_ping = r1(median([x["unit_rent"] for x in r_near_elev])) if len(r_near_elev) >= 5 else (
        r1(median([x["unit_rent"] for x in r_near])) if len(r_near) >= 5 else rent_ng_ping)
    rent_tp_ping = r1(median([x["unit_rent"] for x in r_tp if x["btype"] in ("大樓", "華廈")]))

    # ---- my project ----
    mine = sorted((r for r in tp if r["kind"] == "b" and (r["project"] in aliases)),
                  key=lambda r: r["date"])
    mine_recs = [_rec(r, name_fixes, notes_map) for r in mine]
    valid = [r for r in mine if _valid(r)]
    valid_clean = [r for r in mine if _clean_elevator(r, notes_map.get(r["serial"], ""))]
    units = [float(r["unit"]) for r in valid]
    st = _stats(valid)
    st_clean = _stats(valid_clean)
    list_mid = (proj_cfg["list_price_low"] + proj_cfg["list_price_high"]) / 2
    pub_ratio = proj_cfg.get("public_ratio_num", 0.37)

    by_floor = defaultdict(list)
    by_rooms = defaultdict(list)
    by_month = defaultdict(list)
    for r in valid:
        f = cn_floor(r["floor"])
        if f:
            by_floor[f].append(float(r["unit"]))
        by_rooms[r["rooms"] or "?"].append(r)
        by_month[f"{r['date'][:4]}-{r['date'][4:6]}"].append(float(r["unit"]))

    # 2D building matrix (wings x floors) like 591 / 樂居 銷控表
    wings = sorted({x["wing"] for x in mine_recs if x["wing"] != "?"})
    max_fl = max((x["floor"] for x in mine_recs if x["floor"]), default=10)
    min_fl = min((x["floor"] for x in mine_recs if x["floor"]), default=2)
    floors_desc = list(range(max(max_fl, 10), min(min_fl, 2) - 1, -1))
    cells = {}
    for x in mine_recs:
        if x["wing"] != "?" and x["floor"]:
            k = f"{x['wing']}-{x['floor']}"
            # if multiple records on same wing+floor (e.g. cancelled then resold), prefer valid/latest
            if k not in cells or (cells[k]["cancel"] and not x["cancel"]) or x["date"] >= cells[k]["date"]:
                cells[k] = x
    matrix = {"wings": wings, "floors": floors_desc, "cells": cells}

    first5 = median(units[:5]) if len(units) >= 6 else None
    last5 = median(units[-5:]) if len(units) >= 6 else None
    recent12 = [float(r["unit"]) for r in valid if r["date"] >= lo12]
    ref_price = r1(median(recent12)) if len(recent12) >= 3 else st.get("median")
    ref_clean = r1(median([float(r["unit"]) for r in valid_clean if r["date"] >= lo12])) or st_clean.get("median") or ref_price
    real_ping_unit = r1(ref_price / (1 - pub_ratio)) if ref_price else None
    sold = len(valid)
    n_cancel = sum(1 for r in mine if r["cancel"])
    last_date = mine[-1]["date"] if mine else None
    days_since = (today - _date(last_date)).days if last_date else None

    # Rental metrics tying into Nangang & 中研硯
    rental_summary = {
        "n_taipei": len(r_tp), "n_nangang": len(r_ng), "n_nangang_elev": len(r_ng_elev), "n_near": len(r_near_elev) if len(r_near_elev) >= 5 else len(r_near),
        "taipei_ping": rent_tp_ping,
        "nangang_ping": rent_ng_ping,
        "near_ping": rent_near_ping,
        "nangang_23_monthly": int(median([x["rent"] for x in r_ng_23])) if r_ng_23 else None,
        "yield_ng_used": _yield(rent_ng_ping, ng_kpi["used"]["clean_m12"] or ng_kpi["used"]["m12"]),
        "yield_ng_presale": _yield(rent_ng_ping, ng_kpi["presale"]["m12"]),
        "yield_near_used": _yield(rent_near_ping, near_kpi["used"]["clean_m12"] or near_kpi["used"]["m12"]),
        "yield_project": _yield(rent_near_ping, ref_price),
        "price_to_rent_project": r1(100 / _yield(rent_near_ping, ref_price)) if _yield(rent_near_ping, ref_price) else None,
    }

    # ---- Latest macro figures (rates, loans, permits) ----
    rate_now = rate_prev = None
    if rates and rates.get("rate"):
        rr = [x for x in rates["rate"] if x is not None]
        if len(rr) >= 13:
            rate_now, rate_prev = rr[-1], rr[-13]
    loan_h_yoy = loan_c_yoy = loan_month = None
    if loans and loans.get("months"):
        loan_month = loans["months"][-1]
        loan_h_yoy = next((x for x in reversed(loans["housing_yoy"]) if x is not None), None)
        loan_c_yoy = next((x for x in reversed(loans["construction_yoy"]) if x is not None), None)

    # ---- Market Thermometer (仿住展風向球 + 景氣燈號) ----
    ng_dist_row = next((d for d in districts if d["dist"] == focus_dist), None)
    all_row = next((x for x in league if x["city"] == "全國"), None)

    ng_presale_12_total = ng_kpi["presale"]["n12"]
    ng_cancel_12 = sum(1 for r in ng if r["kind"] == "b" and r["cancel"] and r["date"] >= lo12)
    ng_cancel_rate = round(ng_cancel_12 / max(1, ng_presale_12_total + ng_cancel_12) * 100, 1)

    def build_thermo(items):
        total_w = sum(w for _, w, _, _ in items)
        score = round(sum(sc * w for _, w, sc, _ in items) / total_w)
        meta = _lamp(score)
        return {
            "score": score, **meta,
            "factors": [{"name": n, "weight": w, "score": round(sc), "val": v} for n, w, sc, v in items],
        }

    ng_p_yoy = ng_dist_row["presale"]["yoy"] if ng_dist_row else ng_kpi["presale"]["yoy"]
    ng_v_yoy = ng_dist_row["presale"]["n_yoy"] if ng_dist_row else ng_kpi["presale"]["n_yoy"]
    proj_trend = pct(last5, first5) if (first5 and last5) else 0
    thermo_ng = build_thermo([
        ("南港預售交易量年增", 20, _lin(ng_v_yoy, -40, 40), f"{ng_v_yoy:+.1f}%" if ng_v_yoy is not None else "—"),
        ("南港預售單價年增", 20, _lin(ng_p_yoy, -10, 15), f"{ng_p_yoy:+.1f}%" if ng_p_yoy is not None else "—"),
        ("中研硯後期價勢", 15, _lin(proj_trend, -10, 10), f"{proj_trend:+.1f}%" if proj_trend is not None else "—"),
        ("央行建築貸款年增", 15, _lin(loan_c_yoy, -5, 10), f"{loan_c_yoy:+.2f}%" if loan_c_yoy is not None else "—"),
        ("房貸利率資金成本", 15, _lin(2.8 - (rate_now or 2.3), 0, 1.3), f"{rate_now:.3f}%" if rate_now is not None else "—"),
    ])

    nat_p_yoy = all_row["presale"]["yoy"] if all_row else None
    nat_v_yoy = all_row["presale"]["n_yoy"] if all_row else None
    nat_uv_yoy = all_row["used"]["n_yoy"] if all_row else None
    thermo_nat = build_thermo([
        ("全國預售交易量年增", 20, _lin(nat_v_yoy, -45, 35), f"{nat_v_yoy:+.1f}%" if nat_v_yoy is not None else "—"),
        ("全國預售單價年增", 20, _lin(nat_p_yoy, -8, 15), f"{nat_p_yoy:+.1f}%" if nat_p_yoy is not None else "—"),
        ("全國中古交易量年增", 15, _lin(nat_uv_yoy, -35, 25), f"{nat_uv_yoy:+.1f}%" if nat_uv_yoy is not None else "—"),
        ("購置住宅貸款年增", 15, _lin(loan_h_yoy, 2, 12), f"{loan_h_yoy:+.2f}%" if loan_h_yoy is not None else "—"),
        ("建築貸款(土建融)年增", 15, _lin(loan_c_yoy, -5, 10), f"{loan_c_yoy:+.2f}%" if loan_c_yoy is not None else "—"),
        ("房貸利率資金成本", 15, _lin(2.8 - (rate_now or 2.3), 0, 1.3), f"{rate_now:.3f}%" if rate_now is not None else "—"),
    ])

    # ---- Health check signals for 中研硯 ----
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
            f"開價 {proj_cfg['list_price_low']}–{proj_cfg['list_price_high']} 萬/坪，實登中位數 {st['median']:.1f} 萬/坪（與開價中值差 {disc:+.1f}%）；純住宅淨化中位數 {ref_clean:.1f} 萬/坪。")
    if real_ping_unit and ng_indoor["near_used"]["real_unit"]:
        rp_gap = pct(real_ping_unit, ng_indoor["near_used"]["real_unit"])
        sig("warn" if rp_gap and rp_gap > 50 else "info", "室內實坪單價對照（扣公設）",
            f"中研硯公設比 {int(pub_ratio*100)}%，參考實坪單價約 {real_ping_unit:.1f} 萬/實坪；中研院周邊中古大樓平均公設約 {ng_indoor['near_used']['pub_ratio']}%、實坪單價 {ng_indoor['near_used']['real_unit']:.1f} 萬/實坪（溢價 {rp_gap:+.1f}%）。")
    if sold:
        ratio = sold / proj_cfg["residential_units"] * 100
        sig("good" if ratio >= 60 else ("info" if ratio >= 30 else "warn"), "銷售進度（依實登推估）",
            f"實登有效成交 {sold} 戶 / 住家 {proj_cfg['residential_units']} 戶 ≈ {ratio:.0f}%。最近一筆登錄成交日 {_fmt(last_date)}"
            + (f"（{days_since} 天前）" if days_since is not None else "") + "。實登有申報時間差，實際去化可能更高。")
    # 季檔是下載當時的快照，之後才發生的解約不會補進來，因此 0 筆不能當成好消息。
    sig("info" if n_cancel == 0 else ("warn" if n_cancel <= 2 else "bad"), "解約紀錄",
        f"開放資料目前揭露 {n_cancel} 筆解約。" + ("季檔是發布當時的快照，之後的解約不一定會補登，0 筆不代表沒有人解約，請至內政部實價登錄網站逐戶查證。"
                                          if n_cancel == 0 else "實際可能更多，請留意是否集中於特定期間或樓層。"))
    outer_m12 = zones_data["outer"]["kpi"]["presale"]["m12"]
    mid_m12 = zones_data["mid"]["kpi"]["presale"]["m12"]
    core_m12 = zones_data["core"]["kpi"]["presale"]["m12"]
    if ref_price and outer_m12:
        gap_o = pct(ref_price, outer_m12)
        gap_c = pct(ref_price, core_m12) if core_m12 else None
        sig("good" if gap_o is not None and -12 <= gap_o <= 8 else "info", "同級對標：南港外圍預售行情",
            f"本案參考價 {ref_price:.1f} 萬/坪，南港外圍（中研・舊莊・成福・中南）近 12 月預售中位數 {outer_m12:.1f} 萬/坪（差 {gap_o:+.1f}%）。"
            + (f"南港車站／經貿核心區均價 {core_m12:.1f} 萬/坪（本案低 {abs(gap_c):.1f}%），屬不同產品層級。" if core_m12 and gap_c is not None else ""))
    if ref_price and border_m12:
        gap_b = pct(ref_price, border_m12)
        sig("info", "跨溪對照：新北汐止橫科預售",
            f"一橋之隔的新北汐止橫科預售近 12 月中位數 {border_m12:.1f} 萬/坪（{border_n12} 筆），本案台北市門牌溢價 {gap_b:+.1f}%（約 +{ref_price - border_m12:.1f} 萬/坪）。")
    if rental_summary["yield_project"]:
        sig("info", "租金支撐與投報率",
            f"中研院周邊大樓租金中位約 {rent_near_ping:.0f} 元/坪/月，推估中研硯毛租金投報率約 {rental_summary['yield_project']:.2f}%（房價租金比 {rental_summary['price_to_rent_project']:.0f} 年）。")
    if loan_c_yoy is not None:
        sig("warn" if loan_c_yoy < 0 else "info", "建商推案與土建融水位",
            f"央行 {loan_month} 建築貸款餘額年增率 {loan_c_yoy:+.2f}%、購置住宅貸款餘額年增率 {loan_h_yoy:+.2f}%。"
            + ("土建融轉負代表建商縮手推案、銀行控管不動產放款。" if loan_c_yoy < 0 else "土建融維持正成長。"))
    if rate_now is not None:
        d = rate_now - rate_prev
        sig("warn" if d > 0.05 else ("good" if d < -0.05 else "info"), "房貸利率",
            f"五大銀行新承做房貸利率 {rate_now:.3f}%（一年前 {rate_prev:.3f}%，{d:+.3f} 個百分點）。")
    pols = sorted(cfg.get("policies", []), key=lambda p: p["date"])
    if pols:
        p = pols[-1]
        sig("info", f"最新政策：{p['title']}", f"{p['date']}　{p['detail']}")

    outer_peers = []
    for p in outer_ng_projects + border_projects:
        outer_peers.append({**p, "vs_mine": pct(p["median"], ref_price) if (ref_price and p.get("median")) else None})

    def _rec_z(r):
        rec = _rec(r, name_fixes, notes_map)
        z = r.get("_zone") or _zone(r["addr"], r["project"], zones_cfg)
        rec["zone"] = z
        rec["zone_label"] = z_label.get(z, "其他")
        return rec

    nangang = {
        "months": months, "monthly": ng_monthly, "quarters": quarters,
        "quarterly": qseries(ng), "near_quarterly": qseries(near),
        "kpi": ng_kpi, "near_kpi": near_kpi, "indoor": ng_indoor,
        "zones": zones_data,
        "zone_coverage": {
            "presale_n12": ng_kpi["presale"]["n12"],
            "unknown_presale_n12": unknown_presale_n12,
        },
        "zone_gaps": {
            "outer_vs_core": pct(outer_m12, core_m12),
            "outer_vs_mid": pct(outer_m12, mid_m12),
            "mid_vs_core": pct(mid_m12, core_m12),
            "border_presale_12m": border_m12,
            "border_presale_n12": border_n12,
        },
        "outer_peers": outer_peers,
        "rental": rental_summary, "projects": projects,
        "recent": [_rec_z(r) for r in ng_recent],
        "cancels": [_rec_z(r) for r in ng_cancels],
        "premium_presale_vs_used": pct(ng_kpi["presale"]["m12"], ng_kpi["used"]["m12"]),
        "cancel_12m": ng_cancel_12, "cancel_rate_12m": ng_cancel_rate,
        "incomplete_from": national["incomplete_from"],
    }

    project = {
        "info": proj_cfg, "stats": st, "stats_clean": st_clean,
        "ref_price": ref_price, "ref_clean": ref_clean, "real_ping_unit": real_ping_unit,
        "sold": sold, "cancel": n_cancel,
        "sold_ratio": r1(sold / proj_cfg["residential_units"] * 100) if sold else 0,
        "records": mine_recs, "matrix": matrix, "outer_peers": outer_peers,
        "by_floor": [{"floor": f, "median": r1(median(v)), "n": len(v)} for f, v in sorted(by_floor.items())],
        "by_rooms": [{"rooms": k, "n": len(v), "unit": r1(median([float(r["unit"]) for r in v])),
                      "area": r1(median([float(r["area"]) for r in v])),
                      "price": r1(median([float(r["price"]) for r in v]))} for k, v in sorted(by_rooms.items())],
        "by_month": [{"month": m, "median": r1(median(v)), "n": len(v)} for m, v in sorted(by_month.items())],
        "compare": {
            "outer_presale_12m": outer_m12,
            "mid_presale_12m": mid_m12,
            "core_presale_12m": core_m12,
            "border_presale_12m": border_m12,
            "nangang_presale_12m": ng_kpi["presale"]["m12"],
            "nangang_used_12m": ng_kpi["used"]["m12"],
            "nangang_used_clean_12m": ng_kpi["used"]["clean_m12"],
            "near_presale_12m": near_kpi["presale"]["m12"],
            "near_new_12m": near_kpi["new"]["m12"],
            "near_used_12m": near_kpi["used"]["m12"],
            "near_used_clean_12m": near_kpi["used"]["clean_m12"],
            "list_mid": list_mid,
            "real_ping_project": real_ping_unit,
            "real_ping_near_new": ng_indoor["near_new"]["real_unit"],
            "real_ping_near_used": ng_indoor["near_used"]["real_unit"],
            "real_ping_ng_used": ng_indoor["nangang_used"]["real_unit"],
        },
        "rental": rental_summary,
        "signals": signals, "last_date": last_date,
    }

    presale_dates = [r["date"] for r in tp if r["kind"] == "b"]
    coverage = {"latest_presale_trade": _fmt(max(presale_dates)) if presale_dates else None,
                "current_build": lvr_state.get("current_build", ""),
                "latest_season": lvr_state.get("latest_season"),
                "sources": len(lvr_state.get("sources", {}))}

    return {
        "national": national,
        "districts": {"rows": districts, "window": [last12[0], last12[-1]]},
        "nangang": nangang,
        "project": project,
        "thermometer": {"nangang": thermo_ng, "national": thermo_nat},
        "coverage": coverage,
        "_ng_serials": {s: r["cancel"] for s, r in taipei.items() if r["dist"] == focus_dist and r["kind"] == "b"},
        "_ng_lookup": {s: {**_rec(r, name_fixes, notes_map), "serial": s, "src": r["src"]}
                       for s, r in taipei.items() if r["dist"] == focus_dist and r["kind"] == "b"},
    }


def nat_uv_yoy_ok(v):
    return v is not None
