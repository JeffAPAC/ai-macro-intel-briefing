# Content backlog

Ideas for making wakebriefing.com worth opening every morning and easier to find in Google and AI search.
Ranked from a study of well-known briefings (Axios Markets/Macro, Finimize, Exec Sum, Morning Brew, Robinhood Snacks,
MacroMicro MM Daily, 經濟日報「五件財經大事搶先看」, 游庭皓 財經皓角, 財報狗, Mr.Market 市場先生) on 2026-12-24.
Take the top open item, build it, test it, merge, and mark it done here with the PR number.

Rules for every item: official or exchange data over AI-written claims; Python standard library only;
keep the Search Console tag in index.html, robots.txt, sitemap.xml, llms.txt and the IndexNow ping working.

## Done

- 台積電 ADR 今天 page (`tsmc-adr.html`), PR #24.
- 財經行事曆 (`calendar.html`) and the home page's 接下來要公布 block: US CPI, 非農, PCE, GDP, FOMC in Taiwan time,
  from `config/calendar.json`. Add Taiwan dates (央行理監事會 usually in March, June, September and December;
  主計總處 GDP and CPI) once the official 2027 dates are published, and the next year's US dates each December.

- 財經小辭典 (`glossary.html`, terms linked from the home page), from a 2026-12-25 study of Taiwanese finance media
  (MoneyDJ 財經知識庫: a term reference next to the news). Covers part of item 7 below; longer explainers can grow
  from the glossary entries. A read-aloud button (聽晨報) was tried and removed on 2026-12-26 at the owner's request.

## Ideas from the Taiwanese finance media study (2026-12-25), not yet built

- 利多／利空 split for 台股盤前, like 工商時報's daily 「盤前掃描」. Belongs to the premarket owner.
- Numbered 「五件事」 list on day pages with dated titles, like 經濟日報 (same as item 5 below).
- A once-a-year ranking or survey built from our own data (天下 2000 大, 今周刊 評鑑 style), e.g. YouTuber hit rates.
- 數字說話 style single chart (天下 數據圖表), same as item 3 below.

## Open, best first

1. **Yesterday's numbers: actual vs. previous.** On the morning after a calendar release, show the official figure
   next to the previous one (BLS, BEA, FRED). Closes the loop on 接下來要公布. Free consensus forecasts are hard to
   find, so show the previous value only.
2. **Taiwan pre-open numbers.** 三大法人買賣超, 外資台指期未平倉, 融資餘額, 台指期夜盤, from TWSE, TPEx and TAIFEX open
   data. Belongs with 台股盤前, which another thread owns (`scripts/morning/premarket*.py`): coordinate before editing.
3. **One fixed daily chart.** For example the 30-day 台積電 ADR premium or the US 10-year yield, drawn as an SVG from
   data already in `archive/` and the history file. Good for Google Images and Discover.
4. **今日一個數字.** One number picked by a rule (the biggest move among tracked assets), at the top of each day page.
5. **Numbered key points and a fixed dated title on day pages**, like 「12/24（四）醒來就知道：…」 with 3 to 5 points,
   so date searches such as 「12月24日 美股」 land on the right page.
6. **One line of 為什麼重要 under each key number** (the Axios and Finimize pattern). Keep it tied to the number.
7. **Evergreen explainers** in the 市場先生 style: 台積電 ADR 溢價是什麼、CPI 是什麼、FOMC 點陣圖怎麼看,
   each with live numbers from the site. Needs careful writing once.
8. **Monthly revenue tracker** for big Taiwan stocks around the 10th of each month (MOPS/TWSE open data).
9. **Weekly page: last week's recap plus next week's calendar**, built from 1 and the calendar.
10. **Show reading time** (「3 分鐘看完」) at the top of each brief, the way Robinhood Snacks and Axios do.
