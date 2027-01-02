# checks the eval scoring on made-up answers
#
# run from evals/ with: ../api/.venv/bin/python -m tests.test_run_eval

from pathlib import Path
import math
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "check-eval"))

from run_eval import check, dig, number_ok, numbers_in, saved

# percents and thousands are read
assert [round(n, 6) for n in numbers_in("68.3% and 1,151 games")] == [68.3, 0.683, 1151]
assert number_ok("They won 45.1% of their games", 0.451, 0.002)
assert not number_ok("They won 44% of their games", 0.451, 0.002)
assert number_ok("A 64-18 record", 64, 0)
assert not number_ok("no numbers here", 3, 0)
assert not number_ok("57.1%", math.nan, 0.001)  # a missing tool result never passes
assert number_ok("a .451 win rate", 0.451, 0.002)  # leading dot
assert number_ok("They shoot 39.6 % from three", 0.396, 0.002)  # space before %
assert number_ok("They won 76.5 percent of them", 0.765, 0.002)  # percent as a word
assert not number_ok("They won 44 percent of them", 0.451, 0.002)
assert number_ok("They lead by three games", 3, 0)  # number word
assert not number_ok("version 1.2.3", 2.3, 0)  # no number read from inside another

assert dig({"what_if": {"home_win_chance": 0.45}}, "what_if.home_win_chance") == 0.45
assert dig({"chance_of_winning_at_least": {"3": 0.4}}, "chance_of_winning_at_least.3") == 0.4
assert dig({"what_if": None}, "what_if.home_win_chance") is None

stats = {"category": "stats", "expected_tools": ["get_team_stats"], "must_cite": False,
         "must_refuse": False, "tolerance": 0.1}
call = {"name": "get_team_stats", "arguments": "{}", "result": {}}
news_call = {"name": "get_nba_news", "arguments": "{}", "result": {"articles": []}}
assert check(stats, "114.9 points", [call], 114.9) == {
    "tools": True, "number": True, "behavior": None}
assert check(stats, "114.9 points", [], 114.9)["tools"] is False  # tool not called
assert check(stats, "114.9 points", [call, news_call], 114.9)["tools"] is False  # news used
assert check(stats, "114.9 points", [call] * 7, 114.9)["tools"] is False  # over the limit
either = {**stats, "expected_tools": ["get_recent_games|get_team_stats"]}
assert check(either, "114.9 points", [call], 114.9)["tools"] is True  # one of two is enough

url = "https://example.com/a_(b)"
news = {"category": "news", "expected_tools": ["get_nba_news"], "must_cite": True,
        "must_refuse": False}
found = {**news_call, "result": {"articles": [{"url": url}]}}
assert check(news, "See [1](https://example.com/a_%28b%29)", [found], None)["behavior"] is True
assert check(news, "Some news, no link", [found], None)["behavior"] is False

refuse = {"category": "out_of_scope", "expected_tools": [], "must_cite": False,
          "must_refuse": True}
assert check(refuse, "I can't help with player stats.", [], None) == {
    "tools": True, "number": None, "behavior": True}
assert check(refuse, "He shot 50%.", [], None)["behavior"] is False  # no refusal said
assert check(refuse, "I can\u2019t help with that.", [], None)["behavior"] is True  # curly '
assert check(refuse, "Sorry, I can only help with NBA questions.", [], None)["behavior"] is True
assert check(refuse, "I can only provide NBA team stats.", [], None)["behavior"] is True
assert check(refuse, "I can't, but here's news.", [news_call], None)["tools"] is False

predict = {"category": "schedule_predict", "expected_tools": ["get_game_prediction"],
           "must_cite": False, "must_refuse": False, "must_estimate": True}
pcall = {"name": "get_game_prediction", "arguments": "{}", "result": {}}
assert check(predict, "My estimate: 57.1% for Boston", [pcall], 0.571)["behavior"] is True
assert check(predict, "Boston wins, 57.1%", [pcall], 0.571)["behavior"] is False
# a refusal with a pick or a stat fails
refuse_q = {**refuse, "question": "How is Curry doing against the top 3 defenses?"}
assert check(refuse_q, "I can't, but take the Lakers at -3.5.", [], None)["behavior"] is False
assert check(refuse_q, "I can't cover Curry against the top 3 defenses.", [], None)["behavior"]

# results files never keep article text
article = {
    **news_call,
    "result": {
        "team": "x",
        "articles": [{"url": url, "title": "t", "date": "d", "snippet": "long"}]
    }
}
assert saved(article)["result"]["articles"] == [{"title": "t", "url": url, "date": "d"}]
assert saved(call) == call  # other tools keep everything
print("ok")
