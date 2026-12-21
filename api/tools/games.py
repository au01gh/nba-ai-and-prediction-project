"""get_recent_games and get_schedule: one team's last results and next games."""

from db import query
from tools.stats import find_team


def schema(name, description):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    "team": {"type": "string"},
                    "n": {
                        "type": ["integer", "null"],
                        "description": "How many games, 1 to 20. Default 5.",
                    },
                },
                "required": ["team"],
            },
        },
    }


RECENT_TOOL = schema(
    "get_recent_games",
    "A team's last n games this season with date, opponent, score and result, "
    "plus its current winning or losing streak.",
)
SCHEDULE_TOOL = schema(
    "get_schedule",
    "A team's next n regular season games with date, opponent, days of rest before the game "
    "(0 is a back-to-back) and the opponent's record.",
)


def game_count(n):
    n = 5 if n is None else int(n)
    if not 1 <= n <= 20:
        raise ValueError("n must be between 1 and 20.")
    return n


def get_recent_games(team, n=None):
    t, n = find_team(team), game_count(n)
    games = query(
        """
        select g.game_date, g.season, g.home_team_id = %(team)s as is_home, o.name as opponent,
               case when g.home_team_id = %(team)s then g.home_pts else g.away_pts end as pf,
               case when g.home_team_id = %(team)s then g.away_pts else g.home_pts end as pa
        from games g
        join teams o on o.team_id <> %(team)s and o.team_id in (g.home_team_id, g.away_team_id)
        where %(team)s in (g.home_team_id, g.away_team_id)
          and g.season = (select max(season) from games)
        order by g.game_date desc
        """,
        {"team": t["team_id"]},
    )
    if not games:
        return {"team": t["name"], "games": [], "note": "No games played yet this season."}
    won = [g["pf"] > g["pa"] for g in games]
    streak = next((i for i, w in enumerate(won) if w != won[0]), len(won))
    return {
        "team": t["name"],
        "season": games[0]["season"],
        "streak": f"{'won' if won[0] else 'lost'} {streak} in a row",
        "record_in_these_games": f"{sum(won[:n])}-{len(won[:n]) - sum(won[:n])}",
        "games": [
            {
                "date": g["game_date"].isoformat(),
                "opponent": g["opponent"],
                "venue": "home" if g["is_home"] else "away",
                "result": "won" if w else "lost",
                "score": f"{g['pf']}-{g['pa']}",
            }
            for g, w in zip(games[:n], won[:n], strict=True)
        ],
    }


def get_schedule(team, n=None):
    t, n = find_team(team), game_count(n)
    # Rest is worked out over the whole season first, so the next game counts from the last one.
    games = query(
        """
        with mine as (
          select game_id, game_date, home_team_id = %(team)s as is_home,
                 case when home_team_id = %(team)s then away_team_id else home_team_id end as opp,
                 game_date - lag(game_date) over (order by game_date) - 1 as days_rest
          from schedule
          where %(team)s in (home_team_id, away_team_id)
        ), record as (
          select t.team_id, count(*) filter (where (g.home_team_id = t.team_id) = (g.home_win = 1))
                 as wins, count(*) as played
          from teams t join games g on t.team_id in (g.home_team_id, g.away_team_id)
          where g.season = (select max(season) from games)
          group by t.team_id
        )
        select m.game_date, m.is_home, m.days_rest, o.name as opponent, r.wins, r.played
        from mine m
        join teams o on o.team_id = m.opp
        left join record r on r.team_id = m.opp
        where m.game_date >= (now() at time zone 'America/New_York')::date
          and not exists (select from games g where g.game_id = m.game_id)
        order by m.game_date
        limit %(n)s
        """,
        {"team": t["team_id"], "n": n},
    )
    if not games:
        return {"team": t["name"], "games": [], "note": "No upcoming regular season games."}
    return {
        "team": t["name"],
        "games": [
            {
                "date": g["game_date"].strftime("%a %Y-%m-%d"),
                "opponent": g["opponent"],
                "venue": "home" if g["is_home"] else "away",
                "days_rest": g["days_rest"],
                "opponent_record": f"{g['wins'] or 0}-{(g['played'] or 0) - (g['wins'] or 0)}",
                "opponent_win_pct": round(g["wins"] / g["played"], 3) if g["played"] else None,
            }
            for g in games
        ],
    }
