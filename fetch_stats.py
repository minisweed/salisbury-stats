#!/usr/bin/env python3
"""Pull Salisbury HC adult player stats from England Hockey into data/stats.json.
Also maintains data/prev_week.json (Monday-to-Sunday hockey week, cutting off Sunday midnight) and
data/seasons/<slug>.json + data/seasons.json for multi-season browsing.
Needs env var EH_API_KEY (the key England Hockey's own site sends; keep it as a secret)."""
import json, os, re, sys, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://ehdwapi.englandhockey.co.uk/api"
CLUB_ID = "c751e333-5e41-45d1-aa57-c8c9971c8a0d"
JUNIOR = re.compile(r"\b(BOYS|GIRLS|U\d{2})\b", re.I)
MIN_SEASON_YEAR = 2023

def season_start_year(desc, from_date=""):
    m = re.search(r"\b(19\d{2}|20\d{2})\b", desc or "")
    if m:
        return int(m.group(1))
    if from_date and len(from_date) >= 4 and from_date[:4].isdigit():
        return int(from_date[:4])
    return None

def is_supported_season(desc, from_date=""):
    yr = season_start_year(desc, from_date)
    return yr is None or yr >= MIN_SEASON_YEAR

def get(path):
    api_key = os.environ.get("EH_API_KEY", "").strip()
    if not api_key:
        print("::error::EH_API_KEY secret is missing or empty. Set it under GitHub Settings -> Secrets and variables -> Actions.", flush=True)
        sys.exit(1)
    req = urllib.request.Request(BASE + path, headers={
        "x-api-key": api_key,
        "User-Agent": "SalisburyHC-stats-page (weekly club stats)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            print("::error::England Hockey API returned HTTP 401 Unauthorized — EH_API_KEY has likely been rotated. Update the EH_API_KEY secret in GitHub Settings -> Secrets and variables -> Actions.", flush=True)
            sys.exit(1)
        raise

def week_start_monday(dt):
    """Return the YYYY-MM-DD of the most recent Monday (UTC) for Mon-Sun hockey weeks."""
    return (dt - timedelta(days=dt.weekday())).strftime("%Y-%m-%d")

def season_slug(desc):
    return re.sub(r"[^a-zA-Z0-9]+", "-", desc).strip("-")

def load_json(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None

def save_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)

def update_weekly_snapshot(new_out, now_utc):
    """Roll data/prev_week.json forward once per Mon-Sun week (cutting off at Sunday midnight UTC)."""
    cur_week = week_start_monday(now_utc)
    prev_path = "data/prev_week.json"
    existing_stats = load_json("data/stats.json")
    existing_prev = load_json(prev_path)

    if existing_stats and existing_stats.get("season") == new_out["season"]:
        prev_week_id = existing_prev.get("week_id") if existing_prev else None
        if not prev_week_id or prev_week_id < cur_week:
            snapshot = {
                "week_id": cur_week,
                "updated": existing_stats["updated"],
                "season": existing_stats["season"],
                "perTeam": bool(existing_stats.get("perTeam")),
                "teams": existing_stats.get("teams", []),
                "players": existing_stats["players"],
            }
            save_json(prev_path, snapshot)
    elif not existing_prev or existing_prev.get("season") != new_out["season"]:
        snapshot = {
            "week_id": cur_week,
            "updated": new_out["updated"],
            "season": new_out["season"],
            "perTeam": bool(new_out.get("perTeam")),
            "teams": new_out.get("teams", []),
            "players": new_out["players"],
        }
        save_json(prev_path, snapshot)

def update_season_archive(new_out):
    """Save current season under data/seasons/ and update data/seasons.json manifest."""
    slug = season_slug(new_out["season"])
    rel_file = f"data/seasons/{slug}.json"
    save_json(rel_file, new_out)

    manifest_path = "data/seasons.json"
    manifest = [e for e in (load_json(manifest_path) or []) if is_supported_season(e.get("season", ""))]
    by_slug = {entry["slug"]: entry for entry in manifest}
    by_slug[slug] = {
        "slug": slug,
        "season": new_out["season"],
        "file": rel_file,
        "updated": new_out["updated"],
    }
    ordered = sorted(by_slug.values(), key=lambda x: x["season"], reverse=True)
    save_json(manifest_path, ordered)

def build_season(season, today, get=get, pause=0.5, include_fixtures=True, existing_stats=None):
    sid = season["id"]
    # adult groups only; team id -> men/women (women checked first: "WOMENS" contains "MEN")
    teams = {}
    team_names = {}
    team_tables = {}
    divisions = {}
    fixtures_by_id = {}
    same_season = isinstance(existing_stats, dict) and existing_stats.get("season") == season["clubPortalSeasonDescription"]
    need_full_fx = not same_season or int(existing_stats.get("fixturesVersion", 0) or 0) < 2
    if include_fixtures and same_season:
        for f in ((existing_stats.get("fixtures") or {}).get("results") or []):
            if f.get("id") and f.get("isResult"):
                fixtures_by_id[f["id"]] = f
    for g in get(f"/seasons/{sid}/clubs/{CLUB_ID}/competitiongroups"):
        if JUNIOR.search(g["name"]):
            continue
        sex = "women" if "WOMEN" in g["name"].upper() else "men"
        group_teams = set()
        for t in get(f"/competitiongroups/{g['id']}/teams"):
            if t.get("clubId") == CLUB_ID:
                teams[t["id"]] = sex
                team_names[t["id"]] = t.get("name") or t.get("teamName") or team_names.get(t["id"], "")
                group_teams.add(t["id"])
        if group_teams:
            tpage = 1
            while True:
                try:
                    tb = get(f"/competitiongroups/{g['id']}/tables?pageNo={tpage}&pageSize=20")
                except Exception:
                    break
                for comp in tb.get("data") or []:
                    rows_tbl = comp.get("table") or []
                    has_us = any(r.get("teamId") in group_teams for r in rows_tbl)
                    comp_id = comp.get("id") or (rows_tbl[0].get("competitionId") if rows_tbl else None) or comp.get("name")
                    if has_us and comp_id:
                        divisions[comp_id] = {
                            "id": comp_id,
                            "name": comp.get("name") or "",
                            "rows": [{
                                "pos": p,
                                "id": r.get("teamId"),
                                "team": r.get("teamName") or "",
                                "us": r.get("teamId") in group_teams,
                                "p": r.get("gamesPlayed", 0),
                                "w": r.get("gamesWon", 0),
                                "d": r.get("gamesDrawn", 0),
                                "l": r.get("gamesLost", 0),
                                "gf": r.get("goalsFor", 0),
                                "ga": r.get("goalsAgainst", 0),
                                "gd": r.get("goalsDifference", 0),
                                "pts": r.get("totalPoints", 0),
                            } for p, r in enumerate(rows_tbl, 1)]
                        }
                    for pos, row in enumerate(rows_tbl, 1):
                        tid = row.get("teamId")
                        if tid in group_teams:
                            entry = {
                                "id": tid,
                                "team": row.get("teamName") or "",
                                "section": sex,
                                "compId": comp_id,
                                "division": comp.get("name") or "",
                                "pos": pos,
                                "of": len(rows_tbl),
                                "played": row.get("gamesPlayed", 0),
                                "won": row.get("gamesWon", 0),
                                "drawn": row.get("gamesDrawn", 0),
                                "lost": row.get("gamesLost", 0),
                                "gf": row.get("goalsFor", 0),
                                "ga": row.get("goalsAgainst", 0),
                                "gd": row.get("goalsDifference", 0),
                                "pts": row.get("totalPoints", 0),
                            }
                            prev_entry = team_tables.get(tid)
                            if not prev_entry or entry["played"] > prev_entry["played"]:
                                team_tables[tid] = entry
                if not tb.get("hasMoreData"):
                    break
                tpage += 1
                time.sleep(pause)

            # Recent results & upcoming fixtures from matchdays
            if include_fixtures:
              try:
                md_resp = get(f"/competitiongroups/{g['id']}/matchdays")
                md_list = md_resp.get("matchDays") if isinstance(md_resp, dict) else (md_resp or [])
                md_dates = set()
                def collect_fx(fx_list, fallback_comp=""):
                    for f in fx_list or []:
                        ht_id = f.get("homeTeamId")
                        at_id = f.get("awayTeamId")
                        if ht_id not in group_teams and at_id not in group_teams:
                            continue
                        fid = f.get("id") or f"{f.get('fixtureDate')}_{ht_id}_{at_id}"
                        fixtures_by_id[fid] = {
                            "id": fid,
                            "date": (f.get("fixtureDate") or "")[:10],
                            "time": f.get("fixtureTime") or "",
                            "section": sex,
                            "homeTeam": (f.get("homeTeam") or {}).get("teamName") or "",
                            "awayTeam": (f.get("awayTeam") or {}).get("teamName") or "",
                            "homeUs": ht_id in group_teams,
                            "awayUs": at_id in group_teams,
                            "homeScore": f.get("homeTeamScore"),
                            "awayScore": f.get("awayTeamScore"),
                            "isResult": bool(f.get("isResult")),
                            "status": f.get("statusDescription") or f.get("status") or "",
                            "venue": f.get("venue") or "",
                            "division": f.get("competitionName") or fallback_comp,
                        }
                for m in md_list:
                    d_raw = (m.get("matchDay") or m.get("id") or "")[:10]
                    if d_raw:
                        md_dates.add(d_raw)
                    collect_fx(m.get("fixtures"))
                all_past = sorted([d for d in md_dates if d <= today], reverse=True)
                past_dates = all_past if need_full_fx else all_past[:3]
                future_dates = sorted([d for d in md_dates if d > today])[:3]
                for d_str in past_dates + future_dates:
                    time.sleep(pause)
                    day_data = get(f"/competitiongroups/{g['id']}/matchdays/{d_str}")
                    for item in day_data or []:
                        if isinstance(item, dict) and "fixtures" in item:
                            collect_fx(item.get("fixtures"), item.get("competitionName") or "")
                        elif isinstance(item, dict):
                            collect_fx([item])
              except Exception:
                pass
    players = []
    seen_player_team = set()
    for tid, sex in sorted(teams.items()):
        page = 1
        while True:
            try:
                d = get(f"/seasons/{sid}/teams/{tid}/playerstatistics?pageNo={page}&pageSize=20&orderBy=playername&orderDir=asc")
            except Exception as e:
                print(f"Skipped player stats for team {tid}: {e}")
                break
            for r in (d.get("data") or []):
                key = (r["memberId"], tid)
                if key in seen_player_team:
                    continue
                seen_player_team.add(key)
                tname = r.get("teamName") or (team_tables.get(tid) or {}).get("team") or team_names.get(tid, "")
                players.append({"id": r["memberId"], "name": " ".join(r["displayName"].split()),
                    "team": tname, "section": sex, "apps": r["appearances"],
                    "goals": r["goals"], "fg": r["fieldGoals"], "pc": r["penaltyCornerGoals"],
                    "ps": r["penaltyStrokeGoals"], "yellow": r["yellowCards"],
                    "green": r["greenCards"], "red": r["redCards"]})
            if not d.get("hasMoreData"):
                break
            page += 1
            time.sleep(pause)
        time.sleep(pause)
    players.sort(key=lambda p: (p["name"].lower(), p["section"], p["team"], p["id"]))
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
           "season": season["clubPortalSeasonDescription"],
           "perTeam": True,
           "teams": sorted(team_tables.values(), key=lambda x: (x["section"], x["team"])),
           "divisions": divisions,
           "players": players}
    if include_fixtures:
        all_fx = list(fixtures_by_id.values())
        out["fixturesVersion"] = 2
        out["fixtures"] = {
            "results": sorted([f for f in all_fx if f["isResult"]], key=lambda x: (x["date"], x["time"]), reverse=True)[:160],
            "upcoming": sorted([f for f in all_fx if not f["isResult"] and f["date"] >= today], key=lambda x: (x["date"], x["time"]))[:36],
        }
    return out

def build(get=get, pause=0.5):
    today = datetime.now().strftime("%Y-%m-%d")
    seasons = get("/seasons")
    season = next((s for s in seasons if s["fromDate"][:10] <= today <= s["toDate"][:10]), seasons[0])
    return build_season(season, today, get=get, pause=pause, include_fixtures=True)

def prune_old_seasons():
    """Remove archived seasons earlier than MIN_SEASON_YEAR from data/seasons.json and data/seasons/."""
    manifest_path = "data/seasons.json"
    manifest = load_json(manifest_path)
    if isinstance(manifest, list):
        kept = []
        removed = False
        for entry in manifest:
            if is_supported_season(entry.get("season", "")):
                kept.append(entry)
            else:
                removed = True
                f = entry.get("file", "")
                if f.startswith("data/seasons/") and os.path.isfile(f):
                    os.remove(f)
        if removed:
            save_json(manifest_path, kept)
    seasons_dir = "data/seasons"
    if os.path.isdir(seasons_dir):
        for fname in os.listdir(seasons_dir):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(seasons_dir, fname)
            d = load_json(fpath)
            desc = (d.get("season") if isinstance(d, dict) else "") or fname
            if not is_supported_season(desc):
                os.remove(fpath)

def backfill_past_seasons(seasons, current_sid, today, get=get, pause=0.5):
    """Archive any missing past GMS seasons from MIN_SEASON_YEAR onwards."""
    skip_path = "data/seasons_skip.json"
    skipped = set(load_json(skip_path) or [])
    changed_skip = False
    for s in seasons:
        if s["id"] == current_sid or s["toDate"][:10] >= today:
            continue
        desc = s.get("clubPortalSeasonDescription") or s.get("description") or ""
        if not is_supported_season(desc, s.get("fromDate", "")):
            continue
        slug = season_slug(desc)
        existing_arc = load_json(f"data/seasons/{slug}.json") if slug else None
        if not slug or slug in skipped or (existing_arc and existing_arc.get("perTeam")):
            continue
        try:
            archived = build_season(s, today, get=get, pause=pause, include_fixtures=False)
            if archived["players"] or archived["teams"]:
                update_season_archive(archived)
                print(f"Archived past season {archived['season']} ({len(archived['players'])} rows)")
            else:
                skipped.add(slug)
                changed_skip = True
        except Exception as e:
            print(f"Skipped past season {desc}: {e}")
    if changed_skip:
        save_json(skip_path, sorted(skipped))

def apply_manual_overrides(out, path="data/manual_stats.json"):
    """Merge manual goal/stat overrides and +/- delta adjustments from data/manual_stats.json."""
    cfg = load_json(path)
    if not isinstance(cfg, dict):
        return out
    overrides = cfg.get("overrides") or []
    default_backfill = cfg.get("backfillUntil", "")
    players = out.get("players") or []
    changed = False
    delta_fields = (("appsDelta", "apps"), ("goalDelta", "goals"), ("fgDelta", "fg"), ("pcDelta", "pc"), ("psDelta", "ps"))
    for ov in overrides:
        if ov.get("season") != out.get("season"):
            continue
        ov_team = ov.get("team", "")
        ov_sec = ov.get("section", "men")
        ov_id = ov.get("id", "")
        ov_name = " ".join((ov.get("name") or "").split())
        if not ov_team or not ov_name:
            continue
        has_deltas = any(k in ov for k, _ in delta_fields)
        match = next(
            (p for p in players if p["team"] == ov_team and p["section"] == ov_sec
             and ((ov_id and p["id"] == ov_id) or p["name"].lower() == ov_name.lower())),
            None
        )
        if has_deltas:
            if match:
                for dk, fld in delta_fields:
                    if dk in ov:
                        match[fld] = max(0, match[fld] + int(ov[dk]))
                changed = True
            else:
                new_row = {
                    "id": ov_id or f"manual-{season_slug(ov_team).lower()}-{season_slug(ov_name).lower()}",
                    "name": ov_name,
                    "team": ov_team,
                    "section": ov_sec,
                    "apps": max(0, int(ov.get("appsDelta", 0))),
                    "goals": max(0, int(ov.get("goalDelta", 0))),
                    "fg": max(0, int(ov.get("fgDelta", 0))),
                    "pc": max(0, int(ov.get("pcDelta", 0))),
                    "ps": max(0, int(ov.get("psDelta", 0))),
                    "yellow": 0,
                    "green": 0,
                    "red": 0,
                    "backfillUntil": ov.get("backfillUntil", default_backfill),
                }
                if new_row["apps"] or new_row["goals"]:
                    players.append(new_row)
                    changed = True
            continue

        ov_goals = int(ov.get("goals", 0))
        bf = ov.get("backfillUntil", default_backfill)
        if match:
            if ov_goals > match["goals"]:
                match["goals"] = ov_goals
                if bf:
                    match["backfillUntil"] = bf
                if "apps" in ov:
                    match["apps"] = max(match["apps"], int(ov["apps"]))
                else:
                    # GMS appearances are incomplete when goals had to be manually topped up;
                    # clear apps so partial GMS apps (e.g. 1 app, 14 goals) don't skew G/App awards.
                    match["apps"] = 0
                for fld in ("fg", "pc", "ps"):
                    if fld in ov:
                        match[fld] = max(match[fld], int(ov[fld]))
                changed = True
            elif "apps" in ov and int(ov["apps"]) > match["apps"]:
                match["apps"] = int(ov["apps"])
                if bf:
                    match["backfillUntil"] = bf
                changed = True
        else:
            players.append({
                "id": ov_id or f"manual-{season_slug(ov_team).lower()}-{season_slug(ov_name).lower()}",
                "name": ov_name,
                "team": ov_team,
                "section": ov_sec,
                "apps": int(ov.get("apps", 0)),
                "goals": ov_goals,
                "fg": int(ov.get("fg", 0)),
                "pc": int(ov.get("pc", 0)),
                "ps": int(ov.get("ps", 0)),
                "yellow": int(ov.get("yellow", 0)),
                "green": int(ov.get("green", 0)),
                "red": int(ov.get("red", 0)),
                "backfillUntil": bf,
            })
            changed = True
    if changed:
        players.sort(key=lambda p: (p["name"].lower(), p["section"], p["team"], p["id"]))
        out["players"] = players
    return out

if __name__ == "__main__":
    now_utc = datetime.now(timezone.utc)
    today = datetime.now().strftime("%Y-%m-%d")
    seasons = get("/seasons")
    current = next((s for s in seasons if s["fromDate"][:10] <= today <= s["toDate"][:10]), seasons[0])
    existing_stats = load_json("data/stats.json")
    out = build_season(current, today, include_fixtures=True, existing_stats=existing_stats)
    apply_manual_overrides(out)
    os.makedirs("data", exist_ok=True)
    update_weekly_snapshot(out, now_utc)
    save_json("data/stats.json", out)
    prune_old_seasons()
    update_season_archive(out)
    backfill_past_seasons(seasons, current["id"], today)
    print(f"{len(out['players'])} player rows for {out['season']}")
