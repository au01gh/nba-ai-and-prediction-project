-- Read-only login for the agent's tools (Runbook 0.6). NBA_READ_DATABASE_URL logs in as this role.
-- The password is not stored here. Set it with: alter role nba_reader password '...';
create role nba_reader login;
grant usage on schema public to nba_reader;

-- Run the rest as nba_writer, which owns the tables.
grant select on teams, games, team_box, schedule to nba_reader;
create policy reader_all on teams for select to nba_reader using (true);
create policy reader_all on games for select to nba_reader using (true);
create policy reader_all on team_box for select to nba_reader using (true);
create policy reader_all on schedule for select to nba_reader using (true);
