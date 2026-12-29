# Data Notes

Checked on 12-19-2026

## Overview

the data comes from [NBA Dataset: Box Scores and
Stats](https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores) by
Eoin Moore (CC0: Public Domain)

## Output

`data/trim_raw.py` downloads the source files, parses them, writes
parquet to `data/out`, and uploads a copy to the Hugging Face dataset:
`nba-ai-and-prediction-project`

| File | Rows | Columns |
|---|---|---|
| `teams` | 30 | team_id, name, abbreviation |
| `games` | 19,528 | game_id, game_date, season, home_team_id, away_team_id, home_pts, away_pts, home_win |
| `team_box` | 39,056 | game_id, team_id, is_home, pts, fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, ast, tov |

note: the data is only for the regular season

## Daily Refresh

`.github/workflows/daily.yml` runs every day at 12:50 AM PST (08:50 UTC) - it needs the `NBA_WRITE_DATABASE_URL` secret

- `refresh_nbadb.py` updates the current season in `games` and `team_box`
- `schedule_update.py` replaces the `schedule` table with `LeagueSchedule26_27.csv` from the same
  dataset
- the run fails if a game from more than 3 days ago has no score - it handles stale data

## Clutch Refresh

`.github/workflows/clutch.yml` runs it every Monday at 3:49 AM PST (11:48 UTC)

- clutch = the last 5 minutes of the 4Q or OT with the score within 5 points
- `load_clutch.py` turns the play-by-play into `team_clutch` and `late_scores`
- `late_scores` keeps the score at 5:00 left in the 4Q and each change after (~12 rows a game)