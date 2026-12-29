"""the win model's inputs, one row per game

run from the repo root with: python data/features.py
"""

from collections import defaultdict

MIN_GAMES = 5  # fewer games are too thin to learn from
FEATURES = [
    f"{side}_{stat}"
    for side in ("home", "away")
    for stat in ("win_pct", "last10_win_pct", "last10_pts", "last10_pts_allowed", "rest_days")
]


def team_features(past, game_date):
    """one team's numbers from its (date, points, points allowed) this season, oldest first"""
    last10 = past[-10:]
    return {
        "win_pct": sum(pts > allowed for _, pts, allowed in past) / len(past),
        "last10_win_pct": sum(pts > allowed for _, pts, allowed in last10) / len(last10),
        "last10_pts": sum(pts for _, pts, _ in last10) / len(last10),
        "last10_pts_allowed": sum(allowed for _, _, allowed in last10) / len(last10),
        "rest_days": (game_date - past[-1][0]).days - 1,  # 0 is a back-to-back
    }


def build_features(games):
    """rows for games where both teams have played at least MIN_GAMES that season"""
    past = defaultdict(list)
    rows = []
    for g in sorted(games, key = lambda g: (g["game_date"], g["game_id"])):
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
        # added last, so a game never feeds its own inputs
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
    with psycopg.connect(os.environ["NBA_WRITE_DATABASE_URL"], row_factory = dict_row) as conn:
        games = conn.execute("select * from games").fetchall()
    df = pd.DataFrame(build_features(games))
    assert not df.isna().any().any()
    # split by time, so the model never learns from the future
    *_, validation, test = sorted(set(df.season))
    folder = OUT / "features"
    folder.mkdir(parents = True, exist_ok = True)
    for name, rows in (
        ("train", df[df.season < validation]),
        ("validation", df[df.season == validation]),
        ("test", df[df.season == test]),
    ):
        rows.to_parquet(folder / f"{name}.parquet", index = False)
        print(
            f"{name}: {len(rows)} rows, {rows.season.min()} to {rows.season.max()}, "
            f"home teams won {rows.home_win.mean():.1%}"
        )
    if "--upload" in sys.argv:
        upload()
