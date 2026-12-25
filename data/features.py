"""The prediction model's inputs: one row per game, from games played before it.

Training and the API both call build_features, so the math is written only once. It uses no
extra libraries, which keeps the API small.
Run with: python data/features.py (needs NBA_WRITE_DATABASE_URL). It splits the rows by season into
data/out/features. Add --upload to push them to the private Hugging Face dataset (needs HF_TOKEN).
"""

from collections import defaultdict

# Seasons before VALID are for training. Split by time, so the model never learns from the future.
VALID, TEST = "2025-26", "2026-27"
MIN_GAMES = 5  # averages over fewer games are too thin to learn from
FEATURES = [
    f"{side}_{stat}"
    for side in ("home", "away")
    for stat in ("win_pct", "last10_win_pct", "last10_pts", "last10_pts_allowed", "rest_days")
]


def team_features(past, game_date):
    """One team's numbers from its (date, points, points allowed) this season, oldest first."""
    last10 = past[-10:]
    return {
        "win_pct": sum(pts > allowed for _, pts, allowed in past) / len(past),
        "last10_win_pct": sum(pts > allowed for _, pts, allowed in last10) / len(last10),
        "last10_pts": sum(pts for _, pts, _ in last10) / len(last10),
        "last10_pts_allowed": sum(allowed for _, _, allowed in last10) / len(last10),
        "rest_days": (game_date - past[-1][0]).days - 1,  # 0 is a back-to-back
    }


def build_features(games):
    """Rows for games where both teams have played at least MIN_GAMES that season.

    games are dicts with the columns of the games table. For a game that has not been played,
    leave the points as None: it gets a row with home_win None.
    """
    past = defaultdict(list)
    rows = []
    for g in sorted(games, key=lambda g: (g["game_date"], g["game_id"])):
        home = past[g["season"], g["home_team_id"]]
        away = past[g["season"], g["away_team_id"]]
        played = g["home_pts"] is not None
        if min(len(home), len(away)) >= MIN_GAMES:
            row = {
                k: g[k] for k in ("game_id", "game_date", "season", "home_team_id", "away_team_id")
            }
            for side, team in (("home", home), ("away", away)):
                for stat, value in team_features(team, g["game_date"]).items():
                    row[f"{side}_{stat}"] = value
            row["home_win"] = int(g["home_pts"] > g["away_pts"]) if played else None
            rows.append(row)
        # Only now, after its own row is built, does this game count for later ones.
        if played:
            home.append((g["game_date"], g["home_pts"], g["away_pts"]))
            away.append((g["game_date"], g["away_pts"], g["home_pts"]))
    return rows


if __name__ == "__main__":
    import os
    import sys

    import pandas as pd
    import psycopg
    from dotenv import load_dotenv
    from psycopg.rows import dict_row

    from trim_raw import OUT, upload

    load_dotenv()
    with psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"], row_factory=dict_row) as conn:
        games = conn.execute("select * from games").fetchall()
    df = pd.DataFrame(build_features(games))
    assert not df.isna().any().any()
    folder = OUT / "features"
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in (
        ("train", df[df.season < VALID]),
        ("validation", df[df.season == VALID]),
        ("test", df[df.season == TEST]),
    ):
        rows.to_parquet(folder / f"{name}.parquet", index=False)
        print(
            f"{name}: {len(rows)} rows, {rows.season.min()} to {rows.season.max()}, "
            f"home teams won {rows.home_win.mean():.1%}"
        )
    if "--upload" in sys.argv:
        upload()
