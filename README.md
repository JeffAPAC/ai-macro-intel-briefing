# 全球 AI 前沿、權力核心與總體財經情報站（AI & Macro Intel Briefing）

一個零建置步驟（Zero-Build）、部署於 **GitHub Pages** 並搭配 **GitHub Actions 每日 08:00 TST 自動更新**的金融專刊等級圖文互動網頁。首期完整收錄《2026年末關鍵週情報簡報（12/13–12/20）》四大維度深度分析、3 張客製專題插畫、3 組互動量化圖表與 78 筆可驗證原始來源，並於每日自動刷新全球 12 項跨資產報價與四維新聞／YouTube 快訊雷達。

- **線上圖文網頁（GitHub Pages）**：`https://jeffapac.github.io/ai-macro-intel-briefing/`
- **AI 低 Token 速讀摘要**：[`src/data/ai_digest.md`](src/data/ai_digest.md)

---

## 核心特色與圖文架構

1. **每日自動更新：跨資產即時脈動與四維快訊雷達**
   - 透過 [`.github/workflows/daily-briefing.yml`](.github/workflows/daily-briefing.yml) 每天台灣時間 **08:00（UTC 00:00）** 自動執行：
     - 以來源報價時間判斷是否有新值；休市或來源時間未變不當成新報價，同日重跑也不會以缺值清除當天已取得的報價。首頁與摘要顯示本次報價覆蓋；「時間未變」不是抓取失敗。首頁歷史仍以台灣報表日期為準，並非交易所交易日。
     - **預設免費零金鑰模式（Zero-Key）**：零外部 Python 套件依賴，自動抓取 12 項核心跨資產報價（S&P 500、那斯達克、道瓊、費半 SOX、台股加權、台積電 2330、輝達 NVDA、美光 MU、比特幣 BTC、美債 10 年殖利率、美元指數 DXY、美元／台幣）並計算跨資產背離與緊縮警報；同步聚合政策、AI 前沿、總經半導體新聞與頂尖創作者 YouTube RSS（AI Explained、Matt Wolfe、Dwarkesh Patel）。
     - **選用 Gemini 深度綜述模式（`GEMINI_API_KEY`）**：於 Repository **Settings → Secrets and variables → Actions** 新增 `GEMINI_API_KEY` 後，每日排程會額外呼叫 `gemini-2.5-flash` 產出繁體中文「AI 每日即時綜述橫幅（核心張力、3 大重點、風險等級與下一個 24–48h 驗證指標）」。未設定或額度受限時自動降級，排程零中斷。
2. **專刊級圖文版面與 3 組互動量化圖表**
   - 內建「紙本象牙白」與「深色終端」雙主題切換、章節閱讀進度條與期別檔案庫切換器。
   - **Chart 01**：AI 代理規模化躍升（Anthropic 2026/03 → 10 月）與 OpenAI Codex 研究員監督盲區實測（含 33% 隨機基準線）。
   - **Chart 02**：五大央行 12 月政策利率變動（標註 Fed 2027 點陣圖 4.6%）、主要資產單週報酬率背離長條圖（8.09pp 裂口）與美債／美元／外資期貨緊縮警報。
   - **Chart 03**：美國 BIS 12/18 實體清單地理分布（亞太三大樞紐 66.7%）× 輝達 Vera Rubin 200 海外「包租公模式」每 GPU 小時分潤架構。
3. **高互動分析工具**
   - **權力核心訊號過濾器**：依發言人（川普／馬斯克）與訊號標籤（實質政策風向／市場預期管理／產品進度揭露／純粹政治表態）即時篩選。
   - **矽谷 KOL 雙軸觀點切換**：在「主流共識」與「反直覺分歧」之間自由切換或並置比較。
   - **未來 3–6 個月二階效應勝負矩陣**：依「最大受惠者／護城河受侵蝕／反直覺警訊（雙面刃）」即時過濾。
   - **下週觀察指標互動清單**：支援勾選追蹤並以 `localStorage` 本機保存進度。
   - **78 筆可驗證原始來源搜尋索引**：支援關鍵字即時檢索與章節分類篩選。

---

## 專案結構

```text
ai-macro-intel-briefing/
├── .github/workflows/
│   └── daily-briefing.yml        # 每日 08:00 TST 自動更新 + GitHub Pages 自動部署
├── assets/
│   ├── hero-intel-cover.jpg      # 封面專題插畫
│   ├── pillar-ai-oversight.jpg   # AI 代理監督瓶頸插畫
│   └── pillar-compute-geo.jpg    # 亞太算力轉運地緣版圖插畫
├── index.html                    # 零建置靜態圖文主頁
├── src/
│   ├── styles.css                # 金融專刊設計系統（淺色象牙紙本 / 深色終端）
│   ├── app.js                    # 互動圖表、篩選器、期別切換、追蹤清單與來源檢索
│   └── data/
│       ├── briefing.js           # 結構化完整情報資料集（行情＋快訊＋深度期別檔案）
│       └── ai_digest.md          # 自動同步精簡摘要（供 AI 代理低 Token 速讀）
├── scripts/
│   ├── briefing_lib.py           # 共用序列化與 ai_digest.md 生成模組
│   ├── seed_initial_data.py      # 首期 2026-W51 完整資料建置腳本
│   ├── fetch-daily-briefing.py   # 雙模式每日自動更新腳本（零外部依賴）
│   ├── import-briefing.py        # 手動匯入新一期完整深度簡報 JSON 工具
│   └── export_ai_pack.py         # 匯出 NotebookLM HTML、Google Sheets (=AI()) CSV 與備份
├── AGENTS.md
└── README.md
```

---

## 本機預覽與常用指令

```bash
# 啟動靜態預覽伺服器
python3 -m http.server 8080

# 測試每日自動更新（乾跑不寫入檔案）
python3 scripts/fetch-daily-briefing.py --dry-run

# 離線重建精簡摘要 ai_digest.md
python3 scripts/fetch-daily-briefing.py --offline

# 匯出 Google AI Pro / NotebookLM / Sheets 分析包
python3 scripts/export_ai_pack.py
```
