# Salisbury Hockey Club – Stats Site (`salisbury-stats`)

Live site: `https://hockey.dave-hillier.co.uk/` (custom domain in `CNAME`, hosted on GitHub Pages).

## Repository & Data Rules
- **Keep this file updated**: Whenever project rules, automation/schedules, known data caveats, or key UI decisions change on either desktop or laptop, update `GEMINI.md` in the same edit so both devices stay in sync.
- **Code & assets**: `index.html` (single-file frontend + inline CSS/JS), `fetch_stats.py` (England Hockey GMS scraper), `manifest.json`, `icon-192.png`, `icon-512.png`, `.github/workflows/update-stats.yml`.
- **Auto-generated data (`data/`)**: `data/stats.json`, `data/prev_week.json`, `data/seasons.json`, and `data/seasons/*.json` are generated and committed automatically by GitHub Actions (`fetch_stats.py` with secret `EH_API_KEY`). **Do not edit those generated JSON files manually.**
- **Manual overrides (`data/manual_stats.json`)**: Human-maintained overrides/deltas (e.g. Strollers backfill and goal reallocations) applied by `apply_manual_overrides()` in `fetch_stats.py`. Uses `backfillUntil` so manual additions are suppressed from Weekly Movers until that week passes.
- **Git workflow across PCs**: Always **Pull** from `origin` before making or pushing changes so local work stays synced with GitHub Actions `data/` commits and your other machine. Never push stale local `data/` snapshots over newer remote stats.

## Automation & Scheduling
- `.github/workflows/update-stats.yml` runs `fetch_stats.py` on schedule (weekdays + weekends) and via `workflow_dispatch` (which can also be triggered externally, e.g. `cron-job.org`).
- `fetch_stats.py` fetches per-team stats (`/seasons/{sid}/teams/{tid}/playerstatistics`) with `0.5s` pauses, rolls `data/prev_week.json` once per Monday–Sunday UTC week, prunes seasons before `MIN_SEASON_YEAR = 2023` (`2023/24` onwards), and backfills past supported seasons once into `data/seasons/`.

## Product Decisions & Known Data Notes
- **Junior privacy**: `Name Withheld` rows render as `Junior player`; they still count in team totals and Club Leaders (no minimum appearance threshold, no combined-appearances badge).
- **Cards**: Ranked by points (`1` green, `2` yellow, `5` red), with no Sin Bin column.
- **Mobile**: Card list below `700px`; keep the `Sort by` dropdown compact and sync each card's main highlighted number with the active sort metric (`Goals`, `Apps`, `G/App`, `Cards`).
- **Seasonal themes (`index.html`)**: Christmas snow + flying Santa (`1 Dec – 2 Jan`) and St. Patrick's Day Irish twist + Leprechaun/pot of hockey balls (`Fri <= 17 Mar` through `Mon > 17 Mar`).
- **Known external GMS issue — Ladies' 2s (`Salisbury 2`, `women`, `9b55d90a-ea33-4a61-a064-9cfce0701a34`)**: `2023/24` and `2024/25` player stats are in `data/seasons/`, and `2025/26` + `2026/27` standings/fixtures are present, but England Hockey currently publishes `0` player stats and `TEAM DATA CURRENTLY UNAVAILABLE` on match sheets for that team.
