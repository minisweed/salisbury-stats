# Salisbury Hockey Club – Stats Site (`salisbury-stats`)

Live site: `https://hockey.dave-hillier.co.uk/` (custom domain in `CNAME`, hosted on GitHub Pages from `https://github.com/minisweed/salisbury-stats`).

## Cross-PC Sync Rule (Keep This File Up To Date)
- This project lives on a shared NAS (`\\AnnexNAS\Dave\Anti Gravity Projects\salisbury-stats`) and is edited from both a **laptop** and a **desktop PC**.
- **Always update `GEMINI.md` whenever rules, layout/style decisions, data/override logic, or features change**, so sessions on both machines immediately share the same context.
- **Git workflow across PCs**: Always **Pull** from `origin` before making or pushing changes so local work stays synced with GitHub Actions `data/` commits and the other machine. Never overwrite newer remote `data/` JSON files with stale local snapshots.

## Repository & Data Rules
- **Code & assets**: `index.html` (single-file frontend + inline CSS/JS), `sw.js` (offline/instant-load PWA service worker stripping `?_=` query params for `/data/*.json`), `shc-logo.png` (official Salisbury HC 1895 crest used in the header medallion, favicon, broadcast page-transition stinger, and PNG share card exports), `og-card.png` (`1200×630` OpenGraph/Twitter share preview card), `fetch_stats.py` (England Hockey GMS scraper), `manifest.json`, `icon-192.png`, `icon-512.png` (PWA icons generated from `shc-logo.png`), `.github/workflows/update-stats.yml`.
- **Auto-generated data (`data/`)**: `data/stats.json`, `data/prev_week.json`, `data/seasons.json`, and `data/seasons/*.json` are generated and committed automatically by GitHub Actions (`fetch_stats.py` with secret `EH_API_KEY`). **Do not edit those generated JSON files manually.**
- **Manual overrides (`data/manual_stats.json`)**: Human-maintained 2026/27 overrides (currently 14 entries) applied by `apply_manual_overrides()` in `fetch_stats.py`:
  - **Floor overrides (`goals`)**: Used for **Salisbury Strollers** (11 scorers, 37 goals) while GMS match sheets are incomplete; clears incomplete partial GMS apps on topped-up rows so G/App awards aren't skewed, and automatically defers to GMS if GMS goals catch up.
  - **Relative delta adjustments (`appsDelta`, `goalDelta`, `fgDelta`, `pcDelta`, `psDelta`)**: Used for **Men's 1s** goal/appearance reallocations (Oscar Barnes `-2a / -3g`, Andrew Cowling `+1a / +2g`, Ben Malltezi `+1a / +1g`) so live future GMS stats continue adding accurately on top.
  - **`backfillUntil`**: Suppresses initial bulk backfill rows from Weekly Movers (and weekly `+G` / `+A` / `NEW` / rank-change badges) until `prev_week.json` rolls past that date (`2026-12-13` for Strollers/Men's 1s), after which future updates count as normal weekly movers.
  - **2027/28 plan**: All overrides are scoped to `"season": "2026/27"`, so next season `fetch_stats.py` will automatically revert to 100% live GMS data once Strollers log/publish match sheets normally.
  - *(Ladies 2s temporary WTU backfill was removed once England Hockey GMS started publishing their live 2026/27 player stats on 19 Dec 2026.)*

## Automation & Scheduling
- `.github/workflows/update-stats.yml` runs `fetch_stats.py` on schedule (Mon–Fri morning UTC + external weekend triggers via `cron-job.org` calling `workflow_dispatch`).
- `fetch_stats.py` fetches **per-team** player stats (`/seasons/{sid}/teams/{tid}/playerstatistics`, tagged with `"perTeam": true`) with `0.5s` pauses, rolls `data/prev_week.json` once per Monday–Sunday UTC week, caches full-season completed results (`fixturesVersion: 2`, up to `160` results + `36` upcoming over a 3-matchday lookahead) for Team Form Guides, prunes seasons before `MIN_SEASON_YEAR = 2023` (`2023/24` onwards), and backfills past supported seasons into `data/seasons/`.
- `fetch_stats.py` emits a clean GitHub Actions `::error::` annotation and exits immediately (`sys.exit(1)`) on missing/empty `EH_API_KEY` or HTTP `401 Unauthorized`; `.github/workflows/update-stats.yml` uses `actions/checkout@v7`.

## Product Decisions, UI & Style Conventions
- **Naming**: Always write **`Ladies`** with **no trailing apostrophe** (`Ladies`, `Ladies 1s`–`Ladies 6s`), while keeping `Men’s` (`Men’s 1s`–`Men’s 4s`, `Striders`, `Strollers`).
- **Multi-team players & default team**: `stats.json` stores one row per `(player, team)`. Team filter views show only stats for that specific team; Club / Men's / Ladies overall leaderboards combine rows by `memberId`. A player's **default team** (listed first and used in My Season, Club Leaders, Movers, Compare, and History) is the team with the **most appearances** (ties break by senior team order `ord`).
- **Views & features**:
  - Top views: `Players | Teams | League Tables | Results & Fixtures | History`.
  - **Player Card modal**: Clicking any player's name (or "Player card" in My Season) opens their per-team split, lazy-loaded 2023/24–2026/27 career table, and a `↓ Save PNG` (`1080×640` canvas) share card download.
  - **Team Form Guide & Next Match**: Completed results drive a `Last 5` W/D/L strip on the **Teams** tab (desktop `Form` column + mobile card footer + `Recent Form` sort), **League Tables** division headers, and the inline **Team Standing banner** (plus a `Next:` fixture chip). Always coerce string fixture scores with `parseScore()` / `Number(...)` before comparing.
  - **Round-Up & Compare PNG exports**: **Weekly Movers** includes `↓ Save PNG` (`shc-weekly-roundup.png`, `1080×720`) and an enhanced WhatsApp roundup copy (with latest W/D/L results); **Results & Fixtures** adds a team filter dropdown, `Show all` toggle (`16` default), `Copy results`, and `↓ Save PNG` (`shc-results-roundup.png`, `1080×720`); **Compare** adds a `This Season` / `Career (2023–27)` toggle and `↓ Save PNG` (`1080×640`).
  - **Social previews & PWA**: `index.html` includes full OpenGraph / Twitter card tags pointing to `og-card.png` (`1200×630`) and registers `sw.js` (network-first for `/data/*.json` & HTML, stale-while-revalidate for static assets).
  - **League Tables**: Dedicated tab with a quick-jump standings strip and shared-division grouping (e.g. Ladies 3s & 4s in one table), plus an inline **Team Standing banner** (`View league table ↗`) whenever filtering by a team in Players view.
  - **Results & Fixtures badges**: Solid-fill club-themed section tags (`Ladies` solid maroon `#7c2629` + white text; `Men’s` solid club off-white `#e8dadc` + deep maroon `#5a181b` text) with original team names + short division in the subtitle.
- **Visual styling**:
  - Dark maroon theme (`#120b0c`) with a subtle radial maroon header glow, `8px` rounded cards/modals, `6px` buttons/inputs, pill-rounded team chips & League Table jump buttons, and subtle opaque `#1f1416` zebra rows (including sticky rank/player columns).
  - Keep `overflow` open (no `overflow: hidden`) on `.panel`, `.my-card`, `.movers-box`, and active tabs so Christmas snowdrifts (`::before` at `top: -6px`) are never clipped.
  - **Page transitions**: Switching top-level views (`#viewTabs`: `Players`, `Teams`, `League Tables`, `Results & Fixtures`, `History`) plays a 1.05s Sports TV diagonal broadcast stinger (`#tvStinger`, fixed overlay — never clips snowdrifts or sticky columns) featuring `shc-logo.png` and the target view title, respecting `prefers-reduced-motion`.
  - Do **not** add Gold/Silver/Bronze podium badges, Goals-column background tint, or collapse/hide Club Leaders / Section Showdown above the fold.
- **Junior privacy & footer note**: `Name Withheld` rows render as `Junior player`; they still count in team totals and Club Leaders (no minimum appearance threshold, no combined-appearances badge). Footer explains league-only stats and directs missing players to `gms.englandhockey.co.uk` (`My Profile → Consents` → **Opted In**).
- **Cards**: Ranked by points (`1` green, `2` yellow, `5` red), with no Sin Bin column.
- **Mobile**: Card list below `700px`; keep the `Sort by` dropdown compact and sync each card's main highlighted number with the active sort metric (`Goals`, `Apps`, `G/App`, `Cards`). Keep the standard wrapping mobile nav (do not force single-row scroll on `#viewTabs`).
- **Seasonal themes (`index.html`)**: Christmas snow + flying Santa (`1 Dec – 2 Jan`) and St. Patrick's Day Irish twist + Leprechaun/pot of hockey balls (`Fri <= 17 Mar` through `Mon >= 17 Mar`).
- **Resolved GMS issue — Ladies 2s (`Salisbury 2`, `women`, `9b55d90a-ea33-4a61-a064-9cfce0701a34`)**: `2026/27` live GMS player stats are now publishing normally (**31 players, 167 apps, 16 goals** — `10` open play, `6` PC — with real GMS `memberId`s, cards, and junior privacy; `manual_stats.json` overrides removed and `prev_week.json` aligned so Weekly Movers shows 0 false diffs). `data/seasons/2025-26.json` still has `0` L2 player stats and we're intentionally leaving it as-is (no re-backfill needed). `index.html` retains the `noPlayerStats` fallback (`League GF`) and `Ladies 2s` pill for safety.

## Future Ideas (Parked)
- **2027/28 Club Fantasy Hockey League (Fundraiser)**: Automated weekly fantasy game powered directly by GMS weekly player deltas + team clean sheets/goals conceded, with dynamic player values, 1–2 free weekly transfers, Joker chips, and a lightweight backend (e.g. Supabase) for accounts/squads.
