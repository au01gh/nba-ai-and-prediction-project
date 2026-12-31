# checks playoff, play-in, and nba cup results against published ones
#
# run from api/ with: python -m tests.test_postseason

from dotenv import load_dotenv

load_dotenv()

from tools.postseason import get_postseason

# the 2026 finals
finals = get_postseason("playoffs", season = "2025-26", stage = "finals")
assert finals["champion"] == "New York Knicks", finals
assert finals["series"][0]["games_won"] == "4-1" and len(finals["games"]) == 5, finals

# a whole playoffs is 15 series, without every score
full = get_postseason("playoffs", season = "2021-22")
assert len(full["series"]) == 15 and "games" not in full, full
assert full["champion"] == "Golden State Warriors"
assert get_postseason("playoffs", "Warriors", "2021-22")["record"] == "16-6"

# the 2016 finals went 7 games
cavs = get_postseason("playoffs", "Cavaliers", "2015-16", "Finals")
assert cavs["record"] == "4-3" and cavs["champion"] == "Cleveland Cavaliers", cavs

# every season
warriors = get_postseason("playoffs", "Warriors", "all")
assert warriors["titles"] == 4, warriors
champions = get_postseason("playoffs", season = "all")["champions"]
assert champions["2010-11"] == "Dallas Mavericks" and champions["2018-19"] == "Toronto Raptors"

# the nba cup
cup = get_postseason("cup", season = "2023-24")
assert cup["champion"] == "Los Angeles Lakers", cup
assert [g["round"] for g in cup["games"]].count("quarterfinal") == 4 and len(cup["games"]) == 7
assert get_postseason("cup", "Lakers", "2023-24")["record"] == "7-0"
assert get_postseason("cup", season = "2024-25")["champion"] == "Milwaukee Bucks"

# the play-in
assert len(get_postseason("play-in", season = "2022-23")["games"]) == 6
assert get_postseason("play-in", season = "2015-16")["games"] == []

for bad in (("finals",), ("cup", None, None, "Finals"), ("play-in", None, "all")):
    try:
        get_postseason(*bad)
        raise AssertionError(bad)
    except ValueError:
        pass

print("ok")
