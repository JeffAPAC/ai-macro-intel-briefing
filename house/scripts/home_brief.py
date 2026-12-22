"""首頁「房市重點」用的小檔 site/data/home.json。

只從已產出的 JSON 挑重點，不重算。首頁（../index.html）會讀 house/data/home.json。
單獨執行：python3 scripts/home_brief.py
"""
from __future__ import annotations

import datetime as dt
import re
import sys

from build_pages import chg
from common import OUT, now_tw, read_json, write_json

HOUSING = re.compile(r"房|預售|建商|建案|土建融|新青安|實價|豪宅|容積|都更|央行")
NEWS_DAYS = 2


def words(title: str) -> set[str]:
    text = re.sub(r"\W", "", title)
    return {text[i:i + 2] for i in range(len(text) - 1)}


def pick_news(news: dict, now: dt.datetime, limit: int = 4) -> list[dict]:
    """最近兩天的房市新聞，新的在前；同一件事只留一則。"""
    since = now - dt.timedelta(days=NEWS_DAYS)
    items = [i for cat in ("政策利率", "全台房市") for i in news.get(cat, [])
             if i.get("published") and since <= dt.datetime.fromisoformat(i["published"]) <= now
             and HOUSING.search(i["title"]) and i["link"].startswith("https://")]
    picked: list[dict] = []
    for i in sorted(items, key=lambda i: i["published"], reverse=True):
        w = words(i["title"])
        if all(len(w & words(p["title"])) < 0.3 * min(len(w), len(words(p["title"])) or 1) for p in picked):
            picked.append({k: i[k] for k in ("title", "link", "source", "published")})
        if len(picked) == limit:
            break
    return picked


def build(now: dt.datetime) -> dict:
    explore, rates = read_json(OUT / "explore.json", {}), read_json(OUT / "rates.json", {})
    heat = (read_json(OUT / "thermometer.json", {}) or {}).get("national")
    policies = [p for p in read_json(OUT / "policies.json", []) if p["date"] <= now.date().isoformat()]
    facts, lead = [], []
    mix = (explore.get("lab") or {}).get("mix", {}).get("national", {})
    if mix.get("same") is not None and mix.get("raw") is not None:
        facts.append({"label": "預售屋房價", "value": f"同建案一年{chg(mix['same'])}",
                      "text": f"全部成交的中位數是{chg(mix['raw'])}，差別多半來自賣的建案不同。", "href": "house/insight/price-truth.html"})
        lead.append(f"預售屋同建案一年{chg(mix['same'])}")
    rate = next(((m, r) for m, r in zip(reversed(rates.get("months", [])), reversed(rates.get("rate", []))) if r is not None), None)
    if rate:
        facts.append({"label": "新房貸利率", "value": f"{rate[1]:.2f}%", "text": f"五大銀行 {int(rate[0][5:])} 月平均。", "href": "house/#rates"})
        lead.append(f"新房貸利率 {rate[1]:.2f}%")
    if heat:
        facts.append({"label": "房市溫度", "value": f"{heat['score']} 分，{heat['label']}", "text": f"滿分 100。{heat['desc']}。", "href": "house/#overview"})
    if policies:
        p = max(policies, key=lambda p: p["date"])
        facts.append({"label": "最新政策", "value": p["title"], "text": f"{int(p['date'][5:7])} 月 {int(p['date'][8:])} 日。{p['detail']}", "href": "house/#rates"})
    return {"updated": (read_json(OUT / "meta.json", {}) or {}).get("updated") or now.isoformat(timespec="minutes"), "lead": "，".join(lead) + "。" if lead else "", "facts": facts, "news": pick_news(read_json(OUT / "news.json", {}), now)}


def main() -> None:
    if "--if-missing" in sys.argv and (OUT / "home.json").exists():
        return
    write_json(OUT / "home.json", build(now_tw()))


if __name__ == "__main__":
    main()
