# 一起讓「醒來就知道」更好

謝謝你願意幫忙。不會寫程式也能出力。

## 不用寫程式

- **補房仲或專家的看法**：用[這個表單](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new?template=broker-view.yml)，一定要附原文連結。
- **建議追蹤的人物**：用[這個表單](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new?template=person.yml)，最好附一則他的發言影響市場的新聞。
- **回報錯誤**：翻譯錯、把轉述標成本人發言、數字或職稱過期，直接[開 issue](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new)，附上截圖或連結。

## 改程式之前

- 全部只用 Python 標準函式庫和靜態 HTML，不加任何套件。
- 讀者看到的文字一律用繁體中文，時間用台灣時間並寫出時區。
- 從新聞來源拿到的文字一律當成不可信的資料：用文字節點插入，連結只接受 http(s)。
- 想知道每個檔案做什麼，看 [`AGENTS.md`](AGENTS.md)；房市部分看 [`house/AGENTS.md`](house/AGENTS.md)。

## 本機測試

```bash
python3 -m unittest discover -s scripts
python3 -m unittest discover -s house/scripts
python3 scripts/build-site.py && python3 -m http.server -d _site 8080
```

CI 另外會用 [ruff](https://docs.astral.sh/ruff/) 檢查 Python 程式（設定在 `pyproject.toml`）。ruff 只是開發工具，不是程式的相依套件，想先在本機跑可以：

```bash
python3 -m pip install ruff
ruff check .
```

## 房仲觀點的收錄原則

- 只收公開說過、有日期、有原文連結的話，照原文意思寫，不加自己的推論。
- 同一家有新說法時，舊的保留，新的加在前面，讓大家看得到看法怎麼變。
- 改 `house/site/data/broker_outlook.json` 之後，執行 `python3 house/scripts/broker_outlook.py` 更新 `house/BROKER_OUTLOOK.md`。

內容不是投資建議。
