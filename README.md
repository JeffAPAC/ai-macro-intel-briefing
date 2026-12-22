# 南港預售屋追蹤（中研硯 & 台灣房市）

每天自動更新的台灣房市與預售屋追蹤儀表板，重點追蹤 **台北市南港區預售屋** 與 **中研硯** 建案，並自動產出**日報、週報、月報**。

## 功能一覽

- **中研硯專區**：逐戶實價登錄（銷控表）、成交單價 vs 南港預售行情散佈圖、樓層價差、開價與成交落差、健康檢查訊號、個人戶別損益／房貸／銀行鑑價壓力試算（資料僅存於本機瀏覽器 `localStorage`）。
- **南港預售追蹤**：預售 / 新成屋 / 中古屋季與月走勢、中研院生活圈 vs 南港全區比較、近 3 年建案比較表、最新成交與解約紀錄追蹤。地址與案名皆無法判定生活圈時標為「未分類」，只計入全區統計，不納入三個分區的中位數。季度比較圖的提示會列出成交樣本數，不足 5 筆時提醒，但仍保留有效價格。
- **台北・全台房市**：22 縣市價量走勢與年增比較、台北市 12 行政區預售溢價表。
- **利率與政策**：央行五大銀行新承做購屋貸款利率與金額走勢、央行信用管制與打炒房政策時間軸。
- **房市新聞**：每天自動分類收錄「中研硯」「南港房市」「全台房市」「政策利率」最新新聞。
- **日／週／月報**：每天自動比對新增成交、解約、利率與新聞，累積保存每期報告。

## 資料來源

- [內政部不動產成交案件實際資訊（實價登錄）開放資料](https://plvr.land.moi.gov.tw/DownloadOpenData)（季檔 + 每 10 天歷史批次 + 本期資料）
- [中央銀行：五大銀行新承做放款金額與利率](https://www.cbc.gov.tw/tw/np-528-1.html)
- Google 新聞 RSS

## 專案結構

```text
config.json                  # 追蹤建案、周邊關鍵字、新聞查詢、政策清單（改這裡即可客製）
scripts/
  common.py                  # 共用工具（零第三方相依，僅使用 Python 標準函式庫）
  lvr.py                     # 實價登錄下載與精簡壓縮
  feeds.py                   # 央行房貸利率與 Google 新聞抓取
  analyze.py                 # 全台、台北、南港、中研硯統計與健康檢查分析
  reports.py                 # 日報、週報、月報產生器
  export_ai_pack.py          # 產生精簡 AI 摘要（site/data/ai_digest.md）並可原地同步至 Google Drive
  run_all.py                 # 主程式入口
data/                        # 壓縮後的歷史原始檔與狀態（讓每日執行只需增量抓取）
site/                        # 靜態網頁與產出的 JSON / ai_digest.md（部署到 GitHub Pages）
AGENTS.md                    # AI 代理省 Token 讀取規則與雲端實戰包對照
.github/workflows/daily.yml  # 每天台灣時間 08:17 自動更新並部署，15:47 補跑一次
```

## 本機執行

```bash
python3 scripts/run_all.py           # 抓最新資料、產生網頁資料與 site/data/ai_digest.md
python3 scripts/run_all.py --offline # 僅用既有 raw 資料重算
python3 -m http.server -d site 8080  # 本機預覽網頁
```

## AI 省 Token 摘要與 Google AI Pro 雲端連動

- **省 Token 快取摘要**：每次 `run_all.py` 會自動產出精簡的 `site/data/ai_digest.md`（約 4 KB），配合根目錄 [`AGENTS.md`](AGENTS.md)，讓 Antigravity 分析時優先只讀 1 份摘要檔、不必掃描 300 KB+ 原始 JSON 或重抓實價。
- **同步至 Google Drive（NotebookLM / Sheets `=AI()` / Docs）**：
  ```bash
  python3 scripts/export_ai_pack.py                # 僅重建 site/data/ai_digest.md
  python3 scripts/export_ai_pack.py --sync-drive   # 原地覆蓋更新 Google Drive 內的 Docs/Sheets（保留連結與 NotebookLM 同步）
  python3 scripts/export_ai_pack.py --backup-drive # 打包歷史實價原始檔上傳至 Google One 5 TB 備份資料夾
  ```

## 自訂設定

編輯 [`config.json`](config.json) 即可修改追蹤的建案名稱、開價區間、周邊路段關鍵字、新聞關鍵字或新增央行政策事件。
