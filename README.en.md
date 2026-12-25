# WakeBriefing (醒來就知道)

**Wake up knowing what happened overnight.**

Trump posts at 2 a.m., Jensen Huang gives an interview, the Fed talks, Wall Street closes. If you live in Taiwan, all of it happens while you sleep. This project turns the night into one page every morning. The page itself is in Traditional Chinese.

[![Morning brief](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/daily-briefing.yml/badge.svg)](https://github.com/JeffAPAC/ai-macro-intel-briefing/actions/workflows/daily-briefing.yml)
[![GitHub stars](https://img.shields.io/github/stars/JeffAPAC/ai-macro-intel-briefing?style=flat&color=b94a14)](https://github.com/JeffAPAC/ai-macro-intel-briefing/stargazers)
[![MIT license](https://img.shields.io/badge/license-MIT-0c7551)](LICENSE)
![No server, no packages](https://img.shields.io/badge/no%20server-no%20packages-1c2a5c)

### [Open today's brief](https://wakebriefing.com/) · [Taiwan housing prices](https://wakebriefing.com/house/) · [What brokers expect for 2027](house/BROKER_OUTLOOK.md) · [RSS](https://wakebriefing.com/feed.xml) · [中文說明](README.md)

[![The daily page: headline on the left, key numbers on the right, a timeline of the night below](docs/screenshot.jpg)](https://wakebriefing.com/)

## What is on the page

- **Last night in one paragraph:** read this and you are caught up. Beside it, a heat map shows stocks, the TSMC ADR, currencies, gold, and Bitcoin at a glance.
- **My stocks:** type a code or name to see the news, company filings, and closing price of your own Taiwan or US stocks first. The list stays in your browser.
- **While you slept:** a timeline from 6 p.m. to 8 a.m. Taiwan time, with US trading hours marked.
- **Who spoke:** 28 people who move markets, from Trump, Musk, and Huang to Nadella, Altman, Warsh, and C.C. Wei. The page separates original posts, statements, and general coverage.
- **Markets:** 20 quotes with one-month trends.
- **Housing:** same-project price change, mortgage rate, latest policy, and housing news in Taiwan, with a [full lookup site](house/README.md) under `/house/`.
- **What brokers expect:** Taiwan's large brokerages (Yungching, Sinyi, HB Housing, Taiwan Realty, Century 21, CTBC Realty) and broker associations on prices, volume, presale, and resale homes for 2026 and 2027, side by side, each line with its date and source, plus a check of last year's forecasts. In Chinese: [`house/BROKER_OUTLOOK.md`](house/BROKER_OUTLOOK.md).
- **Before the Taiwan open:** some 25 headlines on the market, policy, supply chains, and companies at [`/premarket/`](https://wakebriefing.com/premarket/), with the last move of each stock they name.
- **News:** duplicate coverage is merged, and stories carried by more outlets rank higher.

Every day has its own page with a preview image, ready to share. The plain text of past days is in [`archive/`](archive).

## Make your own

You need no server, packages, or API key.

1. Fork this repository.
2. Open **Actions** and enable workflows. GitHub turns schedules off in forks.
3. In **Settings → Pages**, set the source to **GitHub Actions**.
4. Run **Actions → Morning brief → Run workflow** once.

Change who and what you follow in [`config/people.json`](config/people.json), [`config/markets.json`](config/markets.json), and [`config/feeds.json`](config/feeds.json). Page addresses are set to yours when the site is published.

Optionally, add a `GEMINI_API_KEY` secret and Gemini writes the summary and translates English headlines. Without it, fixed rules write a summary that lists facts but not reasons.

## Limits

- The brief is built at 6 a.m. Taiwan time. GitHub can start scheduled jobs hours late, so starts are queued from the afternoon before and the first one waits for 6 a.m. If none arrives in time, the brief is late. The page shows when it was really updated.
- X has no free read access, so Musk's statements come from news coverage.
- Statements are detected by the verbs in a headline, so some are mislabeled. Check the source before you quote one.
- Quotes can be delayed. A quote that could not be refreshed is labeled and is never used to draw a conclusion.

This is not investment advice. Headlines belong to their publishers. The code is under the [MIT license](LICENSE).

## Contributing

Send a new forecast with its source through the [broker view form](https://github.com/JeffAPAC/ai-macro-intel-briefing/issues/new?template=broker-view.yml), suggest a person to follow, or report a wrong translation. Code changes: see [`CONTRIBUTING.md`](CONTRIBUTING.md). Please follow the [code of conduct](CODE_OF_CONDUCT.md), and report security problems privately as described in [`SECURITY.md`](SECURITY.md).

## Related

- [GitHub Trending AI Radar](https://github.com/JeffAPAC/github-trending-ai-radar): the AI repositories rising on GitHub each day, with a seven-dimension project fit analysis.

## License

[MIT](LICENSE). If the brief saves you time in the morning, a ⭐ helps other early risers find it.
