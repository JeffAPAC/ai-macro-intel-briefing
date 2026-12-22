"""Download and compact 內政部實價登錄 open data.

Sources (all public, no auth):
  * Season files   https://plvr.land.moi.gov.tw/DownloadSeason?season=115S3&type=zip&fileName=lvr_landcsv.zip
  * 10-day batches https://plvr.land.moi.gov.tw/DownloadHistory?type=history&fileName=20261201
  * Current batch  https://plvr.land.moi.gov.tw/Download?type=zip&fileName=lvr_landcsv.zip

Each source is reduced to residential transactions only (買賣 a / 預售 b) and stored as
data/raw/<source>.csv.gz so the daily job only downloads what is new.
Additionally, for the focus city (臺北市) from 113S1 onward, we store compact extras
(presale notes like 露台戶/家電費, main building area for 室內實坪單價, and residential
rentals from a_lvr_land_c.csv for 租金投報率) in data/extra/<source>.json.gz.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile

from common import DATA, PING, RAW, UA, http_get, read_json, roc_to_date, today_tw, write_json

BASE = "https://plvr.land.moi.gov.tw"
csv.field_size_limit(10**8)
EXTRA_DIR = DATA / "extra"
EXTRA_DIR.mkdir(parents=True, exist_ok=True)
EXTRA_START_SEASON = "113S1"

CITY = {
    "a": "臺北市", "f": "新北市", "h": "桃園市", "b": "臺中市", "d": "臺南市", "e": "高雄市",
    "o": "新竹市", "j": "新竹縣", "c": "基隆市", "g": "宜蘭縣", "k": "苗栗縣", "n": "彰化縣",
    "m": "南投縣", "p": "雲林縣", "i": "嘉義市", "q": "嘉義縣", "t": "屏東縣", "u": "花蓮縣",
    "v": "臺東縣", "x": "澎湖縣", "w": "金門縣", "z": "連江縣",
}
RES_TYPES = {"住宅大樓": "大樓", "華廈": "華廈", "公寓": "公寓", "透天厝": "透天", "套房": "套房"}
SPECIAL_RE = re.compile(r"親友|特殊關係|債權債務|急買急賣|瑕疵|政府機關|法拍|拍賣|共有人|含增建|未登記建物|毛胚|受債權|地上權|典權")
FIELDS = ["serial", "city", "dist", "kind", "date", "btype", "age", "area", "price", "park", "unit",
          "rooms", "floor", "tfloor", "project", "unitno", "cancel", "special", "addr"]
STATE = DATA / "lvr_state.json"


# ---------------------------------------------------------------- parsing
def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _col(row, *names):
    for n in names:
        if n in row:
            return row[n]
    for k in row:
        for n in names:
            if k and n in k:
                return row[k]
    return ""


def parse_csv(text: str, city: str, kind: str):
    rdr = csv.DictReader(io.StringIO(text))
    for i, row in enumerate(rdr):
        if i == 0 and (row.get("鄉鎮市區", "") or "").startswith("The villages"):
            continue
        target = row.get("交易標的", "")
        if "建物" not in target:
            continue
        btype_raw = row.get("建物型態", "")
        btype = next((v for k, v in RES_TYPES.items() if btype_raw.startswith(k)), None)
        if not btype:
            continue
        d = roc_to_date(row.get("交易年月日", ""))
        if not d or d.year < 2012:
            continue
        total = _f(row.get("總價元"))
        if total <= 0:
            continue
        b_area = _f(row.get("建物移轉總面積平方公尺"))
        p_area = _f(_col(row, "車位移轉總面積平方公尺", "車位移轉總面積(平方公尺)"))
        p_price = _f(row.get("車位總價元"))
        area_m2 = b_area - p_area if b_area > p_area else b_area
        if area_m2 <= 3:
            continue
        unit_m2 = _f(row.get("單價元平方公尺"))
        if unit_m2 > 0:
            unit = unit_m2 * PING / 10000
        else:
            unit = (total - p_price) / (area_m2 / PING) / 10000
        if not (3 <= unit <= 600):
            continue
        age = ""
        built = roc_to_date((row.get("建築完成年月") or "").strip())
        if built and kind == "a":
            age = max(0, d.year - built.year)
        note = row.get("備註", "") or ""
        yield {
            "serial": row.get("編號", ""),
            "city": city,
            "dist": row.get("鄉鎮市區", ""),
            "kind": kind,
            "date": d.strftime("%Y%m%d"),
            "btype": btype,
            "age": age,
            "area": round(area_m2 / PING, 2),
            "price": round(total / 10000, 1),
            "park": round(p_price / 10000, 1),
            "unit": round(unit, 2),
            "rooms": row.get("建物現況格局-房", ""),
            "floor": row.get("移轉層次", ""),
            "tfloor": row.get("總樓層數", ""),
            "project": (row.get("建案名稱", "") or "").strip() if kind == "b" else "",
            "unitno": (row.get("棟及號", "") or "").strip() if kind == "b" else "",
            "cancel": (row.get("解約情形", "") or "").strip(),
            "special": 1 if SPECIAL_RE.search(note) else 0,
            "addr": (row.get("土地位置建物門牌", "") or "") if city in ("a", "f") else "",
        }


def extract_focus_extra(zf: zipfile.ZipFile, out_name: str, city: str = "a") -> None:
    """Extract focus-city presale notes, resale main-area ratios, and residential rentals."""
    names = set(zf.namelist())
    notes, indoor, rentals = {}, {}, []

    # 1) presale notes (露台戶, 家電費, 裝潢, etc.)
    fb = f"{city}_lvr_land_b.csv"
    if fb in names:
        text = zf.read(fb).decode("utf-8-sig", errors="replace")
        try:
            for i, row in enumerate(csv.DictReader(io.StringIO(text))):
                if i == 0 and (row.get("鄉鎮市區", "") or "").startswith("The villages"):
                    continue
                s = row.get("編號", "")
                n = (row.get("備註", "") or "").strip()
                if s and n:
                    notes[s] = n[:120]
        except csv.Error:
            pass

    # 2) resale main + sub + balcony area (for 室內實坪單價 & 實際公設比)
    fa = f"{city}_lvr_land_a.csv"
    if fa in names:
        text = zf.read(fa).decode("utf-8-sig", errors="replace")
        try:
            for i, row in enumerate(csv.DictReader(io.StringIO(text))):
                if i == 0 and (row.get("鄉鎮市區", "") or "").startswith("The villages"):
                    continue
                s = row.get("編號", "")
                main = _f(row.get("主建物面積"))
                sub = _f(row.get("附屬建物面積"))
                balc = _f(row.get("陽台面積"))
                if s and main > 5:
                    indoor[s] = [round(main / PING, 2), round((sub + balc) / PING, 2)]
        except csv.Error:
            pass

    # 3) rentals (整棟/戶出租 residential only)
    fc = f"{city}_lvr_land_c.csv"
    if fc in names:
        text = zf.read(fc).decode("utf-8-sig", errors="replace")
        try:
            for i, row in enumerate(csv.DictReader(io.StringIO(text))):
                if i == 0 and (row.get("鄉鎮市區", "") or "").startswith("The villages"):
                    continue
                if "租賃" not in (row.get("交易標的", "") or ""):
                    continue
                btype_raw = row.get("建物型態", "")
                btype = next((v for k, v in RES_TYPES.items() if btype_raw.startswith(k)), None)
                if not btype:
                    continue
                rtype = (row.get("出租型態", "") or "").strip()
                if rtype and "整" not in rtype:
                    continue
                d = roc_to_date(row.get("租賃年月日", ""))
                if not d or d.year < 2021:
                    continue
                total = _f(row.get("總額元"))
                b_area = _f(row.get("建物總面積平方公尺"))
                p_area = _f(_col(row, "車位面積平方公尺", "車位移轉總面積平方公尺"))
                p_price = _f(row.get("車位總額元"))
                area_m2 = b_area - p_area if b_area > p_area else b_area
                if total <= 3000 or area_m2 <= 8:
                    continue
                area_ping = area_m2 / PING
                rent_net = max(total - p_price, total * 0.7) if p_price > 0 else total
                unit_rent = rent_net / area_ping  # NTD/坪/月
                if not (400 <= unit_rent <= 6000):
                    continue
                rentals.append({
                    "serial": row.get("編號", ""),
                    "dist": row.get("鄉鎮市區", ""),
                    "date": d.strftime("%Y%m%d"),
                    "btype": btype,
                    "area": round(area_ping, 2),
                    "rent": round(rent_net),
                    "unit_rent": round(unit_rent),
                    "rooms": row.get("建物現況格局-房", ""),
                    "addr": (row.get("土地位置建物門牌", "") or "")[:40],
                })
        except csv.Error:
            pass

    with gzip.open(EXTRA_DIR / f"{out_name}.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"notes": notes, "indoor": indoor, "rentals": rentals}, f, ensure_ascii=False, separators=(",", ":"))


def compact_zip(blob: bytes, out_name: str, need_extra: bool = True) -> tuple[int, str]:
    zf = zipfile.ZipFile(io.BytesIO(blob))
    names = set(zf.namelist())
    rows = []
    for code in CITY:
        for kind in ("a", "b"):
            fn = f"{code}_lvr_land_{kind}.csv"
            if fn not in names:
                continue
            text = zf.read(fn).decode("utf-8-sig", errors="replace")
            try:
                rows.extend(parse_csv(text, code, kind))
            except csv.Error as e:  # malformed file: skip rather than fail the run
                print(f"  ! {out_name}/{fn}: {e}")
    if need_extra:
        extract_focus_extra(zf, out_name)
    build = ""
    if "build_time.xml" in names:
        m = re.search(r"<lvr_time>(.*?)</lvr_time>", zf.read("build_time.xml").decode("utf-8", "replace"), re.S)
        build = m.group(1).strip() if m else ""
    with gzip.open(RAW / f"{out_name}.csv.gz", "wt", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return len(rows), build


def _is_zip(blob: bytes) -> bool:
    return blob[:2] == b"PK" and len(blob) > 10000


# ---------------------------------------------------------------- source planning
def season_list(start: str, today: dt.date):
    y, q = int(start[:3]), int(start[-1])
    cur_y, cur_q = today.year - 1911, (today.month - 1) // 3 + 1
    out = []
    while (y, q) < (cur_y, cur_q):
        out.append(f"{y}S{q}")
        q += 1
        if q > 4:
            y, q = y + 1, 1
    return out


def season_key(s: str) -> str:
    """Approximate publication date (sort key) of a season file: first day after quarter."""
    y, q = int(s[:3]) + 1911, int(s[-1])
    if q == 4:
        return f"{y + 1}0101"
    return f"{y}{q * 3 + 1:02d}01"


def batch_dates(since: dt.date, until: dt.date):
    d = since
    while d <= until:
        if d.day in (1, 11, 21):
            yield d
        d += dt.timedelta(days=1)


def _needs_extra(name: str) -> bool:
    if name == "CUR" or name.startswith("B"):
        return True
    return name.startswith("S") and name[1:] >= EXTRA_START_SEASON


class SiteUnreachable(RuntimeError):
    """plvr.land.moi.gov.tw did not answer the quick probe (e.g. release-day outage)."""


def site_reachable(timeout: int = 30, tries: int = 3, log=print) -> bool:
    """Quick probe so an outage fails in ~2 min instead of 300 s x 3 retries per file.

    Any HTTP answer (even an error status) means the server is up."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(BASE + "/DownloadOpenData", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout):
                return True
        except urllib.error.HTTPError:
            return True
        except Exception as e:  # noqa: BLE001
            last = e
            if i + 1 < tries:
                time.sleep(10 * (i + 1))
    log(f"  實價登錄網站無回應：{last}")
    return False


def update_sources(start_season: str, log=print) -> dict:
    """Ensure all raw sources (and focus extras >= 113S1) exist."""
    if not site_reachable(log=log):
        raise SiteUnreachable(f"{BASE} unreachable")
    today = today_tw()
    state = read_json(STATE, {"sources": {}})
    src = state["sources"]

    # 1) season files
    latest_season = None
    for s in season_list(start_season, today):
        name = f"S{s}"
        have_raw = name in src and (RAW / f"{name}.csv.gz").exists()
        have_extra = (not _needs_extra(name)) or (EXTRA_DIR / f"{name}.json.gz").exists()
        if have_raw and have_extra:
            latest_season = s
            continue
        blob = http_get(f"{BASE}/DownloadSeason?season={s}&type=zip&fileName=lvr_landcsv.zip", timeout=300)
        if not _is_zip(blob):
            log(f"  season {s} not published yet")
            break
        if have_raw:
            extract_focus_extra(zipfile.ZipFile(io.BytesIO(blob)), name)
            log(f"  season {s}: extracted Taipei extras")
        else:
            n, build = compact_zip(blob, name, need_extra=_needs_extra(name))
            src[name] = {"key": season_key(s), "rows": n, "build": build}
            log(f"  season {s}: {n} rows")
        latest_season = s
        write_json(STATE, state)

    # 2) 10-day history batches after the latest season file
    since = dt.date.fromisoformat(
        (lambda k: f"{k[:4]}-{k[4:6]}-{k[6:]}")(season_key(latest_season))) - dt.timedelta(days=25) \
        if latest_season else today - dt.timedelta(days=120)
    for d in batch_dates(since, today):
        name = f"B{d:%Y%m%d}"
        have_raw = name in src and (RAW / f"{name}.csv.gz").exists()
        have_extra = (EXTRA_DIR / f"{name}.json.gz").exists()
        if have_raw and have_extra:
            continue
        try:
            blob = http_get(f"{BASE}/DownloadHistory?type=history&fileName={d:%Y%m%d}", timeout=300)
        except RuntimeError as e:
            log(f"  batch {d}: {e}")
            continue
        if not _is_zip(blob):
            continue
        if have_raw:
            extract_focus_extra(zipfile.ZipFile(io.BytesIO(blob)), name)
            log(f"  batch {d}: extracted Taipei extras")
        else:
            n, build = compact_zip(blob, name, need_extra=True)
            src[name] = {"key": f"{d:%Y%m%d}", "rows": n, "build": build}
            log(f"  batch {d}: {n} rows")
        write_json(STATE, state)

    # 3) current (本期) batch — always refresh
    blob = http_get(f"{BASE}/Download?type=zip&fileName=lvr_landcsv.zip", timeout=300)
    if _is_zip(blob):
        n, build = compact_zip(blob, "CUR", need_extra=True)
        prev = src.get("CUR", {}).get("build")
        src["CUR"] = {"key": f"{today:%Y%m%d}", "rows": n, "build": build}
        state["current_build"] = build
        state["current_changed"] = build != prev
        log(f"  current: {n} rows | {build[:60]}")

    # 4) drop batches already covered by a newer season file
    if latest_season:
        cutoff = season_key(latest_season)
        cut_date = dt.date(int(cutoff[:4]), int(cutoff[4:6]), 1) - dt.timedelta(days=40)
        for name in list(src):
            if name.startswith("B") and name[1:] < f"{cut_date:%Y%m%d}":
                (RAW / f"{name}.csv.gz").unlink(missing_ok=True)
                (EXTRA_DIR / f"{name}.json.gz").unlink(missing_ok=True)
                src.pop(name)
    state["latest_season"] = latest_season
    write_json(STATE, state)
    return state


def iter_records(state: dict):
    """Yield records from all sources ordered oldest->newest (later sources override)."""
    order = sorted(state["sources"].items(), key=lambda kv: (kv[1]["key"], kv[0] != "CUR"))
    for name, _ in order:
        path = RAW / f"{name}.csv.gz"
        if not path.exists():
            continue
        with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                row["src"] = name
                yield row


def load_focus_extras(state: dict) -> dict:
    """Merge Taipei extras (notes, indoor areas, deduplicated rentals) oldest->newest."""
    order = sorted(state["sources"].items(), key=lambda kv: (kv[1]["key"], kv[0] != "CUR"))
    notes, indoor, rentals = {}, {}, {}
    for name, _ in order:
        p = EXTRA_DIR / f"{name}.json.gz"
        if not p.exists():
            continue
        with gzip.open(p, "rt", encoding="utf-8") as f:
            obj = json.load(f)
        notes.update(obj.get("notes", {}))
        indoor.update(obj.get("indoor", {}))
        for r in obj.get("rentals", []):
            k = r["serial"] or f"{r['date']}-{r['addr']}-{r['rent']}"
            rentals[k] = r
    return {"notes": notes, "indoor": indoor, "rentals": list(rentals.values())}
