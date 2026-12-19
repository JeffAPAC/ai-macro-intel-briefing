# AGENTS.md — Global AI & Macro Intelligence Briefing

## Token-Saving Reading Rule
1. Always read `src/data/ai_digest.md` FIRST in a single `view_file` call before opening `src/data/briefing.js`.
2. Only inspect `src/data/briefing.js` when editing edition content, chart datasets, or source citations.

## Daily Update & Archive Workflow
- **Automated Daily Update (GitHub Actions)**: `.github/workflows/daily-briefing.yml` runs every day at `08:00 TST` (`00:00 UTC`) via `python3 scripts/fetch-daily-briefing.py` and auto-deploys to GitHub Pages.
  - **Default Zero-Key Mode**: Fetches 12 global cross-asset quotes (Yahoo Finance / CoinGecko) + 4-pillar news & YouTube creator RSS feeds (`AI Explained`, `Matt Wolfe`, `Dwarkesh Patel`), updates divergence alerts and `ai_digest.md`.
  - **Optional Gemini Mode**: When `GEMINI_API_KEY` is configured in GitHub Repo Secrets, automatically generates a structured Traditional Chinese daily synthesis banner (`dailySynthesis`) using `gemini-2.5-flash`.
- **Dry-Run / Offline Check**:
  ```bash
  python3 scripts/fetch-daily-briefing.py --dry-run
  python3 scripts/fetch-daily-briefing.py --offline
  ```
- **Import a New Full Deep Briefing Edition**:
  ```bash
  python3 scripts/import-briefing.py --from-json path/to/new-edition.json
  ```
- **Export Google AI Pro Pack (NotebookLM HTML + Sheets `=AI()` CSV + JSON Backup)**:
  ```bash
  python3 scripts/export_ai_pack.py
  ```

## Live URLs & Architecture
- **Live GitHub Pages**: `https://jeffapac.github.io/ai-macro-intel-briefing/`
- **GitHub Repository**: `JeffAPAC/ai-macro-intel-briefing`
- **Architecture**: Zero-build static editorial web edition (`index.html` + `src/styles.css` + `src/data/briefing.js` + `src/app.js` + `assets/*.jpg`).
- **Local Verification**: `python3 -m http.server 8080`
