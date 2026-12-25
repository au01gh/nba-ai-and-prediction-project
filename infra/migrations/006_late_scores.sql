-- The score through the last 5 minutes of the 4th quarter, filled by data/load_clutch.py.
-- One row each time the score changes, plus the score at 5:00. A row holds from secs down to
-- the next row's secs (or 0), so "trailing by 5 with under a minute left" is answerable.
-- The full play-by-play is too big for the free database (about 200 MB a season); this is ~2 MB.
-- Run as nba_writer (NBA_WRITE_DATABASE_URL).
create table late_scores (
  game_id text references games,
  secs smallint check (secs between 0 and 300), -- seconds left in the 4th quarter
  home_score smallint not null,
  away_score smallint not null,
  primary key (game_id, secs)
);

alter table late_scores enable row level security;
grant select on late_scores to nba_reader;
create policy reader_all on late_scores for select to nba_reader using (true);
