-- clutch totals per team and season, run as nba_writer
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