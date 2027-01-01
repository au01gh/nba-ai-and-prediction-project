# each team's chance of winning the title this season

from functools import cache
from db import query
from tools.predict import CAVEAT, model, season_games
from tools.simulate import EAST, matchups, series_chance, simulate
from tools.stats import all_teams, find_team
import numpy as np

TITLE_CHANCES_TOOL = {
    "type": "function",
    "function": {
        "name": "get_title_chances",
        "description": (
            "Who will win the Finals this season: each team's chance of winning the title, "
            "winning its conference, and making the playoffs. Give the team if one is named, "
            "or leave it out for the top 8."
        ),
        "parameters": {
            "type": "object",
            "properties": {"team": {"type": ["string", "null"]}}
        }
    }
}

SERIES_CHANCES_TOOL = {
    "type": "function",
    "function": {
        "name": "get_series_chances",
        "description": (
            "Who would win a best of 7 series between two teams. Counts the games already played "
            "if they're in a playoff series now, and lists their games this season."
        ),
        "parameters": {
            "type": "object",
            "properties": {"team_a": {"type": "string"}, "team_b": {"type": "string"}},
            "required": ["team_a", "team_b"]
        }
    }
}

# the newest season and its last game counted
def newest():
    row = query("select season, game_date from games order by game_date desc limit 1")[0]
    return row["season"], row["game_date"].isoformat()

# the teams, their wins, and every matchup, worked out once per day of new games
@cache
def league(through):
    games = season_games()
    teams = sorted(all_teams(), key = lambda t: t["team_id"])
    ids = [t["team_id"] for t in teams]
    place = {i: n for n, i in enumerate(ids)}
    wins = np.zeros(len(ids))

    for g in games:
        side = "home" if g["home_pts"] > g["away_pts"] else "away"
        wins[place[g[f"{side}_team_id"]]] += 1

    return teams, place, wins, matchups(games, ids, model())

# every team's title chances
@cache
def chances(through):
    teams, place, wins, matrix = league(through)
    sql = """
        select home_team_id, away_team_id from schedule s
        where not exists (select from games g where g.game_id = s.game_id)
    """
    left = [(place[s["home_team_id"]], place[s["away_team_id"]]) for s in query(sql)]
    east = np.array([t["abbreviation"] in EAST for t in teams])
    got = simulate(matrix, wins, left, east)
    rows = [
        {
            "team": t["name"],
            "conference": "East" if east[n] else "West",
            "title_chance": round(float(got["title"][n]), 3),
            "win_conference_chance": round(float(got["conference"][n]), 3),
            # nothing is certain while games are left
            "make_playoffs_chance": round(min(float(got["playoffs"][n]), 0.999 if left else 1), 3),
            "expected_season_wins": round(float(got["expected_wins"][n]), 1)
        }
        for n, t in enumerate(teams)
    ]
    return sorted(rows, key = lambda r: -r["title_chance"])

def get_title_chances(team = None):
    name = find_team(team)["name"] if team else None
    season, through = newest()
    # shortcut: stops at the play-in, play out the real bracket before april 2027
    sql = "select 1 from postseason where season = %s and event <> 'cup' limit 1"

    if query(sql, (season,)):
        return {
            "season": season,
            "note": "The postseason has started, so there's no title estimate. Give its results."
        }

    rows = chances(through)
    result = {"season": season, "games_counted_through": through}

    if name:
        rank = next(i for i, r in enumerate(rows, 1) if r["team"] == name)
        result |= {**rows[rank - 1], "title_rank": rank}
    else:
        result["teams"] = rows[:8]

    note = (
        " It played out the rest of the season 10,000 times. Don't say what drove the chances. "
        "If the question names no team, list the top three with their chances."
    )
    return {**result, "note": CAVEAT + note}

def get_series_chances(team_a, team_b):
    a, b = find_team(team_a), find_team(team_b)

    if a["team_id"] == b["team_id"]:
        raise ValueError("Pick two different teams.")

    season, through = newest()
    _, place, wins, matrix = league(through)
    ids = {"a": a["team_id"], "b": b["team_id"]}
    sql = """
        select game_date, home_team_id, away_team_id, home_pts, away_pts from {table}
        where season = %(season)s and home_team_id in (%(a)s, %(b)s)
          and away_team_id in (%(a)s, %(b)s) {event}
        order by game_date
    """
    played = query(
        sql.format(table = "postseason", event = "and event = 'playoffs'"),
        {"season": season, **ids})
    met = query(sql.format(table = "games", event = ""), {"season": season, **ids})

    # the first game is at the team with home court, which goes to the better record
    if played:
        top = a if played[0]["home_team_id"] == a["team_id"] else b
    else:
        top = a if wins[place[a["team_id"]]] >= wins[place[b["team_id"]]] else b

    low = b if top is a else a
    home, away = place[top["team_id"]], place[low["team_id"]]

    def won(games, team):
        return sum(
            (g["home_pts"] > g["away_pts"]) == (g["home_team_id"] == team["team_id"])
            for g in games)

    chance = series_chance(
        matrix[home, away], 1 - matrix[away, home], won(played, top), won(played, low))
    favorite, other = (top, low) if chance >= 0.5 else (low, top)

    return {
        "season": season,
        "favorite": favorite["name"],
        "favorite_chance": round(max(chance, 1 - chance), 3),
        "other_team": other["name"],
        "other_chance": round(min(chance, 1 - chance), 3),
        "home_court": top["name"],
        "series_so_far": {top["name"]: won(played, top), low["name"]: won(played, low)},
        "regular_season_wins_against_each_other": {
            top["name"]: won(met, top),
            low["name"]: won(met, low)
        },
        "games_counted_through": through,
        "note": CAVEAT + (
            " Don't say what drove the chance. Their past games against each other don't change "
            "it, so never give them as a reason."
        )
    }
