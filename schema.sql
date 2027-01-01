-- Tables are prefixed "camp_" so they can share a Supabase project safely.
create table camp_camps (
  id bigint generated always as identity primary key,
  name text not null check (length(name) between 1 and 200),
  details text not null default '' check (length(details) <= 5000),
  link text not null default '' check (link = '' or link ~* '^https?://'),
  registration_opens date,
  registration_open boolean not null default false,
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
create table camp_parents (
  id bigint generated always as identity primary key,
  name text not null check (length(name) between 1 and 80),
  password_hash text not null
);
create unique index camp_parents_name_key on camp_parents (lower(name));
create table camp_kids (
  id bigint generated always as identity primary key,
  name text not null check (length(name) between 1 and 80),
  parent_id bigint not null references camp_parents(id) on delete cascade,
  unique (parent_id, name)
);
create table camp_signups (
  session_id bigint not null references camp_sessions(id) on delete cascade,
  kid_id bigint not null references camp_kids(id) on delete cascade,
  primary key (session_id, kid_id)
);
create index on camp_signups (kid_id);

-- app.py enforces who can change what. Anyone holding the key could bypass that,
-- so keep the key in Streamlit secrets and out of the repository.
do $$ declare t text; begin
  foreach t in array array['camp_camps','camp_sessions','camp_parents','camp_kids','camp_signups'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy "open planner" on %I for all to anon using (true) with check (true)', t);
    execute format('grant select, insert, update, delete on %I to anon', t);
  end loop;
end $$;
