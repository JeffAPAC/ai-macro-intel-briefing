# 醒來就知道 WakeBriefing

**一覺醒來，財經、房市、名人發言一次看完。**

川普半夜發了文、黃仁勳受訪、聯準會放話、美股收盤、台積電 ADR 換算多少。這些事都發生在台灣人睡覺的時候。這個專案每天早上把它們整理成一頁，先看一段總結，想深入再往下讀。

### [打開今天的晨報](https://jeffapac.github.io/ai-macro-intel-briefing/)　·　[台灣房價真相](https://jeffapac.github.io/ai-macro-intel-briefing/house/)　·　[RSS 訂閱](https://jeffapac.github.io/ai-macro-intel-briefing/feed.xml)　·　[English](README.en.md)

[![晨報首頁：今天的標題，下面是昨晚總結，下方是昨晚的時間軸](docs/screenshot.jpg)](https://jeffapac.github.io/ai-macro-intel-briefing/)

## 每天早上你會看到

- **昨晚總結**：最上面一段話，睡醒看這段就夠。旁邊附美股、台積電 ADR 換算台股價、利率與匯率、誰說話了。
- **你睡著的時候**：一條從晚上 6 點到早上 8 點的時間軸，看得出每件事幾點發生、美股當時開盤了沒。
- **誰說話了**：28 位會影響市場的人物。分得出「本人貼文」、「發言」和「相關報導」，每一則都能點回原文。
- **行情**：20 項跨市場報價與近一個月走勢。預設紅漲綠跌，也可以改成美股的綠漲紅跌。
- **房市重點**：同建案房價漲幅、房貸利率、房市溫度、最新政策與房市新聞。
- **新聞**：同一件事的報導會合併，越多家媒體報導排得越前面。
- **每週深度**：另有[一期一期的長篇分析](https://jeffapac.github.io/ai-macro-intel-briefing/weekly.html)，附可逐筆查證的來源。

想查房價，打開[台灣房價真相](https://jeffapac.github.io/ai-macro-intel-briefing/house/)：用實價登錄查各區行情、比較建案、算預算買得到哪裡。說明在 [`house/README.md`](house/README.md)。

過去每一天都留在 [`archive/`](archive)，直接在 GitHub 上就能讀。

## 追蹤哪 28 位

| 領域 | 人物 |
| :-- | :-- |
| 白宮與政策 | 川普、貝森特（財政部）、盧特尼克（商務部）、葛里爾（貿易代表） |
| 央行 | 華許（聯準會）、拉加德（歐洲央行）、植田和男（日銀）、楊金龍（台灣央行） |
| 晶片 | 黃仁勳（NVIDIA）、蘇姿丰（AMD）、魏哲家（台積電）、陳福陽（博通）、陳立武（英特爾）、梅羅特拉（美光） |
| 雲端與平台 | 馬斯克（Tesla、SpaceX）、納德拉與蘇萊曼（微軟）、皮蔡（Google）、祖克柏（Meta）、賈西（亞馬遜）、特納斯（蘋果）、艾利森（甲骨文） |
| AI 實驗室 | 奧特曼（OpenAI）、阿莫戴（Anthropic）、哈薩比斯（Google DeepMind）、梁文鋒（DeepSeek） |
| 資本 | 戴蒙（摩根大通）、孫正義（軟銀） |

職稱最後查證日是 2026 年 12 月 22 日。有人換位子，或你覺得少了誰，[開一個 issue](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new/choose) 告訴我。

## 自己做一份

不用伺服器、不用安裝套件、不用 API 金鑰，GitHub 免費方案就夠。

1. 按右上角 **Fork**。
2. 到你的 repo 的 **Actions** 頁，按下啟用。Fork 來的排程預設是關的。
3. 到 **Settings → Pages**，Source 選 **GitHub Actions**。
4. 回 **Actions → Morning brief → Run workflow** 跑第一次。幾分鐘後，網站就在 `https://你的帳號.github.io/ai-macro-intel-briefing/`。

想換成自己關心的內容，改這三個檔案就好：

| 檔案 | 改什麼 |
| :-- | :-- |
| [`config/people.json`](config/people.json) | 追蹤誰、用什麼關鍵字找 |
| [`config/markets.json`](config/markets.json) | 看哪些報價（Yahoo Finance 代號） |
| [`config/feeds.json`](config/feeds.json) | 新聞主題與 RSS 來源 |

網址會在發布時自動換成你的，設了自訂網域也一樣。不需要房市站的話，把 `.github/workflows/house-prices.yml` 停用就好。

### 建議：讓 AI 寫總結

沒有金鑰時，總結由程式照固定規則寫，只列事實，不會解釋原因，英文新聞也保留原文。加上免費的 Gemini 金鑰之後，總結會說明昨晚發生什麼、為什麼重要，並把英文標題翻成中文。

1. 到 [Google AI Studio](https://aistudio.google.com/apikey) 建立金鑰。
2. 在你的 repo 開 **Settings → Secrets and variables → Actions → New repository secret**，名稱填 `GEMINI_API_KEY`，值貼上金鑰。

它只拿得到標題和報價。如果呼叫失敗，會自動退回規則版。

## 它怎麼運作

```text
GitHub Actions：Morning brief（每天清晨）
  ├─ 報價     Yahoo Finance，比特幣以 CoinGecko 備援
  ├─ 人物     Google 新聞中英文搜尋，加上川普 Truth Social 存檔（只留談到經濟、政策或 AI 的貼文）、聯準會演講
  ├─ 新聞     Google 新聞、OpenAI 與聯準會官網、YouTube 與 Podcast
  └─ 產出     網頁資料、archive/ 每日存檔、feed.xml、ai_digest.md

GitHub Actions：House prices（每天清晨與下午）
  └─ 房市     內政部實價登錄、央行利率、房市新聞，產出在 house/site/data/

兩者完成後都由 Deploy site 組成同一個網站：晨報在首頁，房市在 /house/
```

全部只用 Python 標準函式庫和靜態 HTML。

```bash
python3 scripts/fetch-daily-briefing.py --dry-run   # 抓一次、印出來，不寫檔
python3 scripts/fetch-daily-briefing.py             # 產生今天的晨報
python3 scripts/build-site.py                       # 組成完整網站 _site/
python3 -m http.server -d _site 8080                # 打開 http://localhost:8080
python3 -m unittest discover -s scripts             # 跑測試
```

給 AI 助理讀的精簡版在 [`src/data/ai_digest.md`](src/data/ai_digest.md)。

## 先知道這些限制

- **更新時間不保證。** 排程從台灣時間凌晨 1 點多開始試，目標是早上 7 點半前備好，但 GitHub 忙的時候可能延遲幾小時。頁面上方會寫實際更新時間。
- **X 沒有免費的讀取方式**，所以馬斯克的發言來自媒體報導，不是他的原始貼文。
- **「發言」是用標題裡的動詞判斷的**，會有誤判。引用之前請點回原文。
- **報價可能延遲。** 抓不到新報價時會沿用舊值並標明，也不會拿舊值來下結論。

內容自動彙整自公開來源，新聞標題版權屬原媒體。**這不是投資建議。**

## 授權

程式碼採 [MIT](LICENSE) 授權，歡迎拿去改。覺得有用的話，按一顆星星，讓更多早起的人看到。
