"""load clutch totals and late-game scores from play-by-play

run from the repo root with: python data/load_clutch.py
"""

import os
import shutil
from pathlib import Path
from urllib.request import urlopen

import pandas as pd
import psycopg
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from dotenv import load_dotenv

from load_nbadb import upsert
from trim_raw import SOURCE, regular_season

RAW = Path(__file__).parent / "raw" / "PlayByPlay.parquet"
COLUMNS = [
    "gameId", "period", "clock", "orderNumber", "actionNumber", "actionType",
    "teamId", "playerteamId", "location", "scoreHome", "scoreAway", "shotResult",
]
# seasons up to 2019-20 use other names
SHOTS = ["2pt", "3pt", "heave", "Made Shot", "Missed Shot"]
TURNOVERS = ["turnover", "Turnover"]


def late_plays(path):
    """regular season plays from the 4th quarter on"""
    file, parts = pq.ParquetFile(path), []
    for i in range(file.metadata.num_row_groups):
        part = file.read_row_group(i, columns = COLUMNS)
        # regular season IDs without leading zeros
        wanted = pc.and_(
            pc.match_substring_regex(part["gameId"], "^2[0-9]{7}$"),
            pc.greater_equal(part["period"], 4),
        )
        parts.append(part.filter(wanted))
    return regular_season(pa.concat_tables(parts).to_pandas())


def clutch_plays(plays):
    """every play in order, with the margin before it and whether it was clutch time"""
    team = pd.to_numeric(plays.playerteamId.fillna(plays.teamId))
    # older seasons use team 0 for team turnovers and h or v for sides
    team = team.mask(team.eq(0) & plays.location.eq("h"), plays.home_team_id)
    team = team.mask(team.eq(0) & plays.location.eq("v"), plays.away_team_id)
    clock = plays.clock.str.extract(r"PT(\d+)M([\d.]+)S").astype(float)
    p = plays.assign(
        secs = clock[0] * 60 + clock[1],
        order = plays.orderNumber.fillna(plays.actionNumber),
        team = team,
    ).sort_values(["game_id", "period", "secs", "order"], ascending = [True, True, False, True])
    # older seasons leave the score blank or 0-0
    score = p[["scoreHome", "scoreAway"]].where(p.scoreHome.gt(0) & p.scoreAway.gt(0))
    p[["scoreHome", "scoreAway"]] = score.groupby(p.game_id).ffill()
    before = p.groupby("game_id")[["scoreHome", "scoreAway"]].shift()
    p["clutch"] = (p.secs <= 300) & ((before.scoreHome - before.scoreAway).abs() <= 5)
    # skip shots at the final buzzer
    last_secs = p.groupby(["game_id", "period"]).secs.shift().clip(upper = 300)
    p["clutch_time"] = p.clutch & (last_secs > p.secs)
    return p


def summarize(plays, games):
    p = clutch_plays(plays.merge(games, on = "game_id"))
    p = p[p.game_id.isin(p.game_id[p.clutch_time]) & p.clutch]
    sides = []
    for side, other in (("home", "away"), ("away", "home")):
        shot = p.actionType.isin(SHOTS) & (p.team == p[f"{side}_team_id"])
        sides.append(
            pd.DataFrame(
                {
                    "season": p.season,
                    "team_id": p[f"{side}_team_id"],
                    "game_id": p.game_id,
                    "won": p[f"{side}_pts"] > p[f"{other}_pts"],
                    "fga": shot,
                    # 2019-20 also has ": Made"
                    "fgm": shot & p.shotResult.str.endswith("Made", na = False),
                    "turnovers": p.actionType.isin(TURNOVERS) & (p.team == p[f"{side}_team_id"]),
                }
            )
        )
    by_game = (
        pd.concat(sides)
        .groupby(["season", "team_id", "game_id"])
        .agg({"won": "first", "fga": "sum", "fgm": "sum", "turnovers": "sum"})
    )
    t = by_game.groupby(["season", "team_id"]).sum()
    t["games"] = by_game.groupby(["season", "team_id"]).size()
    t["wins"] = t.won.astype(int)
    t["losses"] = t.games - t.wins
    t["fg_pct"] = (t.fgm / t.fga).round(3)
    seen = games[games.game_id.isin(plays.game_id)]
    t["through_date"] = seen.groupby("season").game_date.max().reindex(t.index, level = 0)
    columns = ["games", "wins", "losses", "fg_pct", "turnovers", "through_date"]
    return t[columns].reset_index()


def late_scores(plays, games):
    """the score at 5:00 left in the 4th quarter, then each time it changes"""
    p = clutch_plays(plays.merge(games, on = "game_id"))
    p = p[p.period.eq(4)]
    score = ["scoreHome", "scoreAway"]
    late = p.secs.le(300)
    # the score before the first play
    first = late & ~late.groupby(p.game_id).shift(fill_value = False)
    start = p.groupby("game_id")[score].shift()[first].assign(game_id = p.game_id, secs = 300.0)
    rows = pd.concat([start, p[late][["game_id", "secs", *score]]])
    rows["secs"] = rows.secs.astype(int)  # 59.4 seconds left is "under a minute"
    rows = rows.dropna(subset = score).sort_values(
        ["game_id", "secs"], ascending = [True, False], kind = "stable"
    )
    # keep the last change in each second
    rows = rows.drop_duplicates(["game_id", "secs"], keep = "last")
    rows = rows[~rows.groupby("game_id")[score].shift().eq(rows[score]).all(axis = 1)]
    rows = rows.rename(columns = {"scoreHome": "home_score", "scoreAway": "away_score"})
    columns = ["game_id", "secs", "home_score", "away_score"]
    return rows[columns].astype({"home_score": int, "away_score": int})


if __name__ == "__main__":
    load_dotenv()
    if not RAW.exists():
        RAW.parent.mkdir(exist_ok = True)
        part = RAW.with_suffix(".part")
        with urlopen(SOURCE + RAW.name) as response, open(part, "wb") as file:
            shutil.copyfileobj(response, file)
        part.rename(RAW)
    plays = late_plays(RAW)
    with psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("select * from games")
        games = pd.DataFrame(cur.fetchall(), columns = [c.name for c in cur.description])
        clutch = summarize(plays, games)
        assert not clutch.isna().any().any()
        upsert(cur, "team_clutch", ["season", "team_id"], clutch)
        upsert(cur, "late_scores", ["game_id", "secs"], late_scores(plays, games))
    print("games without play-by-play:", (~games.game_id.isin(plays.game_id)).sum())
    print("newest game:", clutch.through_date.max())
