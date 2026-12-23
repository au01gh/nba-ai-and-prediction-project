"""get_game_prediction, get_outlook and get_model_info: the win model from Step 6.

The model lives in the private Hugging Face repo and is loaded once per server start. The
inputs come from data/features.py, the same code that built the training data.
"""

import json
import os
import sys
from datetime import date, datetime
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

import xgboost as xgb
from huggingface_hub import hf_hub_download

from db import query
from tools.stats import all_teams, find_team

# Local runs find features.py in data/. On Modal it is copied next to main.py (modal_app.py).
sys.path.append(str(Path(__file__).resolve().parents[2] / "data"))
from features import FEATURES, build_features  # noqa: E402

REPO = "au01hf/nba-ai-and-prediction-project"
# To use a retrained model, change this to its Hugging Face version and deploy (Step 6g).
REVISION = "4a6fffe0578bad60af06282e43a6106508fdf212"
LABELS = {
    "win_pct": "season win percentage",
    "last10_win_pct": "win percentage in the last 10 games",
    "last10_pts": "points scored per game in the last 10",
    "last10_pts_allowed": "points allowed per game in the last 10",
    "rest_days": "days of rest",
}
CAVEAT = "An estimate from team results only. It does not know about injuries or lineups."

TEAM = {"type": "string", "description": "Team name, nickname or abbreviation"}
PREDICTION_TOOL = {
    "type": "function",
    "function": {
        "name": "get_game_prediction",
        "description": (
            "The model's chance that the home team wins a regular season game, with the 3 "
            "inputs that pushed it most. Uses this season's games played so far. Defaults to "
            "their next scheduled game, or today. Give rest days to ask what if."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "home": TEAM,
                "away": TEAM,
                "game_date": {
                    "type": ["string", "null"],
                    "description": "YYYY-MM-DD. Leave out for their next game or today.",
                },
                "home_rest_days": {
                    "type": ["integer", "null"],
                    "description": "What if: days of rest for the home team. 0 is a back-to-back.",
                },
                "away_rest_days": {
                    "type": ["integer", "null"],
                    "description": "What if: days of rest for the away team.",
                },
            },
            "required": ["home", "away"],
        },
    },
}
OUTLOOK_TOOL = {
    "type": "function",
    "function": {
        "name": "get_outlook",
        "description": (
            "The model's chance of winning each of a team's next n scheduled games, the "
            "expected number of wins and the chance of winning at least k of them."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "team": TEAM,
                "n": {"type": ["integer", "null"], "description": "1 to 10. Default 5."},
            },
            "required": ["team"],
        },
    },
}
MODEL_INFO_TOOL = {
    "type": "function",
    "function": {
        "name": "get_model_info",
        "description": (
            "How the prediction model was trained and how accurate it was on a season it "
            "never saw, plus the newest game it can use."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}


def download(name):
    return hf_hub_download(REPO, name, revision=REVISION, token=os.environ.get("HF_TOKEN"))


@cache
def model():
    booster = xgb.Booster()
    booster.load_model(download("model.json"))
    return booster


@cache
def metrics():
    return json.loads(Path(download("metrics.json")).read_text())


def season_games(season=None):
    """Every game of one season, the current one by default, with the columns features need."""
    return query(
        """
        select game_id, game_date, season, home_team_id, away_team_id, home_pts, away_pts
        from games where season = coalesce(%(season)s::text, (select max(season) from games))
        """,
        {"season": season},
    )


def season_schedule():
    """Dates of every scheduled game this season, played or not, to count rest days."""
    return query("select game_date, home_team_id, away_team_id from schedule")


def chance(games, schedule, home, away, game_date, rest=None):
    """The model's inputs and home win chance for a game that has not been played yet.

    rest can replace either team's days of rest, like {"home": 0}, for a what-if.
    """
    season = max(g["season"] for g in games)
    upcoming = {
        "game_id": "upcoming",  # sorts after real ids, so it never counts for its own inputs
        "game_date": game_date,
        "season": season,
        "home_team_id": home["team_id"],
        "away_team_id": away["team_id"],
        "home_pts": None,
        "away_pts": None,
    }
    # Only earlier days: a game already played on this day must not feed its own inputs.
    # Each team's inputs come from its own games, so the other teams' games can be skipped.
    ids = (home["team_id"], away["team_id"])
    played = [
        g
        for g in games
        if g["game_date"] < game_date
        and g["season"] == season
        and (g["home_team_id"] in ids or g["away_team_id"] in ids)
    ]
    rows = [r for r in build_features([*played, upcoming]) if r["game_id"] == "upcoming"]
    if not rows:
        raise ValueError("Both teams need 5 games this season before the model can predict.")
    row = rows[0]
    # Rest counts from the team's last game on the schedule, even one not played yet.
    for side, team in (("home", home), ("away", away)):
        before = [
            s["game_date"]
            for s in schedule
            if team["team_id"] in (s["home_team_id"], s["away_team_id"])
            and s["game_date"] < game_date
        ]
        if before:
            row[f"{side}_rest_days"] = (game_date - max(before)).days - 1
    for side, days in (rest or {}).items():
        if days is not None:
            if not 0 <= int(days) <= 30:
                raise ValueError("Rest days must be between 0 and 30.")
            row[f"{side}_rest_days"] = int(days)
    matrix = xgb.DMatrix([[row[f] for f in FEATURES]], feature_names=FEATURES)
    # Training stopped early, and the trees added after the best round must not be used.
    trees = (0, int(model().attr("best_iteration")) + 1)
    prob = float(model().predict(matrix, iteration_range=trees)[0])
    # Contributions are in the model's own units. The last one is the starting point, not an input.
    pushes = model().predict(matrix, pred_contribs=True, iteration_range=trees)[0][: len(FEATURES)]
    return row, prob, pushes


def drivers(row, pushes, home, away):
    """The 3 inputs that moved the chance most, described as pushes, not causes."""
    top = sorted(zip(FEATURES, pushes, strict=True), key=lambda p: -abs(p[1]))[:3]
    return [
        {
            "input": f"{(home if name.startswith('home') else away)['name']} "
            f"{LABELS[name.split('_', 1)[1]]}",
            "value": round(row[name], 3),
            "pushed_toward": (home if push > 0 else away)["name"],
        }
        for name, push in top
    ]


def today():
    return datetime.now(ZoneInfo("America/New_York")).date()


def get_game_prediction(home, away, game_date=None, home_rest_days=None, away_rest_days=None):
    h, a = find_team(home), find_team(away)
    if h["team_id"] == a["team_id"]:
        raise ValueError("Pick two different teams.")
    if game_date is None:
        nxt = query(
            """
            select min(game_date) as d from schedule s
            where home_team_id = %s and away_team_id = %s and game_date >= %s
              and not exists (select from games g where g.game_id = s.game_id)
            """,
            [h["team_id"], a["team_id"], today()],
        )
        game_date = nxt[0]["d"] or today()
    else:
        game_date = date.fromisoformat(str(game_date))
    games, schedule = season_games(), season_schedule()
    rest = {"home": home_rest_days, "away": away_rest_days}
    # A what-if goes in the main fields: the model reads those and skipped a side field.
    row, prob, pushes = chance(games, schedule, h, a, game_date, rest)
    result = {
        "home": h["name"],
        "away": a["name"],
        "game_date": game_date.isoformat(),
        "season": row["season"],
        "home_win_chance": round(prob, 3),
        "drivers": drivers(row, pushes, h, a),
        "rest_days": {"home": row["home_rest_days"], "away": row["away_rest_days"]},
        "games_counted_through": max(g["game_date"] for g in games).isoformat(),
        "note": CAVEAT,
    }
    if home_rest_days is not None or away_rest_days is not None:
        usual, usual_prob, _ = chance(games, schedule, h, a, game_date)
        result["usual_rest"] = {
            "rest_days": {"home": usual["home_rest_days"], "away": usual["away_rest_days"]},
            "home_win_chance": round(usual_prob, 3),
            "change_from_usual": round(prob - usual_prob, 3),
        }
    return result


def at_least(probs):
    """Chance of winning at least k games, for k = 0 to len(probs). Each game counts on its own."""
    exactly = [1.0]  # chance of exactly 0 wins before any game
    for p in probs:
        exactly = [
            (exactly[k] if k < len(exactly) else 0) * (1 - p) + (exactly[k - 1] if k else 0) * p
            for k in range(len(exactly) + 1)
        ]
    return [sum(exactly[k:]) for k in range(len(exactly))]


def get_outlook(team, n=None):
    t, n = find_team(team), 5 if n is None else int(n)
    if not 1 <= n <= 10:
        raise ValueError("n must be between 1 and 10.")
    upcoming = query(
        """
        select game_date, home_team_id, away_team_id from schedule s
        where %(team)s in (home_team_id, away_team_id) and game_date >= %(today)s
          and not exists (select from games g where g.game_id = s.game_id)
        order by game_date limit %(n)s
        """,
        {"team": t["team_id"], "today": today(), "n": n},
    )
    if not upcoming:
        return {"team": t["name"], "games": [], "note": "No upcoming regular season games."}
    teams = {x["team_id"]: x for x in all_teams()}
    games, schedule = season_games(), season_schedule()
    rows = []
    for s in upcoming:
        h, a = teams[s["home_team_id"]], teams[s["away_team_id"]]
        _, prob, _ = chance(games, schedule, h, a, s["game_date"])
        is_home = h["team_id"] == t["team_id"]
        rows.append(
            {
                "date": s["game_date"].strftime("%a %Y-%m-%d"),
                "opponent": (a if is_home else h)["name"],
                "venue": "home" if is_home else "away",
                "win_chance": round(prob if is_home else 1 - prob, 3),
            }
        )
    chances = at_least([r["win_chance"] for r in rows])
    return {
        "team": t["name"],
        "games": rows,
        "expected_wins": round(sum(r["win_chance"] for r in rows), 1),
        "chance_of_winning_at_least": {k: round(c, 3) for k, c in enumerate(chances) if k},
        "games_counted_through": max(g["game_date"] for g in games).isoformat(),
        "note": CAVEAT + " Every game uses today's form, so later games are rougher.",
    }


def get_model_info():
    m = metrics()
    return {
        "model": "XGBoost, home win chance for one regular season game",
        "trained_on": m["trained_on"],
        "seasons": m["seasons"],
        "inputs": "season win %, last 10 games win %, points scored and allowed, rest days",
        "test_season_scores": {k: round(v, 4) for k, v in m["test"].items()},
        "better_record_rule_on_test": {
            k: round(v, 4) for k, v in m["baselines"]["test"]["better_record"].items()
        },
        "newest_game_in_database": query("select max(game_date) as d from games")[0][
            "d"
        ].isoformat(),
        "note": "Log loss: lower is better, 0.693 is a coin flip. " + CAVEAT,
    }
