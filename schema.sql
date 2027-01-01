-- Tables are prefixed "camp_" so they can share a Supabase project safely.
create table camp_camps (
  id bigint generated always as identity primary key,
  name text not null check (length(name) between 1 and 200),
  details text not null default '' check (length(details) <= 5000),
  link text not null default '' check (link = '' or link ~* '^https?://'),
  registration_opens date,
  hours text not null default '' check (length(hours) <= 200),
  ages text not null default '' check (length(ages) <= 200),
  location text not null default '' check (length(location) <= 200)
);
create table camp_sessions (
  id bigint generated always as identity primary key,
  camp_id bigint not null references camp_camps(id) on delete cascade,
  start_date date not null,
  end_date date not null check (end_date >= start_date)
);
create index on camp_sessions (camp_id);
create table camp_kids (
  id bigint generated always as identity primary key,
  name text not null check (length(name) between 1 and 80),
  family text not null check (length(family) between 1 and 80),
  unique (name, family)
);
create table camp_signups (
  session_id bigint not null references camp_sessions(id) on delete cascade,
  kid_id bigint not null references camp_kids(id) on delete cascade,
  primary key (session_id, kid_id)
);
create index on camp_signups (kid_id);

-- The planner is deliberately open: anyone with the app can read and edit these
-- four tables. The publishable key gains nothing on any other table.
do $$ declare t text; begin
  foreach t in array array['camp_camps','camp_sessions','camp_kids','camp_signups'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy "open planner" on %I for all to anon using (true) with check (true)', t);
    execute format('grant select, insert, update, delete on %I to anon', t);
  end loop;
end $$;
