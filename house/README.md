# 台灣房價真相

**[開啟網站](https://wakebriefing.com/house/)**

「醒來就知道」網站的房市部分。以下指令都在 `house/` 目錄裡執行。

用內政部實價登錄查各區行情、比較建案、算出預算買得到哪裡。每天自動更新，並深入追蹤 **台北市南港區預售屋** 與 **中研硯** 建案。

## 功能一覽

- **預算找房**：輸入總價，或用自備款與月付金反推，列出全台買得到的行政區。
- **建案排行**：全台近一年成交 5 筆以上的預售案，可依銷量、單價、總價、同案漲跌排序。
- **各區房價**：每個行政區一頁靜態頁（`site/area/<郵遞區號>.html`），可被搜尋引擎收錄。
- **買房真相**：漲幅拆解、四樓折價、樓層溢價、屋齡折價、月付壓力（`site/insight/`）。
- **中研硯專區**：逐戶實價登錄（銷控表）、成交單價 vs 南港預售行情散佈圖、樓層價差、開價與成交落差、健康檢查訊號、個人戶別損益／房貸／銀行鑑價壓力試算（資料僅存於本機瀏覽器 `localStorage`）。
- **南港預售追蹤**：預售 / 新成屋 / 中古屋季與月走勢、中研院生活圈 vs 南港全區比較、近 3 年建案比較表、最新成交與解約紀錄追蹤。地址與案名皆無法判定生活圈時標為「未分類」，只計入全區統計，不納入三個分區的中位數。季度比較圖的提示會列出成交樣本數，不足 5 筆時提醒，但仍保留有效價格。
- **台北・全台房市**：22 縣市價量走勢與年增比較、台北市 12 行政區預售溢價表。
- **房仲怎麼看**：永慶、信義、住商、台灣房屋、21世紀、中信房屋與房仲公會對 2026、2027 年房價、交易量、預售屋與中古屋的看法並排比較，附 2026 年預測對答案。資料在 `site/data/broker_outlook.json`（人工整理、每句附日期與原文連結），改完執行 `python3 scripts/broker_outlook.py` 同步 [`BROKER_OUTLOOK.md`](BROKER_OUTLOOK.md)。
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
  explore.py                 # 全台行政區、建案與買房真相分析（explore.json）
  build_pages.py             # 產生 area/、insight/、sitemap.xml（不進 git，部署前重建）
  home_brief.py              # 晨報首頁的「房市重點」（site/data/home.json）
  reports.py                 # 日報、週報、月報產生器
  export_ai_pack.py          # 產生精簡 AI 摘要（site/data/ai_digest.md）並可原地同步至 Google Drive
  run_all.py                 # 主程式入口
data/                        # 壓縮後的歷史原始檔與狀態（讓每日執行只需增量抓取）
site/                        # 靜態網頁與產出的 JSON / ai_digest.md（部署到 GitHub Pages）
AGENTS.md                    # AI 代理省 Token 讀取規則與雲端實戰包對照
../.github/workflows/house-prices.yml  # 每天台灣時間 05:37 自動更新並部署，15:47 補跑一次
```

## 本機執行

```bash
python3 scripts/run_all.py           # 抓最新資料、產生網頁資料與 site/data/ai_digest.md
python3 scripts/run_all.py --offline # 僅用既有 raw 資料重算
python3 scripts/build_pages.py       # 只重建靜態頁（第一次 clone 後預覽前先執行）
(cd scripts && python3 -m unittest)
python3 -m http.server -d site 8080  # 只預覽房市站；整個網站用上層的 scripts/build-site.py
```

## AI 省 Token 摘要與 Google AI Pro 雲端連動

- **省 Token 快取摘要**：每次 `run_all.py` 會自動產出精簡的 `site/data/ai_digest.md`（約 4 KB），配合 [`AGENTS.md`](AGENTS.md)，讓 Antigravity 分析時優先只讀 1 份摘要檔、不必掃描 300 KB+ 原始 JSON 或重抓實價。
- **同步至 Google Drive（NotebookLM / Sheets `=AI()` / Docs）**：
  ```bash
  python3 scripts/export_ai_pack.py                # 僅重建 site/data/ai_digest.md
  python3 scripts/export_ai_pack.py --sync-drive   # 原地覆蓋更新 Google Drive 內的 Docs/Sheets（保留連結與 NotebookLM 同步）
  python3 scripts/export_ai_pack.py --backup-drive # 打包歷史實價原始檔上傳至 Google One 5 TB 備份資料夾
  ```

## 自訂設定

編輯 [`config.json`](config.json) 即可修改追蹤的建案名稱、開價區間、周邊路段關鍵字、新聞關鍵字或新增央行政策事件。

## 資料限制

實價登錄季檔是發布當時的快照，之後才發生的解約不一定會補登。本站的解約筆數會低估，因此不列入溫度計計分。
