-- Core tables. Run as nba_writer (NBA_WRITE_DATABASE_URL), which owns them.
create table teams (
  team_id int primary key,
  name text not null,
  abbreviation text not null
);

create table games (
  game_id text primary key,
  game_date date not null,
  season text not null,
  home_team_id int not null references teams,
  away_team_id int not null references teams,
  home_pts int,
  away_pts int,
  home_win smallint
);

create table team_box (
  game_id text references games,
  team_id int references teams,
  is_home boolean,
  pts int, fgm int, fga int, fg3m int, fg3a int, ftm int, fta int,
  oreb int, dreb int, ast int, tov int,
  primary key (game_id, team_id)
);

create table schedule (
  game_id text primary key,
  game_date date not null,
  home_team_id int references teams,
  away_team_id int references teams
);

create index on games (game_date);
create index on team_box (team_id);

-- No policies, so Supabase's public API cannot read these. The owner still can.
alter table teams enable row level security;
alter table games enable row level security;
alter table team_box enable row level security;
alter table schedule enable row level security;
