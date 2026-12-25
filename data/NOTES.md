# Data notes

Checked on 2026-12-19.

## Decision

The data comes from [Historical NBA Data and Player Box Scores](https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores) by Eoin Moore (CC0, updated nightly).

The first choice was [nbadb](https://www.kaggle.com/datasets/wyattowalsh/basketball). It was rejected because it is out of date:

- Its newest game in `game.csv` is 2023-06-12, and four other game files end at the same season.
- It has no 2012-13 regular season games.
- Its last Kaggle update was 2026-06-29, and its GitHub daily update has no successful run.
- Its 2.3 GB SQLite file was not checked.

Where the two overlap they agree: 3 of 14,199 shared regular season games have different scores.

## Day 1 questions

| Question | Answer |
|---|---|
| Newest game date | 2026-12-18 |
| One row per team per game with points, shooting, rebounds and turnovers? | Yes, `TeamStatistics.csv` |
| Clutch and play-by-play filled in? | Play-by-play yes, 19 million rows (`PlayByPlay.parquet`). No ready-made clutch table, so clutch numbers would be computed from it. |
| File size, and is there Parquet? | 1.9 GB in total. The three files used here are 48 MB of CSV. Play-by-play is Parquet (944 MB). |
| Future schedule rows? | Yes, `LeagueSchedule26_27.csv`. 820 regular season games not yet played, through 2027-04-11. |

## Output

`python data/trim_raw.py` downloads the source files (no Kaggle login needed), checks them, writes Parquet to `data/out` (not in git) and uploads a copy to the private Hugging Face dataset `nba-ai-and-prediction-project`. It needs `pip install -r data/requirements.txt` and `HF_TOKEN`.

| File | Rows | Columns |
|---|---|---|
| `teams` | 30 | team_id, name, abbreviation |
| `games` | 19,528 | game_id, game_date, season, home_team_id, away_team_id, home_pts, away_pts, home_win |
| `team_box` | 39,056 | game_id, team_id, is_home, pts, fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, ast, tov |

Regular season only, 2010-11 to 2026-27 so far. Full seasons have 1,230 games. The exceptions are 2011-12 (990), 2012-13 (1,229), 2019-20 (1,059) and 2020-21 (1,080).

## Source quirks

Handled in `trim_raw.py`:

- `gameType` is blank for most of 2021-22, and NBA Cup games have their own label in 2023-24. Regular season games are picked by game ID instead (prefix `002`).
- Postponed games can leave an extra box score row with team ID 0 (0022500651 and 0022500652).
- Game 0021000028 is listed as 90-90. Memphis won 91-90 by its quarter scores and shooting line.
- The Spurs are abbreviated `SAN`. This is changed to `SAS`.
- The team list includes All-Star and overseas teams.

Left as is:

- In 0021700732 (Suns) and 0021100676 (Pacers) the points are 1 or 2 off what the shooting line adds up to. The final scores are used.

## Daily refresh

`.github/workflows/daily.yml` runs every day at 12:50 am PST (08:50 UTC), though GitHub can start it hours late. It needs the `NBA_WRITE_DATABASE_URL` GitHub secret.

- `refresh_nbadb.py` updates the current season in `games` and `team_box`.
- `schedule_update.py` replaces the `schedule` table with `LeagueSchedule26_27.csv` from the same dataset. The guides use cdn.nba.com, but it refuses scripts (403, checked 2026-12-20). On that date all 414 played games matched the schedule on date and teams.
- The run fails if a game from more than 3 days ago has no score, so stale data is noticed.

## Clutch

`load_clutch.py` turns the play-by-play into `team_clutch` and `late_scores`. `.github/workflows/clutch.yml` runs it every Monday at 11:47 UTC, not daily, because the file is 944 MB. To run it by hand, delete `data/raw/PlayByPlay.parquet` first to get newer games.

- Clutch is the last 5 minutes of the 4th quarter or overtime with the score within 5.
- Ten published NBA.com 2025-26 clutch records all match. Shooting and turnovers follow the same rule but were not checked against a published number.
- No net rating. It came out up to 13 points away from published NBA.com figures, whichever way possessions were counted.
- Eight games from March 2020 have no play-by-play, so 2019-20 can be a game or two short for some teams.
- Before 2019-20 a blank score is stored as 0-0, and team turnovers have team ID 0 with `h` or `v` in `location`.
- `late_scores` keeps the score at 5:00 left in the 4th and each change after, about 12 rows a game (19 MB for 2010-11 on). The full play-by-play would be about 200 MB a season, too big for the free database.
- Checked on 2026-12-25: 5.6% of games are tied after regulation (NBA: about 6%), the last score matches the final in 99.97% of the rest, and teams down 5+ in the last minute won 0.9%.
