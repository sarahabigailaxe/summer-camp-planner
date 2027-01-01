"""Storage: Supabase when secrets are set, otherwise a local SQLite file."""
import sqlite3
from pathlib import Path

import streamlit as st

LOCAL_SCHEMA = """
create table if not exists camp_camps (id integer primary key, name text not null,
  details text not null default '', link text not null default '',
  registration_opens text, registration_open integer not null default 0, hours text not null default '', ages text not null default '',
  location text not null default '');
create table if not exists camp_sessions (id integer primary key,
  camp_id integer not null references camp_camps(id) on delete cascade,
  start_date text not null, end_date text not null);
create table if not exists camp_parents (id integer primary key,
  name text not null collate nocase unique, password_hash text not null);
create table if not exists camp_kids (id integer primary key, name text not null,
  parent_id integer not null references camp_parents(id) on delete cascade,
  unique (parent_id, name));
create table if not exists camp_signups (
  session_id integer not null references camp_sessions(id) on delete cascade,
  kid_id integer not null references camp_kids(id) on delete cascade,
  primary key (session_id, kid_id));
"""


class LocalStore:
    shared = False

    def __init__(self, path=Path(__file__).with_name("local.db")):
        self.path = path
        with self._db() as db:
            db.executescript(LOCAL_SCHEMA)

    def _db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("pragma foreign_keys = on")
        return db

    def _run(self, sql, args=()):
        db = self._db()
        try:
            with db:
                cur = db.execute(sql, args)
                return [dict(r) for r in cur.fetchall()], cur.lastrowid
        finally:
            db.close()

    def all(self, table):
        return self._run(f"select * from {table}")[0]

    def insert(self, table, row):
        marks = ",".join("?" * len(row))
        return self._run(
            f"insert into {table} ({','.join(row)}) values ({marks})", tuple(row.values())
        )[1]

    def add_signup(self, session_id, kid_id):
        self._run("insert or ignore into camp_signups values (?, ?)", (session_id, kid_id))

    def update(self, table, row_id, row):
        sets = ",".join(f"{k}=?" for k in row)
        self._run(f"update {table} set {sets} where id=?", (*row.values(), row_id))

    def delete(self, table, **where):
        cond = " and ".join(f"{k}=?" for k in where)
        self._run(f"delete from {table} where {cond}", tuple(where.values()))


class SupabaseStore:
    shared = True

    def __init__(self, url, key):
        from supabase import create_client

        self.db = create_client(url, key)

    def all(self, table):
        # Supabase returns at most 1000 rows per request.
        rows, order = [], "session_id" if table == "camp_signups" else "id"
        while True:
            q = self.db.table(table).select("*").order(order)
            if table == "camp_signups":
                q = q.order("kid_id")
            page = q.range(len(rows), len(rows) + 999).execute().data
            rows += page
            if len(page) < 1000:
                return rows

    def insert(self, table, row):
        return self.db.table(table).insert(row).execute().data[0].get("id")

    def add_signup(self, session_id, kid_id):
        self.db.table("camp_signups").upsert(
            {"session_id": session_id, "kid_id": kid_id}, ignore_duplicates=True
        ).execute()

    def update(self, table, row_id, row):
        self.db.table(table).update(row).eq("id", row_id).execute()

    def delete(self, table, **where):
        self.db.table(table).delete().match(where).execute()


@st.cache_resource
def get_store():
    try:
        cfg = st.secrets["supabase"]
    except (FileNotFoundError, KeyError):
        return LocalStore()
    return SupabaseStore(cfg["url"], cfg["key"])
