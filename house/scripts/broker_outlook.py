"""把 site/data/broker_outlook.json 寫成 BROKER_OUTLOOK.md，讓在 GitHub 上的人不用開網站也看得到。

    python3 scripts/broker_outlook.py          # 重寫 BROKER_OUTLOOK.md
    python3 scripts/broker_outlook.py --check  # 只檢查是否同步（測試用）
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "site" / "data" / "broker_outlook.json"
OUT = ROOT / "BROKER_OUTLOOK.md"
COLS = [("price", "2027 房價"), ("volume", "2027 交易量"), ("presale", "預售屋"), ("resale", "中古屋")]


def cell(text):
    return str(text or "—").replace("|", "／").replace("\n", " ")


def render(d):
    out = [f"# {d['title']}", "", f"> {d['lede']}", "",
           f"整理日期 {d['updated']}。[在網站上看互動版](https://wakebriefing.com/house/#outlook)。", ""]
    out += ["## 先知道這個背景", ""]
    out += [f"- {b['text']}（{b['date']}，[{b['src']}]({b['url']})）" for b in d["background"]]
    out += ["", "## 大家都同意的", ""] + [f"- {t}" for t in d["consensus"]]
    out += ["", "## 看法不一樣的", ""] + [f"- **{x['topic']}**：{x['text']}" for x in d["disagreements"]]
    out += ["", "## 2027 年一張表看完", "",
            "| 誰說的 | 一句話 | " + " | ".join(t for _, t in COLS) + " |",
            "| :-- | :-- | " + " | ".join(":--" for _ in COLS) + " |"]
    for b in d["brokers"]:
        out.append(f"| **{cell(b['name'])}**（{cell(b['stance'])}） | {cell(b['summary2027'])} | "
                   + " | ".join(cell(b["table"].get(k)) for k, _ in COLS) + " |")
    sc = d["scorecard"]
    out += ["", "## 2026 年對答案", "", "| 誰 | 事前怎麼看 2026 | 實際 | 對照 |", "| :-- | :-- | :-- | :-- |"]
    out += [f"| {cell(r['who'])} | {cell(r['said'])} | {cell(r['actual'])} | {cell(r['verdict'])} |" for r in sc["rows"]]
    out += ["", sc["note"] + " 數字來源：" + "、".join(f"[{s['src']}]({s['url']})" for s in sc["sources"]), ""]
    out += ["## 每一家說了什麼", ""]
    for b in d["brokers"]:
        out += [f"### {b['name']}", "", f"{b['people']}", ""]
        for v in b["views"]:
            out.append(f"- **{v['year']}・{v['topic']}**：{v['text']}（{v['date']}，[{v['src']}]({v['url']})）")
        out.append("")
    out += [d["missing"], "",
            "內容整理自公開報導，是各機構當時的看法，不是本站預測，也不是投資建議。看到新的說法或發現寫錯，"
            "[開 issue 補充](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new?template=broker-view.yml)。", ""]
    return "\n".join(out)


def main():
    text = render(json.loads(SRC.read_text(encoding="utf-8")))
    if "--check" in sys.argv:
        sys.exit(0 if OUT.read_text(encoding="utf-8") == text else 1)
    OUT.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
