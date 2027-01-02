<div align="center">

# WakeBriefing (醒來就知道)

**Wake up knowing what moved global markets, key voices, Taiwan stocks, AI, and housing overnight — zero servers, zero third-party packages.**

[![Morning brief](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/daily-briefing.yml/badge.svg)](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/daily-briefing.yml)
[![Deploy site](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/deploy.yml/badge.svg)](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/deploy.yml)
[![House prices](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/house-prices.yml/badge.svg)](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/house-prices.yml)
[![License](https://img.shields.io/github/license/JeffAPAC/ai-macro-intel-briefing)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/JeffAPAC/ai-macro-intel-briefing?style=flat)](https://github.com/JeffAPAC/ai-macro-intel-briefing/stargazers)

### [Open Today's Brief — wakebriefing.com](https://wakebriefing.com/)

[Taiwan Premarket](https://wakebriefing.com/premarket/) · [Daily Finance News](https://wakebriefing.com/news/) · [Global AI Techniques](https://wakebriefing.com/ai/) · [TSMC ADR](https://wakebriefing.com/tsmc-adr.html) · [Economic Calendar](https://wakebriefing.com/calendar.html) · [Taiwan Housing Prices](https://wakebriefing.com/house/) · [Finance YouTubers](https://wakebriefing.com/tw-kols.html) · [RSS](https://wakebriefing.com/feed.xml) · [中文說明](README.md)

[![The daily page: headline on the left, key numbers on the right, a timeline of the night below](docs/screenshot.jpg)](https://wakebriefing.com/)

</div>

---

Trump posts at 2 a.m., Jensen Huang gives an interview, the Fed speaks, Wall Street closes. If you live in Taiwan, all of it happens while you sleep. **WakeBriefing** turns overnight market moves, statements, Taiwan premarket news, global AI developments, and Taiwan housing data into a static site rebuilt automatically by GitHub Actions using only the Python standard library. The published site is in Traditional Chinese.

## Features

### Daily Morning Brief (Home & `/daily/`)
- **Overnight summary & market heat map:** one concise paragraph up top alongside color-coded tiles for US indices, TSMC ADR, FX, gold, and Bitcoin (supports both Taiwan red-up/green-down and US color conventions).
- **While you slept:** timeline from 18:00 to 08:00 Taiwan time with US trading hours marked.
- **Who spoke:** tracks 28 market-moving figures (policy, central banks, semiconductors, cloud/platforms, AI labs, capital), separating original posts, direct statements, and general press coverage, each linked to the source.
- **Cross-market quotes:** 20 instruments with 1-month sparklines; stale quotes are labeled and excluded from conclusions.
- **My stocks:** type a Taiwan listed/OTC/ETF ticker or one of 30 tracked US tickers to surface stock-specific news, filings, and closing prices. Your watchlist stays locally in browser `localStorage`.
- **Shareable archives:** every day gets a dedicated page, generated preview card (`cards/`), plain-text digest in [`archive/`](archive), and [RSS feed](https://wakebriefing.com/feed.xml).

### Taiwan Market & Macro Pages
- **Taiwan premarket & 3-day TAIEX trend ([`/premarket/`](https://wakebriefing.com/premarket/)):** curated headlines before the 09:00 Taiwan open with prior-day moves for mentioned tickers, topped by a 3-trading-day TAIEX move, turnover, institutional flows (TWSE data), and AI-attributed drivers.
- **Daily finance news ([`/news/`](https://wakebriefing.com/news/)):** top 24-hour Taiwan and global finance stories summarized in original prose with source links and cross-outlet references.
- **TSMC ADR tracker ([`tsmc-adr.html`](https://wakebriefing.com/tsmc-adr.html)):** daily ADR change, implied Taipei share price, and premium/discount.
- **Economic calendar ([`calendar.html`](https://wakebriefing.com/calendar.html)):** official US CPI, NFP, PCE, GDP, and FOMC release dates converted to Taiwan time.
- **Finance glossary ([`glossary.html`](https://wakebriefing.com/glossary.html)):** plain-language explanations of 19 recurring terms, auto-linked on first mention on the home page.

### AI, Deep Dives & Finance YouTubers
- **Global AI techniques ([`/ai/`](https://wakebriefing.com/ai/)):** daily digest of noteworthy AI techniques from Hacker News, Hugging Face daily papers, GitHub Trending AI Radar, and AI blogs, complete with generated inline SVG architecture/flow diagrams and machine-readable exports (`/ai/latest.md`, `/ai/latest.json`).
- **Taiwan finance YouTubers ([`tw-kols.html`](https://wakebriefing.com/tw-kols.html)):** daily video feed for 10 channels, weekend stance reviews, and an append-only 4-week hit-rate scorecard (`src/data/tw-scorecard.js`).
- **Weekly deep dives ([`weekly.html`](https://wakebriefing.com/weekly.html)):** long-form editions with verifiable citations.

### Taiwan Housing Prices ([`/house/`](https://wakebriefing.com/house/))
- **Actual-price lookup & analytics:** built from Taiwan Ministry of the Interior open data, Central Bank mortgage rates, district pages, budget finder, presale rankings, and Nangang / project tracking. See [`house/README.md`](house/README.md).
- **2026–2027 brokerage outlook:** side-by-side forecasts from major Taiwan brokerages and associations with dates, source links, and a check of 2026 calls — available on the [interactive page](https://wakebriefing.com/house/#outlook) or in [`house/BROKER_OUTLOOK.md`](house/BROKER_OUTLOOK.md).

## Quick Start

### Option 1: Fork & Deploy on GitHub Pages (Zero Cost)

No server, third-party packages, or API key required:

1. Click **Fork** in the top right.
2. Open the **Actions** tab in your fork and enable workflows (GitHub disables schedules in forks by default).
3. Go to **Settings → Pages** and set Source to **GitHub Actions**.
4. Run **Actions → Morning brief → Run workflow** once. Your site publishes to `https://<your-username>.github.io/ai-macro-intel-briefing/` with URLs rewritten automatically.

Disable `.github/workflows/house-prices.yml` if you do not need the Taiwan housing section.

- **Customize what you follow:** edit the JSON files under [`config/`](config) (`people.json`, `markets.json`, `feeds.json`, `stocks.json`, `premarket.json`, `finance-news.json`, `ai-learn.json`, `tw-kols.json`, `calendar.json`, `glossary.json`).
- **Optional Gemini summaries & translation:** add a `GEMINI_API_KEY` secret from [Google AI Studio](https://aistudio.google.com/apikey) under **Settings → Secrets and variables → Actions**. Without it, the brief falls back cleanly to a rule-based summary.

### Option 2: Run Locally

Requires **Python 3.12+** (standard library only):

```bash
git clone https://github.com/JeffAPAC/ai-macro-intel-briefing.git
cd ai-macro-intel-briefing

python3 scripts/fetch-daily-briefing.py --dry-run   # fetch and print without writing
python3 scripts/fetch-daily-briefing.py             # generate today's brief
python3 scripts/build-site.py                       # assemble full static site into _site/
python3 -m http.server -d _site 8080                # preview at http://localhost:8080
```

Run tests and optional linting:

```bash
python3 -m unittest discover -s scripts
python3 -m unittest discover -s house/scripts
python3 -m pip install ruff && ruff check .
```

## Project Structure

```text
.
├── index.html, weekly.html, tw-kols.html, about.html  # Static brief pages
├── config/                        # JSON configs (people, markets, feeds, stocks, AI, calendar, glossary, KOLs)
├── scripts/
│   ├── fetch-daily-briefing.py    # Daily brief entrypoint
│   ├── update-stocks.py           # Watchlist prices, filings, and headlines
│   ├── update-premarket.py        # Taiwan premarket edition builder
│   ├── update-trend.py            # 3-day TAIEX trend & institutional flows
│   ├── update-finance-news.py     # Daily finance news builder
│   ├── update-ai-learn.py         # Global AI techniques & inline SVG diagrams
│   ├── update-stances.py          # Weekend YouTuber stance review
│   ├── build-site.py              # Site assembler (_site/, sitemap.xml, llms.txt, preview cards)
│   ├── indexnow.py                # Post-deploy IndexNow ping
│   ├── export_ai_pack.py          # NotebookLM / Google Sheets exporter
│   ├── morning/                   # Core Python modules (standard library only)
│   └── test_*.py                  # Unit tests & full-site HTML/link/SEO checks
├── src/                           # Frontend CSS, JS, and generated data files (src/data/)
├── archive/                       # Daily Markdown & JSON archives
├── assets/ & docs/                # Icons, covers, screenshots, backlog
├── house/                         # Taiwan housing prices sub-site (see house/README.md)
└── .github/workflows/             # daily-briefing, house-prices, weekly-stances, deploy, tests
```

## Limits

- **Schedule timing is best-effort:** built at 06:00 Taiwan time; because GitHub Actions schedules can be delayed by hours, jobs queue early and wait until 06:00. Each page displays its real update timestamp.
- **No free X API:** Musk's statements come from news coverage rather than direct posts.
- **Verb-based attribution:** statement classification uses headline verbs and can misclassify; verify via the linked source before quoting.
- **Respects publisher AI restrictions:** outlets whose `robots.txt` or terms disallow AI ingestion are excluded from Gemini prompts and handled by rule-based ranking/linking only.
- **Delayed quotes:** unrefreshed quotes are marked as cached and never used to draw conclusions.

This project aggregates public information and is **not investment advice**. Headlines belong to their original publishers.

## Contributing

Submit a brokerage forecast via the [broker view form](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new?template=broker-view.yml), suggest a person to track, or report an error. For code contributions see [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`AGENTS.md`](AGENTS.md). Please follow the [Code of Conduct](CODE_OF_CONDUCT.md) and report security issues privately via [`SECURITY.md`](SECURITY.md).

## Related

- [GitHub Trending AI Radar](https://github.com/JeffAPAC/github-trending-ai-radar): daily digest of rising open-source AI repositories with a seven-dimension fit analysis.

## License

[MIT License](LICENSE). If WakeBriefing saves you time in the morning, a ⭐ helps other early risers find it.
