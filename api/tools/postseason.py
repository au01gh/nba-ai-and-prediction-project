# playoff, play-in, and nba cup results

from collections import Counter
from db import query
from tools.stats import find_team, season_label

ROUNDS = ["first round", "conference semifinals", "conference finals", "Finals"]
CUP_NOTE = "Cup games before the championship also count in the regular season record."
POSTSEASON_TOOL = {
    "type": "function",
    "function": {
        "name": "get_postseason",
        "description": (
            "Playoff series, champions, and records since 2010-11, plus play-in and NBA Cup "
            "games. Give a stage for each game's score."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "event": {"type": "string", "enum": ["playoffs", "play-in", "cup"]},
                "team": {"type": ["string", "null"]},
                "season": {
                    "type": ["string", "null"],
                    "description": (
                        "2025-26 is the 2026 playoffs. Default is the latest. Use all for every "
                        "season."
                    )
                },
                "stage": {"type": ["string", "null"], "enum": [*ROUNDS, None]}
            },
            "required": ["event"]
        }
    }
}

SQL = """
    select p.game_date, p.season, p.round, h.name as home, a.name as away, p.home_pts, p.away_pts
    from postseason p
    join teams h on h.team_id = p.home_team_id
    join teams a on a.team_id = p.away_team_id
    where p.event = %(event)s
    order by p.game_date, p.game_id
"""

def winner(g):
    return g["home"] if g["home_pts"] > g["away_pts"] else g["away"]

def score(g):
    return {
        "date": g["game_date"].isoformat(),
        "round": g["round"],
        "home": g["home"],
        "away": g["away"],
        "winner": winner(g),
        "score": f"{max(g['home_pts'], g['away_pts'])}-{min(g['home_pts'], g['away_pts'])}"
    }

def record(games, team):
    wins = sum(winner(g) == team for g in games)
    return f"{wins}-{len(games) - wins}"

# one row per playoff series, in the order they started
def series_list(games):
    found = {}

    for g in games:
        found.setdefault((g["season"], g["round"], frozenset((g["home"], g["away"]))), []).append(g)

    rows = []

    for (season, round_, teams), played in found.items():
        wins = Counter(winner(g) for g in played)
        ahead = max(sorted(teams), key = lambda t: wins[t])
        behind = next(t for t in teams if t != ahead)
        rows.append(
            {
                "season": season,
                "round": round_,
                "winner": ahead if wins[ahead] == 4 else None,  # none while it's being played
                "teams": [ahead, behind],
                "games_won": f"{wins[ahead]}-{wins[behind]}",
                "games_played": len(played)
            })

    return rows

# one row per season for a team, or one champion per season
def every_season(event, games, team):
    seasons = {}

    for g in games:
        seasons.setdefault(g["season"], []).append(g)

    if event == "playoffs":
        champions = {
            s["season"]: s["winner"] for s in series_list(games) if s["round"] == "Finals"
        }
    else:
        champions = {g["season"]: winner(g) for g in games if g["round"] == "championship"}

    if not team:
        if event == "play-in":
            raise ValueError("Give a team or one season for the play-in.")

        return {"champions": champions}

    rows = []

    for season, played in seasons.items():
        mine = [g for g in played if team in (g["home"], g["away"])]

        if mine:
            rows.append(
                {
                    "season": season,
                    "record": record(mine, team),
                    "last_round": mine[-1]["round"],
                    "champion": champions.get(season) == team
                })

    mine = [g for g in games if team in (g["home"], g["away"])]
    titles = sum(r["champion"] for r in rows)
    return {"team": team, "record": record(mine, team), "titles": titles, "seasons": rows}

def get_postseason(event, team = None, season = None, stage = None):
    if event not in ("playoffs", "play-in", "cup"):
        raise ValueError("event must be playoffs, play-in, or cup.")

    if stage is not None:
        stage = {r.lower(): r for r in ROUNDS}.get(str(stage).lower(), stage)

    if stage is not None and (event != "playoffs" or stage not in ROUNDS):
        raise ValueError(f"stage is only for the playoffs and must be one of {ROUNDS}.")

    team = find_team(team)["name"] if team else None
    games = query(SQL, {"event": event})
    note = {"note": CUP_NOTE} if event == "cup" else {}

    if str(season).lower() == "all":
        picked = [g for g in games if stage is None or g["round"] == stage]
        return {"event": event, "since": "2010-11", **every_season(event, picked, team), **note}

    season = season_label(season) or games[-1]["season"]
    games = [
        g
        for g in games
        if g["season"] == season
        and (team is None or team in (g["home"], g["away"]))
        and (stage is None or g["round"] == stage)
    ]
    result = {"event": event, "season": season, **({"team": team} if team else {})}

    if not games:
        return {**result, "games": [], "note": "No games found. They may not have been played."}

    result["last_game"] = games[-1]["game_date"].isoformat()

    if team:
        pts = [(g["home_pts"], g["away_pts"])[:: 1 if g["home"] == team else -1] for g in games]
        result |= {
            "record": record(games, team),
            "points_scored_per_game": round(sum(p for p, _ in pts) / len(pts), 1),
            "points_allowed_per_game": round(sum(p for _, p in pts) / len(pts), 1)
        }

    if event == "playoffs":
        series = series_list(games)
        result["series"] = [{k: v for k, v in s.items() if k != "season"} for s in series]

        if series[-1]["round"] == "Finals":
            result["champion"] = series[-1]["winner"]

        # every score of a whole playoffs would be too long
        if len(series) == 1:
            result["games"] = [score(g) for g in games]

        return result

    # the cup has 60 group games
    if event == "cup" and not team:
        games = [g for g in games if g["round"] != "group"]

        if games and games[-1]["round"] == "championship":
            result["champion"] = winner(games[-1])

    return {**result, "games": [score(g) for g in games], **note}
