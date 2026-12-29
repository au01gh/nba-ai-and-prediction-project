-- one row per question for the daily caps, run as nba_writer
create table question_log (
  id bigint generated always as identity primary key,
  user_id uuid not null,
  asked_at timestamptz not null default now()
);
create index on question_log (asked_at);

alter table question_log enable row level security;
grant select, insert, delete on question_log to nba_reader;
create policy reader_all on question_log for all to nba_reader using (true) with check (true);