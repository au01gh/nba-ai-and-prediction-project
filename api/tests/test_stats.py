"""Checks get_team_stats against basketball-reference, read by hand on 2026-12-20.

Needs NBA_READ_DATABASE_URL. Run from api/ with: python -m tests.test_stats
"""

from dotenv import load_dotenv

load_dotenv()

from tools.stats import find_team, get_compare_teams, get_team_stats  # noqa: E402


def check(got, wins, losses, pf=None, pa=None, expected=None):
    assert (got["wins"], got["losses"]) == (wins, losses), got
    if pf is not None:
        assert (got["points_scored_per_game"], got["points_allowed_per_game"]) == (pf, pa), got
    if expected is not None:
        assert round(got["expected_wins"]) == expected, got


# Expected wins use exponent 13.91 like basketball-reference.
# 1. Warriors 2015-16: 73-9, 114.9 scored, 104.1 allowed, expected 65-17
check(get_team_stats("Warriors", "2015-16"), 73, 9, 114.9, 104.1, 65)
# 2. Warriors 2015-16 splits: 39-2 at home, 34-7 on the road
check(get_team_stats("GSW", "2015-16", venue="home"), 39, 2)
check(get_team_stats("Golden State", "2015-2016", venue="away"), 34, 7)
# 3. Heat 2012-13: 66-16, 102.9 scored, 95.0 allowed, expected 62-20, 37-4 at home
check(get_team_stats("Miami Heat", "2012-13"), 66, 16, 102.9, 95.0, 62)
check(get_team_stats("heat", "2012-13", venue="home"), 37, 4)

# Comparisons do the math in code: 2015-16 Warriors 73-9, Spurs 67-15.
gap = get_compare_teams("Warriors", "Spurs", "2015-16")
assert (gap["better_record"], gap["games_ahead"], gap["win_pct_gap"]) == (
    "Golden State Warriors",
    6.0,
    0.073,
), gap
assert gap["teams"][0]["point_differential_per_game"] == 10.8, gap
assert gap["points_allowed_gap"]["fewer"] == "San Antonio Spurs", gap

# Names: nicknames and abbreviations resolve, an ambiguous city does not.
for name, abbreviation in [
    ("the Warriors", "GSW"),
    ("gsw", "GSW"),
    ("dubs", "GSW"),
    ("Golden State", "GSW"),
    ("Sixers", "PHI"),
    ("Trail Blazers", "POR"),
]:
    assert find_team(name)["abbreviation"] == abbreviation, name
for bad in ("Los Angeles", "Seattle", 5):
    try:
        find_team(bad)
        raise AssertionError(bad)
    except ValueError:
        pass

# Filters split the season cleanly and last_n takes the most recent games.
full = get_team_stats("Celtics", "2023-24")
close = get_team_stats("Celtics", "2023-24", close_games=True)
assert close["games"] < full["games"] == 82
assert get_team_stats("Celtics", "2023-24", last_n="10")["last_game"] == full["last_game"]
assert get_team_stats("Celtics", "2023-24", vs_top_defenses=29)["games"] < 82
assert get_team_stats("Celtics", "2023-24", back_to_back=True)["games"] > 0
print("ok")
