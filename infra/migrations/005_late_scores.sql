-- scores in the last 5 minutes of the 4th quarter, run as nba_writer
create table late_scores (
  game_id text references games,
  secs smallint check (secs between 0 and 300), -- seconds left
  home_score smallint not null,
  away_score smallint not null,
  primary key (game_id, secs)
);

alter table late_scores enable row level security;
grant select on late_scores to nba_reader;
create policy reader_all on late_scores for select to nba_reader using (true);