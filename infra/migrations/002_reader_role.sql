-- read-only login, with its password set by: alter role nba_reader password '...'
create role nba_reader login;
grant usage on schema public to nba_reader;

-- run the rest as nba_writer
grant select on teams, games, team_box, schedule to nba_reader;
create policy reader_all on teams for select to nba_reader using (true);
create policy reader_all on games for select to nba_reader using (true);
create policy reader_all on team_box for select to nba_reader using (true);
create policy reader_all on schedule for select to nba_reader using (true);