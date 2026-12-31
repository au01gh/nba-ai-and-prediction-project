# checks the season simulator and the title chances
#
# run from api/ with: python -m tests.test_title

from dotenv import load_dotenv
import numpy as np

load_dotenv()

from tools.title import get_series_chances, get_title_chances, series_chance, simulate

east = np.arange(30) < 15
even = np.full((30, 30), 0.5)

# with equal teams, everyone has the same chance
got = simulate(even, np.zeros(30), [(i, (i + 1) % 30) for i in range(30)] * 5, east)
assert abs(got["title"] - 1 / 30).max() < 0.01, got["title"]
assert abs(got["expected_wins"] - 5).max() < 0.1

# 8 teams a side make the playoffs, one wins each conference, and one wins it all
assert np.isclose(got["playoffs"][east].sum(), 8) and np.isclose(got["playoffs"].sum(), 16)
assert np.isclose(got["conference"][east].sum(), 1) and np.isclose(got["title"].sum(), 1)

# a team that never loses always wins, and a team with no wins misses the playoffs
sure = even.copy()
sure[0, :], sure[:, 0] = 1, 0
wins = np.arange(30, 0, -1)
got = simulate(sure, wins, [], east)
assert got["title"][0] == 1 and got["playoffs"][14] == 0 and got["playoffs"][5] == 1

# a 60% team at home and away wins a best of 7 about 71% of the time
better = even.copy()
better[:15, 15:], better[15:, :15] = 0.6, 0.4
assert abs(simulate(better, np.zeros(30), [], east)["title"][:15].sum() - 0.710) < 0.02

# one series
assert series_chance(0.5, 0.5) == 0.5 and series_chance(0.6, 0.6) > 0.7
assert series_chance(0.5, 0.5, 3, 0) == 0.9375 and series_chance(0.5, 0.5, 0, 4) == 0
assert series_chance(1, 0) == 1  # the home team always wins, and 4 of 7 are at home

one, two = get_series_chances("Celtics", "Spurs"), get_series_chances("Spurs", "Celtics")
assert one == two and one["favorite_chance"] >= 0.5, (one, two)

try:
    get_series_chances("Celtics", "BOS")
    raise AssertionError("same team")
except ValueError:
    pass

# the tool itself
top = get_title_chances()

if "teams" in top:  # no estimate once the postseason starts
    assert len(top["teams"]) == 8
    one = get_title_chances(top["teams"][0]["team"])
    assert one["title_rank"] == 1 and one["title_chance"] == top["teams"][0]["title_chance"], one
    assert one["title_chance"] <= one["win_conference_chance"] <= one["make_playoffs_chance"]

print("ok")
