"""get_team_stats: one team's record and scoring in one regular season, with optional filters."""

import re
from functools import cache

from db import query

# Nicknames people use that are not part of the official name.
ALIASES = {
    "sixers": "phi",
    "philly": "phi",
    "blazers": "por",
    "cavs": "cle",
    "mavs": "dal",
    "wolves": "min",
    "t-wolves": "min",
    "dubs": "gsw",
    "clips": "lac",
    "nola": "nop",
    "la clippers": "lac",
    "la lakers": "lal",
}

STATS_TOOL = {
    "type": "function",
    "function": {
        "name": "get_team_stats",
        "description": (
            "Regular season record, win percentage, points scored and allowed per game, and "
            "expected wins from points scored and allowed, for one NBA team in one season "
            "(2010-11 to now). Optional filters narrow the games and can be combined. "
            "For two teams, use get_compare_teams instead."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "team": {
                    "type": "string",
                    "description": "Team name, nickname or abbreviation, e.g. Warriors or GSW",
                },
                "season": {
                    "type": "string",
                    "description": "Season like 2025-26. Leave out for the current season.",
                },
                "last_n": {
                    "type": "integer",
                    "description": "Only the team's last N games (after the other filters)",
                },
                "venue": {"type": "string", "enum": ["home", "away"]},
                "close_games": {
                    "type": "boolean",
                    "description": "Only games decided by 5 points or fewer",
                },
                "back_to_back": {
                    "type": "boolean",
                    "description": "Only the second game of a back-to-back",
                },
                "vs_top_defenses": {
                    "type": "integer",
                    "description": (
                        "Only games against the N teams that allowed "
                        "the fewest points per game that season"
                    ),
                },
            },
            "required": ["team"],
        },
    },
}

# The model sends null to mean "not set", and Groq rejects null unless the type allows it.
for name, setting in STATS_TOOL["function"]["parameters"]["properties"].items():
    if name != "team":
        setting["type"] = [setting["type"], "null"]
        if "enum" in setting:
            setting["enum"] = [*setting["enum"], None]

SQL = """
with s as (
  select coalesce(%(season)s::text, max(season)) as season from games
), tg as (
  select g.game_date,
         g.home_team_id = %(team)s as is_home,
         case when g.home_team_id = %(team)s then g.away_team_id else g.home_team_id end as opp,
         case when g.home_team_id = %(team)s then g.home_pts else g.away_pts end as pf,
         case when g.home_team_id = %(team)s then g.away_pts else g.home_pts end as pa,
         g.game_date - lag(g.game_date) over (order by g.game_date) as rest
  from games g
  where g.season = (select season from s) and %(team)s in (g.home_team_id, g.away_team_id)
), defense as (
  select team_id, rank() over (order by avg(allowed)) as rk
  from (select home_team_id as team_id, away_pts as allowed from games
        where season = (select season from s)
        union all
        select away_team_id, home_pts from games where season = (select season from s)) x
  group by team_id
), picked as (
  select tg.* from tg join defense d on d.team_id = tg.opp
  where {where}
  order by tg.game_date desc
  limit %(last_n)s
)
select (select season from s) as season,
       count(*) as games,
       count(*) filter (where pf > pa) as wins,
       count(*) filter (where pf < pa) as losses,
       avg(pf)::float as pf, avg(pa)::float as pa,
       min(game_date) as first_game, max(game_date) as last_game
from picked
"""


@cache
def all_teams():
    """The 30 teams, read once per server start."""
    return query("select team_id, name, abbreviation from teams")


def find_team(name):
    key = str(name).strip().lower().removeprefix("the ")
    key = ALIASES.get(key, key)
    found = [
        t
        for t in all_teams()
        if key in (t["abbreviation"].lower(), t["name"].lower())
        or t["name"].lower().endswith(" " + key)
        or t["name"].lower().startswith(key + " ")
    ]
    if len(found) != 1:
        options = ", ".join(t["name"] for t in found) or "no team"
        raise ValueError(f"'{name}' matches {options}. Use the full team name.")
    return found[0]


def season_label(season):
    if season is None:
        return None  # the stats query picks the newest season
    m = re.fullmatch(r"\s*(\d{4})\s*[-/]\s*(\d{2}|\d{4})\s*", str(season))
    if not m:
        raise ValueError(f"Season '{season}' should look like 2025-26.")
    start = int(m[1])
    return f"{start}-{str(start + 1)[2:]}"


def get_team_stats(
    team,
    season=None,
    last_n=None,
    venue=None,
    close_games=False,
    back_to_back=False,
    vs_top_defenses=None,
):
    t = find_team(team)
    season = season_label(season)
    where, params = ["true"], {"team": t["team_id"], "season": season, "last_n": last_n}
    if venue is not None:
        if venue not in ("home", "away"):
            raise ValueError("venue must be home or away.")
        where.append("tg.is_home" if venue == "home" else "not tg.is_home")
    if close_games:
        where.append("abs(tg.pf - tg.pa) <= 5")
    if back_to_back:
        where.append("tg.rest = 1")
    if vs_top_defenses is not None:
        if not 1 <= int(vs_top_defenses) <= 29:
            raise ValueError("vs_top_defenses must be between 1 and 29.")
        where.append("d.rk <= %(top)s")
        params["top"] = int(vs_top_defenses)
    if last_n is not None:
        if not 1 <= int(last_n) <= 82:
            raise ValueError("last_n must be between 1 and 82.")
        params["last_n"] = int(last_n)

    row = query(SQL.format(where=" and ".join(where)), params)[0]
    filters = {
        k: v
        for k, v in {
            "last_n": last_n,
            "venue": venue,
            "close_games": close_games,
            "back_to_back": back_to_back,
            "vs_top_defenses": vs_top_defenses,
        }.items()
        if v
    }
    result = {"team": t["name"], "season": row["season"], "filters": filters, "games": row["games"]}
    if not row["games"]:
        note = "No games match. The season may not have started or the filters are too narrow."
        return {**result, "note": note}
    pf, pa, games = row["pf"], row["pa"], row["games"]
    expected = games * pf**13.91 / (pf**13.91 + pa**13.91)  # basketball-reference's exponent
    return {
        **result,
        "wins": row["wins"],
        "losses": row["losses"],
        "win_pct": round(row["wins"] / games, 3),
        "points_scored_per_game": round(pf, 1),
        "points_allowed_per_game": round(pa, 1),
        "point_differential_per_game": round(pf - pa, 1),
        "expected_wins": round(expected, 1),
        "first_game": row["first_game"].isoformat(),
        "last_game": row["last_game"].isoformat(),
    }


COMPARE_TOOL = {
    "type": "function",
    "function": {
        "name": "get_compare_teams",
        "description": (
            "Compare two NBA teams in one regular season: each team's stats from "
            "get_team_stats plus the gaps between them already worked out "
            "(games ahead, win percentage, points scored, points allowed) "
            "and every game they played each other that season. "
            "Use it for every question that compares two teams."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "team_a": {"type": "string", "description": "First team"},
                "team_b": {"type": "string", "description": "Second team"},
                **{
                    k: v
                    for k, v in STATS_TOOL["function"]["parameters"]["properties"].items()
                    if k != "team"
                },
            },
            "required": ["team_a", "team_b"],
        },
    },
}


def head_to_head(team_a, team_b, season):
    """The games two teams played against each other, newest first."""
    a, b = find_team(team_a), find_team(team_b)
    names = {t["team_id"]: t["name"] for t in (a, b)}
    games = query(
        """
        select game_date, home_team_id, away_team_id, home_pts, away_pts, home_win from games
        where season = %(season)s
          and home_team_id in (%(a)s, %(b)s) and away_team_id in (%(a)s, %(b)s)
        order by game_date desc
        """,
        {"season": season, "a": a["team_id"], "b": b["team_id"]},
    )
    winners = [names[g["home_team_id"] if g["home_win"] else g["away_team_id"]] for g in games]
    return {
        "wins": {name: winners.count(name) for name in names.values()},
        "games": [
            {
                "date": g["game_date"].isoformat(),
                "home": names[g["home_team_id"]],
                "winner": winner,
                "score": f"{max(g['home_pts'], g['away_pts'])}-{min(g['home_pts'], g['away_pts'])}",
            }
            for g, winner in zip(games, winners, strict=True)
        ],
    }


def get_compare_teams(team_a, team_b, season=None, **filters):
    a = get_team_stats(team_a, season, **filters)
    b = get_team_stats(team_b, season, **filters)
    if not a["games"] or not b["games"]:
        return {"teams": [a, b], "note": "One of the teams has no games that match."}
    # Standings math: half a game for every win or loss the leader is ahead by.
    ahead = ((a["wins"] - b["wins"]) + (b["losses"] - a["losses"])) / 2
    leader, other = (a, b) if ahead >= 0 else (b, a)
    return {
        "teams": [a, b],
        "better_record": leader["team"] if ahead else "tied",
        "games_ahead": abs(ahead),
        "win_pct_gap": round(abs(a["win_pct"] - b["win_pct"]), 3),
        "points_scored_gap": {
            "more": max(a, b, key=lambda t: t["points_scored_per_game"])["team"],
            "by": round(abs(a["points_scored_per_game"] - b["points_scored_per_game"]), 1),
        },
        "points_allowed_gap": {
            "fewer": min(a, b, key=lambda t: t["points_allowed_per_game"])["team"],
            "by": round(abs(a["points_allowed_per_game"] - b["points_allowed_per_game"]), 1),
        },
        "head_to_head": head_to_head(team_a, team_b, a["season"]),
    }
