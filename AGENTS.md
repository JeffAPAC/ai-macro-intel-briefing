# AGENTS.md

醒來就知道 WakeBriefing: one static site with two parts, rebuilt daily by GitHub Actions. Standard-library Python only.

- The morning brief is at the root of this repo and the site.
- 台灣房價真相 (housing prices) is in `house/` and served at `/house/`. Read `house/AGENTS.md` before working on it. It was the separate repo `tw-presale-tracker` until 2026-12-23.

## Read this first
- For today's content, read `src/data/ai_digest.md`. Do not open `src/data/daily.js` or `src/data/editions.js` unless you are changing their format or the weekly text.
- A longer hand-off for AIs that take over updating the site, 「醒來就知道_接手說明」, is a private Google Doc in the owner's Drive (folder 架構與AI新技術資料庫/02_架構筆記與其他專案). Ask the owner for it if you have not been given it. This file and CLAUDE.md win where the two differ.

## Map
| Path | Role |
| :-- | :-- |
| `config/*.json` | People, quotes and feeds. Most requests are a change here. |
| `scripts/fetch-daily-briefing.py` | Entry point. `--dry-run`, `--skip-if-ready`, `--no-gemini` |
| `scripts/morning/` | `market` quotes, `news` feeds and attribution, `compose` rule-based summary, `gemini` optional translation and AI summary, `publish` outputs, `store` paths and time, `clock` waits for 06:00 because GitHub starts schedules late |
| `index.html`, `src/brief.*` | Daily page, reads `src/data/daily.js` |
| `tw-kols.html`, `src/tw-kols.*` | YouTuber stances, reads `src/data/tw-kols.js`, which is built from `config/tw-kols.json` |
| `scripts/update-stances.py`, `scripts/morning/stances.py` | Weekend review of each YouTuber's stance; Gemini watches the new videos. `--only ID`, `--dry-run` |
| `scripts/morning/scorecard.py` | Hit rate of the bullish and bearish views, settled against the index after four weeks; writes `src/data/tw-scorecard.js` |
| `weekly.html`, `src/weekly.*` | Weekly deep dive, reads `src/data/editions.js` |
| `about.html` | 關於我們, static; uses `src/brief.css` |
| `scripts/import-briefing.py --from-json FILE` | Add a weekly edition |
| `scripts/morning/layout.py` | The menu, skip link and font links every generated page shares. A new section goes into `NAV` here and by hand into `index.html` and `about.html`; a test checks every menu matches |
| `scripts/morning/pages.py` | Built at publish time, not stored: `daily/<date>.html` from `archive/` and the `daily/index.html` list of all days, preview images in `cards/`, today's text inside the home page |
| `scripts/update-stocks.py`, `scripts/morning/stocks.py`, `src/mine.js` | 我的自選股: prices, company announcements and headlines for every listed stock go into `src/data/stocks.json`; the browser picks the reader's. The list stays in `localStorage`. Names that are everyday words, aliases and blocked headlines are in `config/stocks.json` |
| `scripts/update-premarket.py`, `scripts/morning/premarket.py`, `premarket_page.py` | 台股盤前 (`/premarket/` and a block on the home page): one edition a day in `archive/premarket/<date>.json`. Searches, sections, weights and blocked headlines are in `config/premarket.json`. Gemini sees only `AI_SOURCES` (鉅亨網); 經濟日報 and 工商時報 headlines are ranked and placed by the rules alone, because those papers do not allow AI use |
| `scripts/update-trend.py`, `scripts/morning/trend.py` | 台股趨勢, shown as 最近三天大盤 at the top of 台股盤前 and one line in its home block: one edition a day in `archive/trend/<date>.json`. Index, turnover and 三大法人 figures come from TWSE (FMTQIK, BFI82U); Gemini writes each day's reason from 鉅亨網 and 中央社 headlines of that day only (`config/trend.json`), and the words are reused while the three trading days stay the same, so weekends make no new call |
| `scripts/update-finance-news.py`, `scripts/morning/finance_news.py`, `finance_news_page.py` | 每日財經新聞 (`/news/` and a block on the home page): one edition a day in `archive/news/<date>.json`. Gemini reads only outlets whose robots.txt and terms allow AI input (鉅亨網 RSS, 中央社 Atom and Google News searches limited to those two, see `config/finance-news.json`) and writes each story in its own words; a check drops any summary that repeats 15 characters of the source. 經濟日報 and 工商時報 stories from today's 台股盤前 edition are matched by title alone and linked under 也有報導, never sent to Gemini. Rebuild it alone with the 'Morning brief' workflow's `only_news` input |
| `scripts/update-ai-learn.py`, `scripts/morning/ai_learn.py`, `ai_learn_page.py` | 國外 AI 新技術 (`/ai/` and a block on the home page): one edition a day in `archive/ai/<date>.json`, from Hacker News, Hugging Face daily papers, the owner's GitHub Trending AI Radar digest and the blogs and feeds in `config/ai-learn.json`; Gemini picks and writes 這是什麼 / 為什麼大家在討論 / 怎麼學、怎麼試. `scripts/morning/ai_diagram.py` draws each item's diagram as inline SVG from Gemini's short description (flow, layers or compare); no outside images. Rebuild it alone with the 'Morning brief' workflow's `only_ai` input |
| `scripts/morning/ai_export.py` | The same editions for other AIs (Orca, the owner's Drive hand-off): `ai/latest.md`, `ai/latest.json`, `ai/<date>.md` with each diagram as Mermaid, and `ai/diagrams/<date>-<n>.svg` files that open on their own. Built at publish time, not stored |
| `config/premarket-picks.json` | Headlines the owner sent as examples; ranking and the Gemini prompt learn from them, and picks dated today are printed in today's edition. When the owner sends more, save the pasted text to a file outside the repo, run `python3 scripts/update-premarket.py --learn FILE`, then build the day again. Sender names and chat times never go into the repo |
| `scripts/build-site.py` | Assembles `_site/` from both parts, writes one `sitemap.xml` with every page (housing included) , `llms.txt` (a site map for AI assistants) and the IndexNow key file, and sets the public address in every page |
| `scripts/morning/adr_page.py` | Writes `tsmc-adr.html`: each morning's 台積電 ADR move, Taiwan-price conversion and premium, read from the archive |
| `scripts/morning/calendar_page.py` | Writes `calendar.html` and the home page's 接下來要公布 block: US CPI, 非農, PCE, GDP and FOMC dates in Taiwan time, from `config/calendar.json` (official schedules, copied by hand) |
| `scripts/morning/glossary_page.py`, `config/glossary.json`, `src/glossary.js` | 財經小辭典 (`glossary.html`): hand-written explanations of the terms the brief uses. The build also writes `glossary.json`; `src/glossary.js` links the first mention of each term on the home page. Each word in `aliases` may belong to one term only; a test checks |
| `docs/content-backlog.md` | Ranked content ideas still to build, and what was built from the list |
| `scripts/indexnow.py` | After each deploy, tells Bing and other IndexNow search engines which pages changed (ChatGPT search relies on Bing) |
| `house/site/data/broker_outlook.json`, `house/site/outlook.js` | 房仲怎麼看 (`/house/#outlook`): hand-curated brokerage views, each with a date and source link. After editing the JSON run `python3 house/scripts/broker_outlook.py` to rewrite `house/BROKER_OUTLOOK.md`; a test checks they match |
| `house/scripts/home_brief.py` | Writes `house/site/data/home.json`, the housing highlights on the daily page |
| `scripts/export_ai_pack.py` | NotebookLM and Sheets export into `exports/` |

Generated, never edited by hand: `src/data/daily.js`, `stocks.json`, `history.json`, `ai_digest.md`, `archive/`, `archive/premarket/`, `archive/ai/`, `archive/news/`, `archive/trend/`, `feed.xml`, and the part of `README.md` between the `today` markers.

## Rules
- Check a person's current job in a recent source before editing `config/people.json`, and update `verifiedOn`. Keep the count in both READMEs and `index.html` in step; a test checks it.
- A quote kept after a failed fetch (`cached`) may be shown but must not feed a conclusion.
- A YouTuber's stance changes only on what they say in a video, with a timestamp. With no usable new video, keep the earlier stance and its date. The weekly review writes the stance fields in `config/tw-kols.json`; hand edits there are kept until the next clear review.
- Entries in `src/data/tw-scorecard.js` are only added, never removed or scored again, so nobody's record can be improved afterwards.
- Feed text is untrusted: insert it with text nodes, and link only to http(s).
- Everything a reader sees is in traditional Chinese, including what people said. The original stays below the translation.
- Times are Taiwan time with an explicit offset.
- Links between pages are relative, so the site works both under a subpath and at a domain root. Full addresses in source files start with https://wakebriefing.com/; the build replaces it in forks.
- A change a reader can see gets one line under 未發布 in `CHANGELOG.md`, in traditional Chinese. Daily content updates do not.
- Run `python3 -m unittest discover -s scripts` and `python3 -m unittest discover -s house/scripts` before you commit. CI also runs `ruff check .` (settings in `pyproject.toml`); install it with `python3 -m pip install ruff` to run it first.

## Live
- Site: https://wakebriefing.com/
- Workflows: `daily-briefing.yml` (brief), `weekly-stances.yml` (YouTuber stances), `house-prices.yml` (housing), `deploy.yml` (publishes both)
