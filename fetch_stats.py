#!/usr/bin/env python3
"""Pull Salisbury HC adult player stats from England Hockey into data/stats.json.
Needs env var EH_API_KEY (the key England Hockey's own site sends; keep it as a secret)."""
import json, os, re, time, urllib.request
from datetime import datetime, timezone

BASE = "https://ehdwapi.englandhockey.co.uk/api"
CLUB_ID = "c751e333-5e41-45d1-aa57-c8c9971c8a0d"
JUNIOR = re.compile(r"\b(BOYS|GIRLS|U\d{2})\b", re.I)

def get(path):
    req = urllib.request.Request(BASE + path, headers={
        "x-api-key": os.environ["EH_API_KEY"],
        "User-Agent": "SalisburyHC-stats-page (weekly club stats)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def build(get=get, pause=0.5):
    today = datetime.now().strftime("%Y-%m-%d")
    seasons = get("/seasons")
    season = next((s for s in seasons if s["fromDate"][:10] <= today <= s["toDate"][:10]), seasons[0])
    sid = season["id"]
    # adult groups only; team id -> men/women (women checked first: "WOMENS" contains "MEN")
    teams = {}
    for g in get(f"/seasons/{sid}/clubs/{CLUB_ID}/competitiongroups"):
        if JUNIOR.search(g["name"]):
            continue
        sex = "women" if "WOMEN" in g["name"].upper() else "men"
        for t in get(f"/competitiongroups/{g['id']}/teams"):
            if t.get("clubId") == CLUB_ID:
                teams[t["id"]] = sex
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
            "season": season["clubPortalSeasonDescription"], "players": players}

if __name__ == "__main__":
    out = build()
    os.makedirs("data", exist_ok=True)
    with open("data/stats.json", "w") as f:
        json.dump(out, f, indent=1)
    print(f"{len(out['players'])} player rows for {out['season']}")
