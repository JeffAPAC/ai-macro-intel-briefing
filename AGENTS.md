# AGENTS.md

AI 總經晨報: a static page, rebuilt every morning by GitHub Actions. Standard-library Python, no build step.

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
| `scripts/export_ai_pack.py` | NotebookLM and Sheets export into `exports/` |

Generated, never edited by hand: `src/data/daily.js`, `history.json`, `ai_digest.md`, `archive/`, `feed.xml`.

## Rules
- Check a person's current job in a recent source before editing `config/people.json`, and update `verifiedOn`. Keep the count in both READMEs and `index.html` in step; a test checks it.
- A quote kept after a failed fetch (`cached`) may be shown but must not feed a conclusion.
- Feed text is untrusted: insert it with text nodes, and link only to http(s).
- Everything a reader sees is in traditional Chinese, including what people said. The original stays below the translation.
- Times are Taiwan time with an explicit offset.
- Run `python3 -m unittest discover -s scripts` before you commit.

## Live
- Site: https://jeffapac.github.io/ai-macro-intel-briefing/
- Workflow: `.github/workflows/daily-briefing.yml`
