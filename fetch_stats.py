#!/usr/bin/env python3
"""Pull Salisbury HC adult player stats from England Hockey into data/stats.json.
Also maintains data/prev_week.json (Tuesday baseline for weekend diffs) and
data/seasons/<slug>.json + data/seasons.json for multi-season browsing.
Needs env var EH_API_KEY (the key England Hockey's own site sends; keep it as a secret)."""
import json, os, re, time, urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://ehdwapi.englandhockey.co.uk/api"
CLUB_ID = "c751e333-5e41-45d1-aa57-c8c9971c8a0d"
JUNIOR = re.compile(r"\b(BOYS|GIRLS|U\d{2})\b", re.I)

def get(path):
    req = urllib.request.Request(BASE + path, headers={
        "x-api-key": os.environ["EH_API_KEY"],
        "User-Agent": "SalisburyHC-stats-page (weekly club stats)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def week_start_tuesday(dt):
    """Return the YYYY-MM-DD of the most recent Tuesday (UTC) for Tue-Mon hockey weeks."""
    days_since_tue = (dt.weekday() - 1) % 7
    return (dt - timedelta(days=days_since_tue)).strftime("%Y-%m-%d")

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
    """Roll data/prev_week.json forward once per Tue-Mon week before overwriting stats.json."""
    cur_week = week_start_tuesday(now_utc)
    prev_path = "data/prev_week.json"
    existing_stats = load_json("data/stats.json")
    existing_prev = load_json(prev_path)

    if existing_stats and existing_stats.get("season") == new_out["season"]:
        prev_week_id = existing_prev.get("week_id") if existing_prev else None
        if prev_week_id != cur_week:
            snapshot = {
                "week_id": cur_week,
                "updated": existing_stats["updated"],
                "season": existing_stats["season"],
                "players": existing_stats["players"],
            }
            save_json(prev_path, snapshot)
    elif not existing_prev or existing_prev.get("season") != new_out["season"]:
        snapshot = {
            "week_id": cur_week,
            "updated": new_out["updated"],
            "season": new_out["season"],
            "players": new_out["players"],
        }
        save_json(prev_path, snapshot)

def update_season_archive(new_out):
    """Save current season under data/seasons/ and update data/seasons.json manifest."""
    slug = season_slug(new_out["season"])
    rel_file = f"data/seasons/{slug}.json"
    save_json(rel_file, new_out)

    manifest_path = "data/seasons.json"
    manifest = load_json(manifest_path) or []
    by_slug = {entry["slug"]: entry for entry in manifest}
    by_slug[slug] = {
        "slug": slug,
        "season": new_out["season"],
        "file": rel_file,
        "updated": new_out["updated"],
    }
    ordered = sorted(by_slug.values(), key=lambda x: x["season"], reverse=True)
    save_json(manifest_path, ordered)

def build(get=get, pause=0.5):
    today = datetime.now().strftime("%Y-%m-%d")
    seasons = get("/seasons")
    season = next((s for s in seasons if s["fromDate"][:10] <= today <= s["toDate"][:10]), seasons[0])
    sid = season["id"]
    # adult groups only; team id -> men/women (women checked first: "WOMENS" contains "MEN")
    teams = {}
    team_tables = {}
    for g in get(f"/seasons/{sid}/clubs/{CLUB_ID}/competitiongroups"):
        if JUNIOR.search(g["name"]):
            continue
        sex = "women" if "WOMEN" in g["name"].upper() else "men"
        group_teams = set()
        for t in get(f"/competitiongroups/{g['id']}/teams"):
            if t.get("clubId") == CLUB_ID:
                teams[t["id"]] = sex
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
                    for pos, row in enumerate(rows_tbl, 1):
                        tid = row.get("teamId")
                        if tid in group_teams:
                            entry = {
                                "id": tid,
                                "team": row.get("teamName") or "",
                                "section": sex,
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
    players, page = [], 1
    while True:
        d = get(f"/seasons/{sid}/clubs/{CLUB_ID}/playerstatistics?pageNo={page}&pageSize=20&orderBy=playername&orderDir=asc")
        for r in d["data"]:
            if r["teamId"] in teams:
                players.append({"id": r["memberId"], "name": " ".join(r["displayName"].split()),
                    "team": r["teamName"], "section": teams[r["teamId"]], "apps": r["appearances"],
                    "goals": r["goals"], "fg": r["fieldGoals"], "pc": r["penaltyCornerGoals"],
                    "ps": r["penaltyStrokeGoals"], "yellow": r["yellowCards"],
                    "green": r["greenCards"], "red": r["redCards"]})
        if not d.get("hasMoreData"):
            break
        page += 1
        time.sleep(pause)
    return {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "season": season["clubPortalSeasonDescription"],
            "teams": sorted(team_tables.values(), key=lambda x: (x["section"], x["team"])),
            "players": players}

if __name__ == "__main__":
    now_utc = datetime.now(timezone.utc)
    out = build()
    os.makedirs("data", exist_ok=True)
    update_weekly_snapshot(out, now_utc)
    save_json("data/stats.json", out)
    update_season_archive(out)
    print(f"{len(out['players'])} player rows for {out['season']}")
