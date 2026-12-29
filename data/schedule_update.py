# replace the schedule with the current season's
#
# run from the repo root after refresh_nbadb.py with: python data/schedule_update.py

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from load_nbadb import upsert
from trim_raw import read, regular_season
import os
import pandas as pd
import psycopg

# the season's file, which changes in october
def season_file(today):
    start = today.year if today.month >= 10 else today.year - 1
    return f"LeagueSchedule{start % 100}_{(start + 1) % 100}.csv"

def trim_schedule(raw, team_ids):
    s = regular_season(raw)
    # nba cup games have no teams until the matchups are known
    s = s[s.homeTeamId.isin(team_ids) & s.awayTeamId.isin(team_ids)]

    return pd.DataFrame(
        {
            "game_id": s.game_id,
            "game_date": pd.to_datetime(s.gameDateTimeEst).dt.date,
            "home_team_id": s.homeTeamId,
            "away_team_id": s.awayTeamId
        })

if __name__ == "__main__":
    load_dotenv()
    today = datetime.now(ZoneInfo("America/New_York")).date()
    raw = read(season_file(today))

    with (
        psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"]) as connection,
        connection.cursor() as cursor
    ):
        cursor.execute("select team_id from teams")
        schedule = trim_schedule(raw, [row[0] for row in cursor])
        assert len(schedule) and schedule.game_id.is_unique
        cursor.execute("delete from schedule")  # drops moved or cancelled games
        upsert(cursor, "schedule", ["game_id"], schedule)

        # three days of slack for a late dataset update
        sql = """
            select count(*) from schedule s
            where game_date < %s
              and not exists (select from games g where g.game_id = s.game_id)
        """
        cursor.execute(sql, [today - timedelta(days = 3)])
        missing = cursor.fetchone()[0]

    print(
        f"upcoming games: {(schedule.game_date >= today).sum()}, through {schedule.game_date.max()}"
    )

    if missing:
        raise SystemExit(f"{missing} games from more than 3 days ago have no score. Data is stale.")
