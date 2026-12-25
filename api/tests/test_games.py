"""Checks recent games, schedule, rankings, clutch, late-game records and head to head.

Rankings were read from basketball-reference and clutch records from published NBA.com
numbers on 2026-12-20. Needs NBA_READ_DATABASE_URL. Run from api/ with: python -m tests.test_games
"""

from datetime import date, timedelta

from dotenv import load_dotenv

load_dotenv()

from tools import games  # noqa: E402
from tools.rankings import get_clutch_stats, get_late_game_record, get_rankings  # noqa: E402
from tools.stats import get_compare_teams, get_team_stats  # noqa: E402


def top(stat, season, n=5):
    return [(t["rank"], t["team"], t["value"]) for t in get_rankings(stat, season)["teams"][:n]]


# 2015-16 leaders. A lower defensive rating is better, and ties share a rank.
assert top("offensive_rating", "2015-16", 3) == [
    (1, "Golden State Warriors", 114.5),
    (2, "Oklahoma City Thunder", 113.1),
    (3, "Cleveland Cavaliers", 110.9),
]
assert top("defensive_rating", "2015-16", 6)[0] == (1, "San Antonio Spurs", 99.0)
assert [t[0] for t in top("defensive_rating", "2015-16", 6)] == [1, 2, 3, 4, 5, 5]
assert top("three_pt_pct", "2015-16", 2) == [
    (1, "Golden State Warriors", 0.416),
    (2, "San Antonio Spurs", 0.375),
]
assert len(get_rankings("win_pct")["teams"]) == 30

# Clutch records, 2025-26.
for team, wins, losses in (("Lakers", 22, 8), ("Thunder", 24, 10), ("Nets", 8, 26)):
    got = get_clutch_stats(team, "2025-26")
    assert (got["wins"], got["losses"]) == (wins, losses), got

# Late-game records, counted separately in pandas from the same play-by-play on 2026-12-25.
for args, games_wins in (
    (("Warriors", "trailing", 5, 60, "home", "2025-26"), (17, 0)),
    (("Lakers", "leading", 10, 120, "all", "2025-26"), (36, 36)),
    (("Celtics", "trailing", 3, 30, "away", "2015-16"), (21, 1)),
    (("Knicks", "trailing", 1, 300, "all", "2025-26"), (41, 12)),
):
    got = get_late_game_record(*args)
    assert (got["games"], got["wins"]) == games_wins, (args, got)

# Head to head agrees with the season: 2015-16 Warriors beat the Spurs 3 times in 4.
wins = get_compare_teams("Warriors", "Spurs", "2015-16")["head_to_head"]["wins"]
assert wins == {"Golden State Warriors": 3, "San Antonio Spurs": 1}, wins

# Recent games agree with get_team_stats.
recent, stats = games.get_recent_games("Celtics", 10), get_team_stats("Celtics", last_n=10)
assert recent["record_in_these_games"] == f"{stats['wins']}-{stats['losses']}", recent
assert recent["games"][0]["date"] == stats["last_game"], recent

# Upcoming games only, in order.
dates = [g["date"][4:] for g in games.get_schedule("Celtics", 20)["games"]]
assert dates == sorted(dates), dates
assert not dates or dates[0] >= (date.today() - timedelta(days=1)).isoformat(), dates

for bad in (0, 21):
    try:
        games.get_schedule("Celtics", bad)
        raise AssertionError(bad)
    except ValueError:
        pass

# The streak counts past the games that are listed.
rows = [(110, 100)] * 7 + [(90, 100)]
games.query = lambda *_: [
    {"game_date": date(2026, 12, 1), "season": "2026-27", "is_home": True, "opponent": "x"}
    | {"pf": pf, "pa": pa}
    for pf, pa in rows
]
assert games.get_recent_games("Celtics", 3)["streak"] == "won 7 in a row"
print("ok")
