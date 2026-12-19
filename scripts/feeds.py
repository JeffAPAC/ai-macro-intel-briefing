"""Market news (Google News RSS) and mortgage rates (中央銀行 open data)."""
from __future__ import annotations

import csv
import datetime as dt
import email.utils
import io
import re
import urllib.parse
import xml.etree.ElementTree as ET

from common import DATA, http_get, now_tw, read_json, write_json

NEWS_ARCHIVE = DATA / "news_archive.json"
RATE_URL = "https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/EH45M01.csv"


def _norm(t: str) -> str:
    return re.sub(r"[\s\W_]+", "", t)[:40]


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
        p = row.get("期間", "")
        m = re.match(r"(\d{4})M(\d{2})", p)
        if not m or int(m.group(1)) < 2012:
            continue
        months.append(f"{m.group(1)}-{m.group(2)}")
        try:
            rate.append(float(row["購屋貸款-利率"]))
        except (ValueError, KeyError):
            rate.append(None)
        try:
            amount.append(round(float(row["購屋貸款-金額"]) / 100, 1))  # 百萬元 -> 億元
        except (ValueError, KeyError):
            amount.append(None)
    out = {"months": months, "rate": rate, "amount": amount,
           "source": "中央銀行：五大銀行新承做購屋貸款金額與利率（月）"}
    write_json(DATA / "rates_cache.json", out)
    log(f"  rates: {len(months)} months, latest {months[-1] if months else '-'}")
    return out
