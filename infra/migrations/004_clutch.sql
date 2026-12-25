-- Clutch totals per team and season, filled by data/load_clutch.py.
-- Clutch: the last 5 minutes of the 4th quarter or overtime with the score within 5.
-- Run as nba_writer (NBA_WRITE_DATABASE_URL).
create table team_clutch (
  season text,
  team_id int references teams,
  games int not null,
  wins int not null,
  losses int not null,
  fg_pct real not null,
  turnovers int not null,
  through_date date not null,
  primary key (season, team_id)
);

alter table team_clutch enable row level security;
grant select on team_clutch to nba_reader;
create policy reader_all on team_clutch for select to nba_reader using (true);
