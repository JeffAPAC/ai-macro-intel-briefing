<div align="center">

# 醒來就知道 WakeBriefing

**一覺醒來，隔夜美股、名人發言、台股盤前、AI 新技術與台灣房市一次看完。**

[![Morning brief](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/daily-briefing.yml/badge.svg)](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/daily-briefing.yml)
[![Deploy site](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/deploy.yml/badge.svg)](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/deploy.yml)
[![House prices](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/house-prices.yml/badge.svg)](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/house-prices.yml)
[![License](https://img.shields.io/github/license/JeffAPAC/ai-macro-intel-briefing)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/JeffAPAC/ai-macro-intel-briefing?style=flat)](https://github.com/JeffAPAC/ai-macro-intel-briefing/stargazers)

### [打開今天的晨報（wakebriefing.com）](https://wakebriefing.com/)

[台股盤前](https://wakebriefing.com/premarket/) · [每日財經新聞](https://wakebriefing.com/news/) · [國外 AI 新技術](https://wakebriefing.com/ai/) · [台積電 ADR](https://wakebriefing.com/tsmc-adr.html) · [財經行事曆](https://wakebriefing.com/calendar.html) · [台灣房價真相](https://wakebriefing.com/house/) · [財經 YouTuber 多空圖](https://wakebriefing.com/tw-kols.html) · [財經小辭典](https://wakebriefing.com/glossary.html) · [RSS 訂閱](https://wakebriefing.com/feed.xml) · [English](README.en.md)

[![晨報首頁：左邊是標題和昨晚總結，右邊是行情色塊，下面是昨晚的時間軸](docs/screenshot.jpg)](https://wakebriefing.com/)

</div>

---

## 今天的晨報

<!-- today -->
**2026-12-29｜川普稱聯準會為最危險敵人並讓晶片出口限制法案生效**

美國總統川普公開批評聯準會是比中俄更危險的敵人並要求降息，同時他決定不簽署晶片出口限制法案，任其自行生效，並指該法案損害美中關係且危及台灣。此外，新加坡起訴業者違規轉移輝達晶片伺服器，OpenAI的11月營收也傳出未達標。台灣方面，00929 ETF換股增台積電刪鴻海。12月29日美股標普500下跌0.16%，那斯達克下跌0.38%，道瓊下跌0.11%，費城半導體上漲0.84%。

| 標普 500 | 那斯達克 | 費城半導體 | 輝達 | 台積電 ADR | 台股加權 |
| :-: | :-: | :-: | :-: | :-: | :-: |
| 🟢 -0.16% | 🟢 -0.38% | 🔴 +0.84% | 🔴 +0.01% | 🟢 -0.02% | 🔴 +1.61% |

<sub>台股習慣：紅漲綠跌</sub>

[看今天的完整內容](https://wakebriefing.com/daily/2026-12-29.html)
<!-- /today -->

## 為什麼做這個

美股在台灣半夜開盤，川普發文、黃仁勳受訪、聯準會放話，影響隔天台股的消息幾乎都在睡覺時發生。早上醒來往往得在 X、新聞 App、財經 YouTube 與群組之間來回翻，還分不清哪句是本人說的、哪句是記者轉述。

**醒來就知道（WakeBriefing）** 用零第三方套件的純 Python 標準函式庫與靜態網頁，每天透過 GitHub Actions 自動把隔夜市場、台股盤前、國外 AI 技術動態與台灣房市整理成可分享的靜態網站，所有程式與設定全部開源，Fork 一份就能換成自己追蹤的人物、新聞與市場。

| | 自己滑 App 和社群 | 付費財經電子報 | 醒來就知道 |
| :-- | :-- | :-- | :-- |
| 閱讀時間 | 看你滑多久 | 一整封長信 | 先看一段總結，想深入再點 |
| 區分本人發言與轉述 | 很難 | 視編輯而定 | 每則標明類別並附原文連結 |
| 美股、台股、AI、房市一起看 | 得切換多個網站 | 通常只涵蓋單一主題 | 同一個網站一次看完 |
| 費用與部署 | 免費但耗時 | 每月付費 | 免費、開源、GitHub Pages 自動運作 |
| 可否客製化 | 不行 | 不行 | Fork 改 `config/*.json` 即可 |

## 功能一覽

### 每日晨報（首頁與 `/daily/`）

- **昨晚總結與行情色塊**：最上方一段話掌握昨晚重點；右側色塊一眼看懂美股、台積電 ADR、匯率、黃金與比特幣漲跌，支援切換台股紅漲綠跌或美股綠漲紅跌。
- **你睡著的時候**：台灣時間昨晚 18:00 至隔天早上 08:00 的事件時間軸，標出美股開盤時段。
- **誰說話了**：追蹤 28 位影響市場的人物，區分「本人貼文」、「發言」與「相關報導」，每則附原文連結。
- **跨市場行情**：20 項跨市場報價與近一個月走勢；若抓不到新報價會標明延遲，且不拿舊值下結論。
- **我的自選股**：輸入代號或名稱（支援上市、上櫃、ETF 與 30 檔常見美股），優先顯示自選股新聞、公司公告與收盤價，名單只存在本機瀏覽器 `localStorage`。
- **新聞聚合與每日存檔**：同一事件的報導自動合併並依報導家數排序；每天皆有獨立頁面、自動產生的分享預覽圖（`cards/`）、[`archive/`](archive) 文字存檔與 [RSS 訂閱](https://wakebriefing.com/feed.xml)。

### 台股與總經專頁

- **台股盤前與最近三天大盤（[`/premarket/`](https://wakebriefing.com/premarket/)）**：開盤前整理大盤、國際、產業、個股新聞並標出提及個股的前一日漲跌；頂部「最近三天大盤」列出近三個交易日加權指數、成交金額、三大法人買賣超（證交所資料）與漲跌原因。
- **每日財經新聞（[`/news/`](https://wakebriefing.com/news/)）**：精選過去 24 小時台灣與國際重要財經新聞，以自有文字寫出重點摘要與「為什麼重要」，並附上同題其他媒體連結。
- **台積電 ADR 專頁（[`tsmc-adr.html`](https://wakebriefing.com/tsmc-adr.html)）**：整理每日台積電 ADR 漲跌、換算台股價格與折溢價。
- **財經行事曆（[`calendar.html`](https://wakebriefing.com/calendar.html)）**：美國 CPI、非農、PCE、GDP 與 FOMC 公布時間（已換算為台灣時間），首頁同步預告近期事件。
- **財經小辭典（[`glossary.html`](https://wakebriefing.com/glossary.html)）**：19 個晨報常用財經名詞的白話說明；首頁首次出現名詞時自動加上提示連結。

### AI 新技術、深度分析與財經 YouTuber

- **國外 AI 新技術（[`/ai/`](https://wakebriefing.com/ai/)）**：每日從 Hacker News、Hugging Face 每日論文、GitHub Trending AI Radar 與國外 AI 部落格挑選值得學習的新技術，寫出「這是什麼、為什麼大家在討論、怎麼學、怎麼試」，並自動繪製 inline SVG 架構／流程圖；同時提供 `/ai/latest.md`、`/ai/latest.json` 與獨立 SVG 給其他 AI 讀取。
- **財經 YouTuber 多空圖與勝率（[`tw-kols.html`](https://wakebriefing.com/tw-kols.html)）**：每日更新 10 個台灣財經 YouTube 頻道最新影片，每週末依新影片更新多空立場，並在四週後對照大盤結算看多／看空勝率（記錄於 `src/data/tw-scorecard.js`，只增不改）。
- **每週深度（[`weekly.html`](https://wakebriefing.com/weekly.html)）**：長篇專題分析，附可逐筆查證的資料來源。

### 台灣房價真相（[`/house/`](https://wakebriefing.com/house/)）

- **實價登錄與預算找房**：整合內政部實價登錄、各區行情靜態頁、建案排行、預算找房、買房真相專題、中研硯／南港預售追蹤、央行利率政策與房市新聞，詳見 [`house/README.md`](house/README.md)。
- **房仲怎麼看 2026、2027**：並排比較永慶、信義、住商、台灣房屋、21世紀、中信房屋與房仲公會對房價、成交量、預售與中古屋的預測，並附上 2026 年對答案與原文連結；可看[互動版](https://wakebriefing.com/house/#outlook)或直接讀 [`house/BROKER_OUTLOOK.md`](house/BROKER_OUTLOOK.md)。

### AI 助理友善輸出

- 精簡版晨報摘要：[`src/data/ai_digest.md`](src/data/ai_digest.md)（給 AI 助理省 Token 閱讀）。
- 建置時自動產出全站 `sitemap.xml`、`llms.txt`，並支援透過 `scripts/export_ai_pack.py` 匯出 NotebookLM / Google Sheets 格式。

## 快速開始

### 方法一：Fork 到 GitHub Pages（免伺服器、免安裝套件、免 API 金鑰）

GitHub 免費方案即可完整運作：

1. 點擊右上角 **Fork**。
2. 進入你的 repo **Actions** 分頁並啟用 workflows（Fork 後排程預設關閉）。
3. 到 **Settings → Pages**，將 Source 設為 **GitHub Actions**。
4. 回到 **Actions → Morning brief → Run workflow** 手動執行一次，幾分鐘後即可在 `https://你的帳號.github.io/ai-macro-intel-briefing/` 看到網站（所有網址與自訂網域都會在部署時自動替換）。

若不需要台灣房市站，停用 `.github/workflows/house-prices.yml` 即可。

#### 選配：加上 Gemini API 金鑰

未設定金鑰時，晨報由程式依固定規則撰寫（列事實、不翻譯英文標題）；加上免費的 `GEMINI_API_KEY` 後，會啟用 AI 總結、英文標題翻譯，以及每日財經新聞、台股趨勢、國外 AI 新技術與週末 YouTuber 立場整理（若呼叫失敗會自動退回規則版）：

1. 到 [Google AI Studio](https://aistudio.google.com/apikey) 建立金鑰。
2. 到 **Settings → Secrets and variables → Actions → New repository secret**，新增名稱為 `GEMINI_API_KEY` 的 Secret（可選設 Repository variable `GEMINI_MODEL` 指定模型）。

#### 自訂追蹤內容

不需改程式，直接編輯 `config/` 裡的 JSON 即可：

| 設定檔 | 用途 |
| :-- | :-- |
| [`config/people.json`](config/people.json) | 追蹤的人物名單、職稱與中英文搜尋關鍵字 |
| [`config/markets.json`](config/markets.json) | 跨市場報價清單（Yahoo Finance 代號） |
| [`config/feeds.json`](config/feeds.json) | 新聞主題、RSS 來源與過濾規則 |
| [`config/stocks.json`](config/stocks.json) | 自選股：美股清單、公司別名與擋掉的雜訊標題 |
| [`config/premarket.json`](config/premarket.json) | 台股盤前新聞來源、分類與權重 |
| [`config/finance-news.json`](config/finance-news.json) | 每日財經新聞來源與過濾條件 |
| [`config/ai-learn.json`](config/ai-learn.json) | 國外 AI 新技術追蹤的部落格與來源 |
| [`config/tw-kols.json`](config/tw-kols.json) | 台灣財經 YouTube 頻道清單與立場資料 |
| [`config/calendar.json`](config/calendar.json) / [`config/glossary.json`](config/glossary.json) | 美國總經行事曆與財經小辭典條目 |

### 方法二：本機執行與開發

僅需 **Python 3.12+**，無需安裝任何執行期套件：

```bash
git clone https://github.com/JeffAPAC/ai-macro-intel-briefing.git
cd ai-macro-intel-briefing

# 1. 測試抓取並印出今日晨報（不寫檔）
python3 scripts/fetch-daily-briefing.py --dry-run

# 2. 實際產生今日晨報（可選 export GEMINI_API_KEY=...）
python3 scripts/fetch-daily-briefing.py

# 3. 合併晨報與台灣房價真相建置完整網站並在本機預覽
python3 scripts/build-site.py
python3 -m http.server -d _site 8080
```

開啟 `http://localhost:8080` 即可預覽。執行測試與程式碼檢查：

```bash
python3 -m unittest discover -s scripts
python3 -m unittest discover -s house/scripts

# 選用：與 CI 相同的 lint（ruff 僅為開發工具，非執行期相依）
python3 -m pip install ruff
ruff check .
```

## 運作架構

```text
GitHub Actions：Morning brief（每天台灣時間 06:00，提前排隊避免排程延遲）
  ├─ 報價與人物   Yahoo Finance（比特幣以 CoinGecko 備援）、Google 新聞、川普 Truth Social 存檔、聯準會演講
  ├─ 晨報與新聞   每日晨報（src/data/daily.js、archive/、feed.xml、ai_digest.md）
  ├─ 台股與自選   我的自選股（stocks.json）、台股盤前（archive/premarket/）、台股趨勢（archive/trend/）
  └─ 財經與 AI    每日財經新聞（archive/news/）、國外 AI 新技術與 SVG 圖表（archive/ai/）

GitHub Actions：Weekly YouTuber stances（每週末早上）
  └─ 多空立場     檢視 10 個財經 YouTube 頻道新影片並更新立場與四週勝率（tw-kols.js、tw-scorecard.js）

GitHub Actions：House prices（每天台灣時間 05:37 與 15:47）
  └─ 台灣房市     內政部實價登錄、央行利率、房市新聞與各區分析（house/site/data/）

GitHub Actions：Deploy site（資料更新或 push main 後觸發）
  └─ 全站建置     scripts/build-site.py 合併晨報與 /house/、產生靜態頁、預覽圖、sitemap.xml、llms.txt
                 部署至 GitHub Pages 後透過 IndexNow 通知搜尋引擎
```

## 專案結構

```text
.
├── index.html, weekly.html, tw-kols.html, about.html  # 晨報首頁與固定頁面
├── config/                        # 人物、報價、新聞、盤前、AI、行事曆、辭典等 JSON 設定
├── scripts/
│   ├── fetch-daily-briefing.py    # 每日晨報主程式（--dry-run / --skip-if-ready / --no-gemini）
│   ├── update-stocks.py           # 更新自選股股價、公司公告與新聞
│   ├── update-premarket.py        # 產生台股盤前專刊
│   ├── update-trend.py            # 產生最近三天台股趨勢（證交所資料＋新聞歸因）
│   ├── update-finance-news.py     # 產生每日財經新聞
│   ├── update-ai-learn.py         # 產生國外 AI 新技術與 inline SVG 示意圖
│   ├── update-stances.py          # 每週末依新影片更新財經 YouTuber 多空立場
│   ├── build-site.py              # 合併晨報與房市建置 _site/、sitemap.xml、llms.txt
│   ├── indexnow.py                # 部署後通知 Bing 等 IndexNow 搜尋引擎
│   ├── export_ai_pack.py          # 匯出 NotebookLM / Google Sheets 格式檔案
│   ├── import-briefing.py         # 將每週深度 JSON 匯入 src/data/editions.js
│   ├── morning/                   # 晨報核心模組（報價、新聞、排版、各專頁產生器、AI 整理）
│   └── test_*.py                  # 單元測試與全站連結、HTML 結構、SEO 驗證
├── src/                           # 前端 CSS / JS 與自動產出的資料檔（src/data/）
├── archive/                       # 每日存檔（晨報 Markdown、盤前／財經／AI／趨勢 JSON）
├── assets/ & docs/                # 靜態圖示、封面圖、截圖與內容規劃（content-backlog.md）
├── house/                         # 台灣房價真相子站（詳見 house/README.md）
└── .github/workflows/             # daily-briefing、house-prices、weekly-stances、deploy、tests
```

## 追蹤哪 28 位

| 領域 | 人物 |
| :-- | :-- |
| 白宮與政策 | 川普、貝森特（財政部）、盧特尼克（商務部）、葛里爾（貿易代表） |
| 央行 | 華許（聯準會）、拉加德（歐洲央行）、植田和男（日銀）、楊金龍（台灣央行） |
| 晶片 | 黃仁勳（NVIDIA）、蘇姿丰（AMD）、魏哲家（台積電）、陳福陽（博通）、陳立武（英特爾）、梅羅特拉（美光） |
| 雲端與平台 | 馬斯克（Tesla、SpaceX）、納德拉與蘇萊曼（微軟）、皮蔡（Google）、祖克柏（Meta）、賈西（亞馬遜）、特納斯（蘋果）、艾利森（甲骨文） |
| AI 實驗室 | 奧特曼（OpenAI）、阿莫戴（Anthropic）、哈薩比斯（Google DeepMind）、梁文鋒（DeepSeek） |
| 資本 | 戴蒙（摩根大通）、孫正義（軟銀） |

職稱最後查證日為 2026-12-22。若有人異動或想建議新增，歡迎[開 issue](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new/choose)。

## 先知道這些限制

- **更新時間不保證**：每天台灣時間 06:00 開始更新，幾分鐘後上線。因 GitHub Actions 排程常有延遲，程式會提前排隊等待至 06:00 啟動；頁面上方會標明實際更新時間。
- **X 沒有免費讀取方式**：馬斯克的發言來自媒體報導，而非原始貼文。
- **「發言」由標題動詞判斷**：可能出現誤判，引用前請點回原文查證。
- **AI 來源尊重媒體規範**：`robots.txt` 或條款禁止 AI 使用的媒體不送進 Gemini，只由程式依規則排序或附於連結。
- **自選股新聞依標題比對公司名稱**：每天涵蓋成交值前 400 大台股與常見美股，可能漏抓或誤抓；公司公告來自公開資訊觀測站（連不上時改用證交所／櫃買中心資料，會晚一天）。
- **報價可能延遲**：抓不到新報價時會沿用舊值並明確標示，且不拿舊值推論結論。

內容自動彙整自公開來源，新聞標題版權屬原媒體。**本站內容不是投資建議。**

## 一起讓它更好

不會寫程式也能幫忙：

- **補充房仲或專家預測**：看到新的 2027 年房市看法，歡迎透過[這個表單](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new?template=broker-view.yml)附上原文連結。
- **建議追蹤的人物**：使用[人物建議表單](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new?template=person.yml)。
- **回報錯誤**：翻譯錯誤、標錯本人發言、數字或職稱過期，請直接[開 issue](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new/choose)。

程式修改請先閱讀 [`CONTRIBUTING.md`](CONTRIBUTING.md) 與 [`AGENTS.md`](AGENTS.md)；參與討論請遵守[行為準則](CODE_OF_CONDUCT.md)，安全問題請依 [`SECURITY.md`](SECURITY.md) 私下回報，功能變更記錄在 [`CHANGELOG.md`](CHANGELOG.md)。

## 常見問題

<details>
<summary><b>要付錢嗎？要註冊嗎？</b></summary>

都不用。網站免費、無廣告、免登入，自選股名單只存在你的瀏覽器裡。
</details>

<details>
<summary><b>資料從哪裡來？多準？</b></summary>

報價來自 Yahoo Finance（比特幣以 CoinGecko 備援），人物與新聞來自 Google 新聞、官方網站與公開 RSS，台股大盤與法人資料來自證交所，房價來自內政部實價登錄與中央銀行。每則消息皆附原文連結，資料限制見上方「先知道這些限制」。
</details>

<details>
<summary><b>可以改成自己的版本嗎？</b></summary>

可以，程式碼採 MIT 授權。照「快速開始」Fork 並修改 `config/` 裡的 JSON，即可替換追蹤的人物、報價與新聞來源。
</details>

<details>
<summary><b>這是投資建議嗎？</b></summary>

不是。本站僅整理公開資訊，任何投資或購屋決策請自行判斷。
</details>

## 相關專案

- [GitHub Trending AI Radar](https://github.com/JeffAPAC/github-trending-ai-radar)：每天自動整理 GitHub 上竄紅的 AI 開源專案，附七個面向的適配度分析。

## Star 趨勢

[![Star History Chart](https://api.star-history.com/svg?repos=JeffAPAC/ai-macro-intel-briefing&type=Date)](https://star-history.com/#JeffAPAC/ai-macro-intel-briefing&Date)

## 授權

本專案程式碼採 [MIT License](LICENSE) 授權。覺得有幫助的話，歡迎按右上角的 ⭐ Star 或把[今天的晨報](https://wakebriefing.com/)分享給同樣在看盤的朋友。
