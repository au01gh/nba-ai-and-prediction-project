"""get_rankings, get_clutch_stats and get_late_game_record: the whole league in order, and one
team's close finishes."""

from db import query
from tools.stats import find_team, season_label

# For each stat: how to work it out, how many decimals, and whether lower is better.
STATS = {
    "win_pct": (lambda t: t["wins"] / t["games"], 3, False),
    "net_rating": (lambda t: 100 * (t["pts"] - t["opp_pts"]) / t["poss"], 1, False),
    "offensive_rating": (lambda t: 100 * t["pts"] / t["poss"], 1, False),
    "defensive_rating": (lambda t: 100 * t["opp_pts"] / t["poss"], 1, True),
    "points_scored": (lambda t: t["pts"] / t["games"], 1, False),
    "points_allowed": (lambda t: t["opp_pts"] / t["games"], 1, True),
    "pace": (lambda t: t["poss"] / t["games"], 1, False),
    "three_pt_pct": (lambda t: t["fg3m"] / t["fg3a"], 3, False),
}
SEASON = {
    "type": ["string", "null"],
    "description": "Season like 2025-26. Leave out for the current season.",
}

RANKINGS_TOOL = {
    "type": "function",
    "function": {
        "name": "get_rankings",
        "description": (
            "All 30 teams ranked best to worst by one stat in one season. Ratings are points per "
            "100 possessions: use them for best or worst offense, defense or team. "
            "Pace is possessions per game, overtime included."
        ),
        "parameters": {
            "type": "object",
            "properties": {"stat": {"type": "string", "enum": [*STATS]}, "season": SEASON},
            "required": ["stat"],
        },
    },
}
CLUTCH_TOOL = {
    "type": "function",
    "function": {
        "name": "get_clutch_stats",
        "description": (
            "A team's record, field goal percentage and turnovers in clutch time in one season: "
            "the last 5 minutes of the 4th quarter or overtime with the score within 5."
        ),
        "parameters": {
            "type": "object",
            "properties": {"team": {"type": "string"}, "season": SEASON},
            "required": ["team"],
        },
    },
}
LATE_TOOL = {
    "type": "function",
    "function": {
        "name": "get_late_game_record",
        "description": (
            "A team's record in games where it trailed (or led) by at least some points with "
            "under some time left in the 4th quarter, at any moment in that window. Covers the "
            "last 5 minutes of the 4th quarter only. Overtime games count by their final result."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "team": {"type": "string"},
                "situation": {"type": "string", "enum": ["trailing", "leading"]},
                "points": {"type": "integer", "minimum": 1, "maximum": 30},
                "seconds_left": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 300,
                    "description": "Under this many seconds left, e.g. 60 for under a minute.",
                },
                "venue": {"type": "string", "enum": ["home", "away", "all"]},
                "season": SEASON,
            },
            "required": ["team", "situation", "points", "seconds_left"],
        },
    },
}


def possessions(t, me, other):
    """Basketball-reference's estimate from the box score."""
    rebound_rate = t[me + "oreb"] / (t[me + "oreb"] + t[other + "dreb"])
    missed = t[me + "fga"] - t[me + "fgm"]
    return t[me + "fga"] + 0.4 * t[me + "fta"] - 1.07 * rebound_rate * missed + t[me + "tov"]


def get_rankings(stat, season=None):
    if stat not in STATS:
        raise ValueError(f"stat must be one of: {', '.join(STATS)}.")
    teams = query(
        """
        select t.name, g.season, count(*) as games, max(g.game_date) as last_game,
               count(*) filter (where b.pts > o.pts) as wins,
               sum(b.pts) as pts, sum(b.fg3m) as fg3m, sum(b.fg3a) as fg3a,
               sum(b.fga) as fga, sum(b.fgm) as fgm, sum(b.fta) as fta,
               sum(b.oreb) as oreb, sum(b.dreb) as dreb, sum(b.tov) as tov,
               sum(o.pts) as opp_pts, sum(o.fga) as opp_fga, sum(o.fgm) as opp_fgm,
               sum(o.fta) as opp_fta, sum(o.oreb) as opp_oreb, sum(o.dreb) as opp_dreb,
               sum(o.tov) as opp_tov
        from games g
        join team_box b on b.game_id = g.game_id
        join team_box o on o.game_id = g.game_id and o.team_id <> b.team_id
        join teams t on t.team_id = b.team_id
        where g.season = coalesce(%(season)s::text, (select max(season) from games))
        group by t.name, g.season
        """,
        {"season": season_label(season)},
    )
    if not teams:
        return {"stat": stat, "teams": [], "note": "No games for that season."}
    value, decimals, lower_is_better = STATS[stat]
    for t in teams:
        t["poss"] = (possessions(t, "", "opp_") + possessions(t, "opp_", "")) / 2
        t["value"] = round(value(t), decimals)
    values = [t["value"] for t in teams]
    # Teams with the same value share a rank.
    ahead = (lambda a, b: a < b) if lower_is_better else (lambda a, b: a > b)
    for t in teams:
        t["rank"] = 1 + sum(ahead(v, t["value"]) for v in values)
    return {
        "stat": stat,
        "season": teams[0]["season"],
        "last_game": max(t["last_game"] for t in teams).isoformat(),
        "teams": [
            {"rank": t["rank"], "team": t["name"], "value": t["value"]}
            for t in sorted(teams, key=lambda t: (t["rank"], t["name"]))
        ],
    }


def get_clutch_stats(team, season=None):
    t, season = find_team(team), season_label(season)
    rows = query(
        """
        select * from team_clutch
        where team_id = %(team)s
          and season = coalesce(%(season)s::text, (select max(season) from team_clutch))
        """,
        {"team": t["team_id"], "season": season},
    )
    if not rows:
        return {"team": t["name"], "season": season, "note": "No clutch games for that season."}
    r = rows[0]
    return {
        "team": t["name"],
        "season": r["season"],
        "clutch_games": r["games"],
        "wins": r["wins"],
        "losses": r["losses"],
        "win_pct": round(r["wins"] / r["games"], 3),
        "clutch_fg_pct": round(r["fg_pct"], 3),
        "clutch_turnovers": r["turnovers"],
        "counted_through": r["through_date"].isoformat(),
    }


def get_late_game_record(team, situation, points, seconds_left, venue="all", season=None):
    if situation not in ("trailing", "leading"):
        raise ValueError("situation must be trailing or leading.")
    if not 1 <= int(points) <= 30 or not 1 <= int(seconds_left) <= 300:
        raise ValueError("points must be 1 to 30 and seconds_left 1 to 300.")
    if venue not in ("home", "away", "all"):
        raise ValueError("venue must be home, away or all.")
    t, season = find_team(team), season_label(season)
    games = query(
        """
        with scores as (
          select l.game_id, l.home_score, l.away_score,
                 -- each score stands until the next change, or the buzzer
                 coalesce(lead(l.secs) over (partition by l.game_id order by l.secs desc), 0)
                   as ends
          from late_scores l join games g using (game_id)
          where g.season = coalesce(%(season)s::text, (select max(season) from games))
            and %(team)s in (g.home_team_id, g.away_team_id)
        )
        select g.game_date, g.season, o.name as opponent, g.home_team_id = %(team)s as home,
               case when g.home_team_id = %(team)s then g.home_pts else g.away_pts end as pts,
               case when g.home_team_id = %(team)s then g.away_pts else g.home_pts end as opp_pts
        from games g
        join teams o on o.team_id
          = case when g.home_team_id = %(team)s then g.away_team_id else g.home_team_id end
        where g.game_id in (
          select s.game_id from scores s join games x using (game_id)
          where s.ends < %(secs)s
            and %(sign)s * case when x.home_team_id = %(team)s then s.home_score - s.away_score
                                else s.away_score - s.home_score end >= %(points)s
        )
          and (%(venue)s = 'all' or (g.home_team_id = %(team)s) = (%(venue)s = 'home'))
        order by g.game_date
        """,
        {
            "team": t["team_id"],
            "season": season,
            "secs": int(seconds_left),
            "points": int(points),
            "sign": -1 if situation == "trailing" else 1,
            "venue": venue,
        },
    )
    wins = sum(g["pts"] > g["opp_pts"] for g in games)
    return {
        "team": t["name"],
        "season": games[0]["season"] if games else season,
        "situation": f"{situation} by {points}+ with under {seconds_left} seconds left in the 4th",
        "venue": venue,
        "games": len(games),
        "wins": wins,
        "losses": len(games) - wins,
        "win_pct": round(wins / len(games), 3) if games else None,
        # The newest games, so a long list stays short.
        "game_list": [
            {
                "date": g["game_date"].isoformat(),
                "opponent": g["opponent"],
                "home": g["home"],
                "final": f"{g['pts']}-{g['opp_pts']}",
            }
            for g in games[-10:]
        ],
    }
