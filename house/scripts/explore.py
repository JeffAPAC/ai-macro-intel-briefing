"""全台行政區／建案探索資料與「買房真相」分析，輸出 site/data/explore.json。

Collector 掛在 analyze 讀取原始檔的同一次迭代上，避免重讀 190 萬筆資料。
本模組的單價只採電梯大樓與華廈，排除特殊交易與已解約案件。
"""
from __future__ import annotations

import datetime as dt
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from analyze import _parse_wing, _valid, cn_floor
from common import add_months, median, month_range, pct, quantile, r1, today_tw, ym
from lvr import CITY

ZIP = json.loads((Path(__file__).parent / "tw_zip.json").read_text(encoding="utf-8"))
START = "20210701"
ELEVATOR = ("大樓", "華廈")
MIN_TOWN_N = 10        # 近 12 月至少幾筆才列入行政區資料
MIN_YOY_N = 15         # 兩期都要達到的筆數，才計算行政區年變動
MIN_PROJECT_N = 5
MIN_QUARTER_N = 5
LAB_CITIES = ["臺北市", "新北市", "桃園市", "新竹市", "臺中市", "臺南市", "高雄市"]


class Collector:
    def __init__(self, name_fixes: dict | None = None):
        self.fixes = name_fixes or {}
        self.rows: dict = {}

    def tap(self, records):
        for r in records:
            key = r["serial"] or f"{r['src']}-{r['date']}-{r['addr']}-{r['price']}"
            if r["date"] >= START and r["btype"] in ELEVATOR and _valid(r):
                self.rows[key] = {
                    "city": r["city"], "dist": r["dist"], "presale": r["kind"] == "b",
                    "date": r["date"], "age": int(r["age"]) if r["age"] not in ("", None) else None,
                    "area": float(r["area"]), "price": float(r["price"]), "unit": float(r["unit"]),
                    "rooms": r["rooms"], "floor": cn_floor(r["floor"]),
                    "wing": _parse_wing(r["unitno"]),
                    "project": self.fixes.get(r["project"], r["project"]),
                }
            else:
                self.rows.pop(key, None)  # 後來的來源可能把同一筆改為解約
            yield r


def _units(rows):
    return [r["unit"] for r in rows]


def _mean(v):
    return sum(v) / len(v)


def _yoy(a, b, floor=MIN_YOY_N):
    return pct(median(_units(a)), median(_units(b))) if len(a) >= floor and len(b) >= floor else None


def _totals(rows, rooms):
    """[筆數, 總價 P10, P25, P50, P75, P90, 坪數中位數]，供前端推算預算可負擔比例。"""
    v = [r for r in rows if (int(r["rooms"] or 0) >= 4 if rooms == "4" else r["rooms"] == rooms)]
    if len(v) < MIN_TOWN_N:
        return None
    p = [r["price"] for r in v]
    return [len(v), *(round(quantile(p, q)) for q in (.1, .25, .5, .75, .9)), r1(median([r["area"] for r in v]))]


def _project_yoy(cur, prev):
    """單一建案的年變動。逐棟比較後加權，避免臨路棟與後排棟的銷售順序造成假漲跌。"""
    a, b = defaultdict(list), defaultdict(list)
    for src, dst in ((cur, a), (prev, b)):
        for r in src:
            dst[r["wing"]].append(r["unit"])
    wings = [w for w in a if len(a[w]) >= 2 and len(b.get(w, [])) >= 2]
    if sum(len(a[w]) for w in wings) < MIN_PROJECT_N or sum(len(b[w]) for w in wings) < MIN_PROJECT_N:
        return None
    weight = {w: min(len(a[w]), len(b[w])) for w in wings}
    return r1(sum(weight[w] * (median(a[w]) / median(b[w]) - 1) for w in wings) / sum(weight.values()) * 100) + 0.0  # 避免 -0.0


def _same_project(cur, prev):
    """各建案年變動；排除建案組合改變造成的假漲跌。"""
    a, b = defaultdict(list), defaultdict(list)
    for src, dst in ((cur, a), (prev, b)):
        for r in src:
            dst[(r["city"], r["dist"], r["project"])].append(r)
    return [y for k in a if k in b and (y := _project_yoy(a[k], b[k])) is not None]


def _mix(cur, prev):
    """原始中位數、固定行政區權重、同建案，三種口徑的年變動。"""
    a, b = defaultdict(list), defaultdict(list)
    for src, dst in ((cur, a), (prev, b)):
        for r in src:
            dst[(r["city"], r["dist"])].append(r["unit"])
    num = den = 0.0
    for k in a:
        if len(a[k]) >= MIN_YOY_N and len(b.get(k, [])) >= MIN_YOY_N:
            w = len(a[k]) + len(b[k])
            num += w * (median(a[k]) / median(b[k]) - 1) * 100
            den += w
    same = _same_project(cur, prev)
    return {"raw": pct(median(_units(cur)), median(_units(prev))), "fixed": r1(num / den) if den else None,
            "same": r1(median(same)) + 0.0 if same else None, "n_same": len(same), "n": len(cur),
            "up": round(100 * sum(x > 0 for x in same) / len(same)) if same else None}


def _floor_lab(presale):
    """同建案、同坪數（視為同一垂直戶型）逐層比較，排除地段與格局差異。"""
    stacks = defaultdict(lambda: defaultdict(list))
    for r in presale:
        if r["floor"] and r["floor"] > 1:
            stacks[(r["city"], r["dist"], r["project"], round(r["area"], 1))][r["floor"]].append(r["unit"])
    rel, rel_city4, slopes, slope_city = defaultdict(list), defaultdict(list), [], defaultdict(list)
    for key, g in stacks.items():
        m = {f: _mean(v) for f, v in g.items()}
        for f in m:
            if f - 1 in m and f + 1 in m:
                x = (m[f] / ((m[f - 1] + m[f + 1]) / 2) - 1) * 100
                rel[f].append(x)
                if f == 4:
                    rel_city4[key[0]].append(x)
        fs = sorted(m)
        if len(fs) >= 4 and fs[-1] - fs[0] >= 5:
            mx, my = _mean(fs), _mean([math.log(m[f]) for f in fs])
            s = sum((f - mx) * (math.log(m[f]) - my) for f in fs) / sum((f - mx) ** 2 for f in fs) * 100
            slopes.append(s)
            slope_city[key[0]].append(s)
    if not rel[4] or not slopes:
        return None
    code = {v: k for k, v in CITY.items()}
    return {
        "relative": [{"f": f, "v": round(median(rel[f]), 2), "n": len(rel[f])} for f in range(3, 16) if len(rel[f]) >= 100],
        "four": {"v": round(median(rel[4]), 2), "n": len(rel[4]),
                 "cheaper": round(100 * sum(x < -.1 for x in rel[4]) / len(rel[4]))},
        "four_city": [{"city": c, "v": round(median(rel_city4[code[c]]), 2), "n": len(rel_city4[code[c]])}
                      for c in LAB_CITIES if len(rel_city4[code[c]]) >= 50],
        "slope": round(median(slopes), 2), "slope_n": len(slopes),
        "slope_city": [{"city": c, "v": round(median(slope_city[code[c]]), 2), "n": len(slope_city[code[c]])}
                       for c in LAB_CITIES if len(slope_city[code[c]]) >= 50],
    }


def _age_lab(resale, since):
    """各屋齡單價相對同行政區 5 年內新大樓（=100）。橫斷面比較，非同一棟追蹤。"""
    rows = [r for r in resale if r["age"] is not None and r["date"] >= since]
    young = defaultdict(list)
    for r in rows:
        if r["age"] <= 4:
            young[(r["city"], r["dist"])].append(r["unit"])
    base = {k: median(v) for k, v in young.items() if len(v) >= 20}
    g = defaultdict(list)
    for r in rows:
        k = (r["city"], r["dist"])
        if k in base:
            g[min(r["age"] // 5 * 5, 40)].append(r["unit"] / base[k] * 100)
    return [{"age": a, "v": r1(median(v)), "n": len(v)} for a, v in sorted(g.items()) if len(v) >= 100]


def _year_lab(presale):
    g = defaultdict(list)
    for r in presale:
        g[r["date"][:4]].append(r)
    return [{"y": y, "price": round(median([r["price"] for r in v])), "area": r1(median([r["area"] for r in v])),
             "unit": r1(median(_units(v))), "n": len(v)} for y, v in sorted(g.items())]


def build(rows: list, today: dt.date | None = None) -> dict:
    today = today or today_tw()
    end = ym(today)
    last12 = month_range(add_months(end, -13), add_months(end, -2))
    prev12 = month_range(add_months(end, -25), add_months(end, -14))
    quarters = []
    for m in month_range("2021-07", add_months(end, -2)):
        q = f"{m[:4]}Q{(int(m[5:]) - 1) // 3 + 1}"
        if q not in quarters:
            quarters.append(q)

    def window(rs, months):
        lo, hi = months[0].replace("-", ""), months[-1].replace("-", "")
        return [r for r in rs if lo <= r["date"][:6] <= hi]

    presale = [r for r in rows if r["presale"]]
    resale = [r for r in rows if not r["presale"]]
    latest = max(r["date"] for r in presale)
    latest_d = dt.date(int(latest[:4]), int(latest[4:6]), int(latest[6:]))
    d365 = (latest_d - dt.timedelta(days=364)).strftime("%Y%m%d")
    d90 = (latest_d - dt.timedelta(days=89)).strftime("%Y%m%d")
    pre_a, pre_b = window(presale, last12), window(presale, prev12)

    by_town = defaultdict(lambda: {"p": [], "u": [], "n": []})
    for r in rows:
        kind = "p" if r["presale"] else ("n" if r["age"] is not None and r["age"] <= 3 else "u")
        by_town[(r["city"], r["dist"])][kind].append(r)

    def quarterly(rs):
        g = defaultdict(list)
        for r in rs:
            g[f"{r['date'][:4]}Q{(int(r['date'][4:6]) - 1) // 3 + 1}"].append(r["unit"])
        return [r1(median(g[q])) if len(g.get(q, [])) >= MIN_QUARTER_N else None for q in quarters]

    towns, town_ids = [], {}
    for (code, dist), g in by_town.items():
        city = CITY[code]
        zid = ZIP.get(city, {}).get(dist)
        if not zid:
            continue
        entry = {"id": zid, "c": city, "d": dist}
        for k in "pun":
            a, b = window(g[k], last12), window(g[k], prev12)
            if len(a) < MIN_TOWN_N:
                entry[k] = None
                continue
            entry[k] = {"m": r1(median(_units(a))), "n": len(a), "y": _yoy(a, b),
                        "ny": pct(len(a), len(b)) if len(b) >= MIN_YOY_N else None}
            if k != "n":
                entry[k]["t"] = {rm: t for rm in "1234" if (t := _totals(a, rm))}
                entry[k]["q"] = quarterly(g[k])
        if not entry["p"] and not entry["u"]:
            continue
        same = _same_project(window(g["p"], last12), window(g["p"], prev12))
        entry["same"] = {"v": r1(median(same)) + 0.0, "n": len(same)} if len(same) >= 3 else None
        town_ids[(code, dist)] = zid
        towns.append(entry)
    towns.sort(key=lambda t: t["id"])

    groups = defaultdict(list)
    for r in presale:
        if (r["city"], r["dist"]) in town_ids:
            groups[(r["city"], r["dist"], r["project"])].append(r)
    projects = []
    for (code, dist, name), rs in groups.items():
        cur = [r for r in rs if r["date"] >= d365]
        if len(cur) < MIN_PROJECT_N:
            continue
        a, b = window(rs, last12), window(rs, prev12)
        projects.append({
            "s": name.replace("?", "□").replace("？", "□"), "t": town_ids[(code, dist)],
            "n": len(cur), "r": sum(r["date"] >= d90 for r in cur), "all": len(rs),
            "m": r1(median(_units(cur))), "lo": r1(quantile(_units(cur), .1)), "hi": r1(quantile(_units(cur), .9)),
            "p": round(median([r["price"] for r in cur])), "a": r1(median([r["area"] for r in cur])),
            "y": _project_yoy(a, b), "last": max(r["date"] for r in cur),
        })
    projects.sort(key=lambda p: (-p["n"], p["s"]))

    mix = {"national": _mix(pre_a, pre_b), "cities": []}
    code_of = {v: k for k, v in CITY.items()}
    for c in LAB_CITIES:
        k = code_of[c]
        mix["cities"].append({"city": c, **_mix([r for r in pre_a if r["city"] == k], [r for r in pre_b if r["city"] == k])})

    return {
        "window": [last12[0], last12[-1]], "latest": f"{latest_d:%Y-%m-%d}", "quarters": quarters,
        "towns": towns, "projects": projects,
        "lab": {"mix": mix, "floor": _floor_lab(presale),
                "age": _age_lab(resale, f"{add_months(end, -25).replace('-', '')}01"), "year": _year_lab(presale)},
        "count": {"rows": len(rows), "towns": len(towns), "projects": len(projects)},
    }
