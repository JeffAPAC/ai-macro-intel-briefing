# Project Rules — house/ 台灣房價真相（中研硯 & 南港房市追蹤）

以下路徑與指令都以 `house/` 為起點。原本是獨立的 repo `tw-presale-tracker`。

## 1. Token-Saving Data Reading Rule（必守）
- 每次回答房市／建案分析、比價、最新動態問題時，**一律先只讀取 `site/data/ai_digest.md`**（約 4 KB，已彙整所有最新 KPI、健康檢查訊號、房市溫度計、利率／土建融／政策與競品摘要）。
- **禁止**在未先讀 `ai_digest.md` 前一次掃描多個大型 JSON（`nangang.json`、`news.json`、`national.json` 合計逾 300 KB），也**不要**重複重跑網路爬蟲（GitHub Actions 每日 05:37 自動更新、15:47 補跑）。
- 只有在回答需要逐筆原始明細時，才按需開啟對應單一檔案：
  - 中研硯 23 戶逐筆明細 / 銷控矩陣：`site/data/project.json`
  - 南港 22 建案 / 近期 250 筆成交：`site/data/nangang.json`
  - 北市 12 區 / 全台 22 縣市：`site/data/districts.json` / `site/data/national.json`
  - 日/週/月報索引：`site/data/reports/index.json`

## 2. Code & Pipeline Conventions
- `scripts/` 底下所有腳本必須維持 **零第三方相依（僅使用 Python 3.12 標準函式庫）**，以確保 `../.github/workflows/house-prices.yml` 零安裝快速執行。
- 本地重算請用 `python3 scripts/run_all.py --offline`（不重新下載實價登錄）。
- `run_all.py` 每次執行完會自動更新 `site/data/ai_digest.md`。

## 3. Google AI Pro 多工具連動（不耗 Antigravity 額度）
- 專案雲端實戰包資料夾（Google Drive）：`中研硯_南港預售屋_GoogleAI實戰包`（ID: `14CkevzdA07cjOnt6x8-V0z_UdwnyGRox`）
  - **NotebookLM / Gemini Notebook**（讀 PDF 合約、產中文 Podcast／簡報／心智圖）：同步 `01_NotebookLM知識庫來源` 的 4 份原生 Google Docs。
  - **Google Sheets**（批次 `=AI()` 新聞情緒分類、樞紐分析與圖表）：`02_GoogleSheets實價分析表` 的 3 張原生試算表。
  - **Google Docs & Gmail**（`@` 引用寫銀行鑑價信、議價清單）：`03_GoogleDocs與Gmail範本`。
  - **Google Flow**（房市短影音、裝潢首尾幀模擬）：`04_GoogleFlow影音分鏡與首尾幀參考圖`。
  - **Google One 5 TB 冷備份**：`05_歷史實價原始資料備份`（ID: `184-0P3P2Nd53N9a4BK4ctEgKzdhVMmnr`）。
- 要把最新本地數據**原地覆蓋更新**至 Google Drive（保留原本網址與 NotebookLM 一鍵同步連結），直接執行：
  ```bash
  python3 scripts/export_ai_pack.py --sync-drive
  ```
- 要上傳新一份歷史實價壓縮冷備份至 5 TB Drive，執行：
  ```bash
  python3 scripts/export_ai_pack.py --backup-drive
  ```
