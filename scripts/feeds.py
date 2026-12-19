"""Market news (Google News RSS), CBC mortgage rates & loan balances, MOI building permits."""
from __future__ import annotations

import csv
import datetime as dt
import email.utils
import io
import re
import urllib.parse
import xml.etree.ElementTree as ET

from common import DATA, http_get, now_tw, read_json, today_tw, write_json

NEWS_ARCHIVE = DATA / "news_archive.json"
RATE_URL = "https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/EH45M01.csv"
LOAN_URL = "https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/EF99M01.csv"
MOI_BASE = ("https://statis.moi.gov.tw/micst/webMain.aspx?"
            "sys=220&kind=21&type=1&funid={funid}&cycle=41&outmode=12&utf=1&compmode=0&outkind=3"
            "&fldspc=0,32,&codspc0=0,2,3,2,6,1,9,1,12,1,15,18,&ym={ym0}&ymt={ym1}")


def _norm(t: str) -> str:
    return re.sub(r"[\s\W_]+", "", t)[:40]


def _flt(x):
    try:
        return float(str(x).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def fetch_news(queries: dict, keep_days: int = 120, log=print) -> dict:
    """Returns {category: [items]} with first_seen tracking for daily 'new' detection."""
    arch = read_json(NEWS_ARCHIVE, {})
    now = now_tw()
    now_s = now.isoformat(timespec="minutes")
    for cat, qs in queries.items():
        items = {i["key"]: i for i in arch.get(cat, [])}
        for q in qs:
            url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:30d")
                   + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant")
            try:
                root = ET.fromstring(http_get(url, timeout=30))
            except Exception as e:  # noqa: BLE001
                log(f"  news '{q}' failed: {e}")
                continue
            for it in root.iter("item"):
                title = (it.findtext("title") or "").strip()
                src = (it.findtext("source") or "").strip()
                if src and title.endswith(" - " + src):
                    title = title[: -len(src) - 3]
                key = _norm(title)
                if not key or key in items:
                    continue
                try:
                    pub = email.utils.parsedate_to_datetime(it.findtext("pubDate")).astimezone(now.tzinfo)
                except Exception:  # noqa: BLE001
                    pub = now
                items[key] = {"key": key, "title": title, "link": it.findtext("link"), "source": src,
                              "published": pub.isoformat(timespec="minutes"), "first_seen": now_s, "q": q}
        cutoff = (now - dt.timedelta(days=keep_days)).isoformat()
        arch[cat] = sorted((i for i in items.values() if i["published"] >= cutoff),
                           key=lambda i: i["published"], reverse=True)[:400]
        log(f"  news {cat}: {len(arch[cat])} items")
    write_json(NEWS_ARCHIVE, arch)
    return arch


def fetch_rates(log=print) -> dict | None:
    try:
        text = http_get(RATE_URL, timeout=60).decode("utf-8-sig")
    except Exception as e:  # noqa: BLE001
        log(f"  rates failed: {e}")
        return read_json(DATA / "rates_cache.json")
    months, rate, amount = [], [], []
    for row in csv.DictReader(io.StringIO(text)):
        m = re.match(r"(\d{4})M(\d{2})", row.get("期間", ""))
        if not m or int(m.group(1)) < 2012:
            continue
        months.append(f"{m.group(1)}-{m.group(2)}")
        rate.append(_flt(row.get("購屋貸款-利率")))
        amt = _flt(row.get("購屋貸款-金額"))
        amount.append(round(amt / 100, 1) if amt is not None else None)  # 百萬元 -> 億元
    out = {"months": months, "rate": rate, "amount": amount,
           "source": "中央銀行：五大銀行新承做購屋貸款金額與利率（月）"}
    write_json(DATA / "rates_cache.json", out)
    log(f"  rates: {len(months)} months, latest {months[-1] if months else '-'}")
    return out


def fetch_loans(log=print) -> dict | None:
    """CBC 消費者貸款（購置住宅貸款餘額）與建築貸款（土建融餘額）月資料與年增率."""
    try:
        text = http_get(LOAN_URL, timeout=60).decode("utf-8-sig")
    except Exception as e:  # noqa: BLE001
        log(f"  loans failed: {e}")
        return read_json(DATA / "loans_cache.json")
    months, h_bal, h_yoy, c_bal, c_yoy = [], [], [], [], []
    for row in csv.DictReader(io.StringIO(text)):
        m = re.match(r"(\d{4})M(\d{2})", row.get("期間", ""))
        if not m or int(m.group(1)) < 2018:
            continue
        hb = _flt(row.get("消費者貸款-購置住宅貸款-原始值"))
        cb = _flt(row.get("建築貸款-原始值"))
        hy = _flt(row.get("消費者貸款-購置住宅貸款-年增率"))
        cy = _flt(row.get("建築貸款-年增率"))
        months.append(f"{m.group(1)}-{m.group(2)}")
        h_bal.append(round(hb / 1000000, 3) if hb is not None else None)  # 百萬元 -> 兆元
        c_bal.append(round(cb / 1000000, 3) if cb is not None else None)
        h_yoy.append(round(hy, 2) if hy is not None else None)
        c_yoy.append(round(cy, 2) if cy is not None else None)
    out = {"months": months, "housing_tril": h_bal, "housing_yoy": h_yoy,
           "construction_tril": c_bal, "construction_yoy": c_yoy,
           "source": "中央銀行：消費者貸款（購置住宅）及建築貸款餘額（月）"}
    write_json(DATA / "loans_cache.json", out)
    log(f"  loans: {len(months)} months, latest {months[-1] if months else '-'} "
        f"(房貸YoY={h_yoy[-1] if h_yoy else '-'}%, 建築YoY={c_yoy[-1] if c_yoy else '-'}%)")
    return out


def _parse_moi_permit(text: str) -> dict:
    """Parse MOI monthly building/usage permit CSV -> {YYYY-MM: {all_units, all_area, tp_units, tp_area}}."""
    out = {}
    rdr = csv.reader(io.StringIO(text))
    next(rdr, None)  # header
    for row in rdr:
        if len(row) < 18:
            continue
        m = re.match(r"(\d+)年\s*(\d+)月/\s*(.+)", row[0].strip())
        if not m:
            continue
        ym = f"{int(m.group(1)) + 1911:04d}-{int(m.group(2)):02d}"
        area = m.group(3).strip()
        if area not in ("區域別總計", "臺北市"):
            continue
        entry = out.setdefault(ym, {"all_bldg": None, "all_area": None, "tp_bldg": None, "tp_area": None})
        bldg = _flt(row[9])     # 棟數(棟)
        sqm = _flt(row[17])     # 總樓地板面積(平方公尺)
        if area == "區域別總計":
            entry["all_bldg"] = int(bldg) if bldg is not None else None
            entry["all_area"] = round(sqm / 10000, 1) if sqm is not None else None  # 萬平方公尺
        else:
            entry["tp_bldg"] = int(bldg) if bldg is not None else None
            entry["tp_area"] = round(sqm / 10000, 1) if sqm is not None else None
    return out


def fetch_permits(log=print) -> dict | None:
    """MOI 核發建造執照 (future supply) & 使用執照 (delivery wave) monthly series."""
    today = today_tw()
    ym1 = f"{today.year - 1911}{today.month:02d}"
    try:
        build_csv = http_get(MOI_BASE.format(funid="c0850102", ym0="11001", ym1=ym1), timeout=60).decode("utf-8-sig", "replace")
        use_csv = http_get(MOI_BASE.format(funid="c0850202", ym0="11001", ym1=ym1), timeout=60).decode("utf-8-sig", "replace")
    except Exception as e:  # noqa: BLE001
        log(f"  permits failed: {e}")
        return read_json(DATA / "permits_cache.json")
    b = _parse_moi_permit(build_csv)
    u = _parse_moi_permit(use_csv)
    months = sorted(set(b) | set(u))
    if not months:
        return read_json(DATA / "permits_cache.json")
    out = {
        "months": months,
        "build_all_area": [b.get(m, {}).get("all_area") for m in months],
        "use_all_area": [u.get(m, {}).get("all_area") for m in months],
        "build_tp_area": [b.get(m, {}).get("tp_area") for m in months],
        "use_tp_area": [u.get(m, {}).get("tp_area") for m in months],
        "build_all_bldg": [b.get(m, {}).get("all_bldg") for m in months],
        "use_all_bldg": [u.get(m, {}).get("all_bldg") for m in months],
        "source": "內政部統計處：核發建造執照（未來供給）與使用執照（交屋潮）總樓地板面積（萬 m²）",
    }
    write_json(DATA / "permits_cache.json", out)
    log(f"  permits: {len(months)} months, latest {months[-1]}")
    return out
