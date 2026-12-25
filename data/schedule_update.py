"""Replace the schedule table with the current season's regular season schedule.

Uses the schedule file in the Eoin Moore dataset, because cdn.nba.com refuses scripts.
Fails when games that should have been played are missing, so stale data is noticed.
Needs NBA_WRITE_DATABASE_URL. Run after refresh_nbadb.py with: python data/schedule_update.py
"""

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import psycopg
from dotenv import load_dotenv

from load_nbadb import upsert
from trim_raw import read, regular_season


def season_file(today):
    """The season's file from October on. Until then the last season's file is still the newest."""
    start = today.year if today.month >= 10 else today.year - 1
    return f"LeagueSchedule{start % 100}_{(start + 1) % 100}.csv"


def trim_schedule(raw, team_ids):
    s = regular_season(raw)
    # NBA Cup games have no real teams until the matchups are known.
    s = s[s.homeTeamId.isin(team_ids) & s.awayTeamId.isin(team_ids)]
    return pd.DataFrame(
        {
            "game_id": s.game_id,
            "game_date": pd.to_datetime(s.gameDateTimeEst).dt.date,
            "home_team_id": s.homeTeamId,
            "away_team_id": s.awayTeamId,
        }
    )


if __name__ == "__main__":
    load_dotenv()
    today = datetime.now(ZoneInfo("America/New_York")).date()
    raw = read(season_file(today))
    with psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("select team_id from teams")
        schedule = trim_schedule(raw, [row[0] for row in cur])
        assert len(schedule) and schedule.game_id.is_unique
        cur.execute("delete from schedule")  # drops games that were moved or cancelled
        upsert(cur, "schedule", ["game_id"], schedule)
        # Three days of slack for a late dataset update.
        cur.execute(
            "select count(*) from schedule s where game_date < %s "
            "and not exists (select from games g where g.game_id = s.game_id)",
            [today - timedelta(days=3)],
        )
        missing = cur.fetchone()[0]
    print(
        f"upcoming games: {(schedule.game_date >= today).sum()}, through {schedule.game_date.max()}"
    )
    if missing:
        raise SystemExit(f"{missing} games from more than 3 days ago have no score. Data is stale.")
