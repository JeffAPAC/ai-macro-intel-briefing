# AGENTS.md

醒來就知道 WakeBriefing: one static site with two parts, rebuilt daily by GitHub Actions. Standard-library Python only.

- The morning brief is at the root of this repo and the site.
- 台灣房價真相 (housing prices) is in `house/` and served at `/house/`. Read `house/AGENTS.md` before working on it. It was the separate repo `tw-presale-tracker` until 2026-12-23.

## Read this first
- For today's content, read `src/data/ai_digest.md`. Do not open `src/data/daily.js` or `src/data/editions.js` unless you are changing their format or the weekly text.

## Map
| Path | Role |
| :-- | :-- |
| `config/*.json` | People, quotes and feeds. Most requests are a change here. |
| `scripts/fetch-daily-briefing.py` | Entry point. `--dry-run`, `--skip-if-ready`, `--no-gemini` |
| `scripts/morning/` | `market` quotes, `news` feeds and attribution, `compose` rule-based summary, `gemini` optional translation and AI summary, `publish` outputs, `store` paths and clock |
| `index.html`, `src/brief.*` | Daily page, reads `src/data/daily.js` |
| `weekly.html`, `src/weekly.*` | Weekly deep dive, reads `src/data/editions.js` |
| `scripts/import-briefing.py --from-json FILE` | Add a weekly edition |
| `scripts/build-site.py` | Assembles `_site/` from both parts and sets the public address in every page |
| `house/scripts/home_brief.py` | Writes `house/site/data/home.json`, the housing highlights on the daily page |
| `scripts/export_ai_pack.py` | NotebookLM and Sheets export into `exports/` |

Generated, never edited by hand: `src/data/daily.js`, `history.json`, `ai_digest.md`, `archive/`, `feed.xml`.

## Rules
- Check a person's current job in a recent source before editing `config/people.json`, and update `verifiedOn`. Keep the count in both READMEs and `index.html` in step; a test checks it.
- A quote kept after a failed fetch (`cached`) may be shown but must not feed a conclusion.
- Feed text is untrusted: insert it with text nodes, and link only to http(s).
- Everything a reader sees is in traditional Chinese, including what people said. The original stays below the translation.
- Times are Taiwan time with an explicit offset.
- Links between pages are relative, so the site works both under a subpath and at a domain root. Full addresses in source files start with the github.io address; the build replaces it.
- Run `python3 -m unittest discover -s scripts` and `python3 -m unittest discover -s house/scripts` before you commit.

## Live
- Site: https://jeffapac.github.io/ai-macro-intel-briefing/
- Workflows: `daily-briefing.yml` (brief), `house-prices.yml` (housing), `deploy.yml` (publishes both)
