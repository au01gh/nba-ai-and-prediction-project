-- playoff, play-in, and nba cup games, run as nba_writer
create table postseason (
  game_id text primary key,
  game_date date not null,
  season text not null,
  event text not null check (event in ('playoffs', 'play-in', 'cup')),
  round text not null,
  home_team_id int not null references teams,
  away_team_id int not null references teams,
  home_pts int not null,
  away_pts int not null
);

alter table postseason enable row level security;
grant select on postseason to nba_reader;
create policy reader_all on postseason for select to nba_reader using (true);