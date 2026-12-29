"""The catalog: one SQLite file on the Sprite."""
import datetime
import json
import sqlite3
import threading
from contextlib import contextmanager

SCHEMA = """
create table if not exists photos(
  id text primary key, scope text not null, visitor text, session_id text, created_at text not null, status text not null default 'draft',
  raw_file text not null, raw_name text not null, corners text, confidence real, turn integer default 0, clean integer default 1,
  look text, guess text, date_from text, date_to text, taken_at text, decade text, caption text default '', people text default '[]',
  finished_file text, finished_name text, box_raw text, box_finished text, box_error text, raw_sha1 text, indexed text);
create index if not exists by_date on photos(scope, status, taken_at);
create table if not exists history(
  id integer primary key, photo_id text not null, at text not null, why text not null, date_from text, date_to text, caption text, people text,
  finished_file text, finished_name text, box_finished text);
create table if not exists people(name text primary key collate nocase, uses integer not null default 1, last_used text not null);
create table if not exists corrections(
  id integer primary key, photo_id text, at text not null, look text, clue text, guess_from integer, guess_to integer, real_from integer, real_to integer,
  caption_before text, caption_after text);
create table if not exists sessions(
  id text primary key, started_at text not null, status text not null, checkpoint text, code text, ended_at text);
create table if not exists usage(day text, kind text, who text, n integer not null default 0, primary key(day, kind, who));
create table if not exists ai_cache(key text primary key, answer text not null, at text not null);
create table if not exists fixes(
  id integer primary key, photo_id text not null, who text, date_from text, date_to text, caption text, people text, note text, at text not null,
  review_id text, status text not null default 'new', voice text, unique(photo_id, review_id));
create table if not exists voices(
  id integer primary key, photo_id text not null, sha text not null, ext text not null, who text, lang text not null default 'en', at text not null,
  status text not null default 'new', heard text, words text, filed text not null default '{}', unique(photo_id, sha));
create table if not exists stored(
  archive text not null, ref text primary key, folders text not null, name text not null, bytes integer not null, sha text, at text not null);
create index if not exists stored_name on stored(name);
create table if not exists facts(id integer primary key, kind text not null, who text not null collate nocase, year integer not null, unique(kind, who));
create table if not exists picked(photo_id text primary key, box_id text not null, sha text not null);
create table if not exists kv(key text primary key, value text);
"""


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")      # fine enough to tell what came before a session
def today(): return now()[:10]


class Db:
    def __init__(self, path):
        self.path = str(path)
        self.lock = threading.RLock()                       # also held while a checkpoint is taken, so the file is never half written
        self.con = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("pragma journal_mode=delete; pragma synchronous=full;" + SCHEMA)
        for new in {"raw_sha1", "indexed"} - {c["name"] for c in self.all("pragma table_info(photos)")}: self.run(f"alter table photos add column {new} text")      # a catalog from before the archive index, or before Pinecone
        if "voice" not in {c["name"] for c in self.all("pragma table_info(fixes)")}: self.run("alter table fixes add column voice text")      # from before voice notes

    def all(self, sql, *a):
        with self.lock: return [dict(r) for r in self.con.execute(sql, a)]

    def one(self, sql, *a):
        r = self.all(sql, *a)
        return r[0] if r else None

    def run(self, sql, *a):
        with self.lock: return self.con.execute(sql, a)

    @contextmanager
    def tx(self):
        with self.lock:
            nested = self.con.in_transaction
            if not nested: self.con.execute("begin immediate")
            try: yield self
            except BaseException:
                if not nested: self.con.execute("rollback")
                raise
            else:
                if not nested: self.con.execute("commit")

    def insert(self, table, **v):
        return self.run(f"insert into {table}({','.join(v)}) values({','.join('?' * len(v))})", *v.values())

    def update(self, table, id, **v):
        self.run(f"update {table} set {','.join(k + '=?' for k in v)} where id=?", *v.values(), id)

    def get(self, key, default=None):
        r = self.one("select value from kv where key=?", key)
        return json.loads(r["value"]) if r else default

    def set(self, key, value):
        self.run("insert into kv values(?,?) on conflict(key) do update set value=excluded.value", key, json.dumps(value))

    def take(self, limits):
        """Count one use against every (kind, who, limit), or none of them. Returns the kind that is used up, if any."""
        with self.tx():
            for kind, who, limit in limits:
                r = self.one("select n from usage where day=? and kind=? and who=?", today(), kind, who)
                if (r["n"] if r else 0) >= limit: return kind
            for kind, who, _ in limits:
                self.run("insert into usage values(?,?,?,1) on conflict(day,kind,who) do update set n=n+1", today(), kind, who)

    def give_back(self, limits):
        """For a use that came to nothing."""
        with self.tx():
            for kind, who, _ in limits: self.run("update usage set n=n-1 where day=? and kind=? and who=? and n>0", today(), kind, who)

    def used(self, kind, who):
        r = self.one("select n from usage where day=? and kind=? and who=?", today(), kind, who)
        return r["n"] if r else 0

    def remember_people(self, names):
        for n in names:
            self.run("insert into people(name,last_used) values(?,?) on conflict(name) do update set uses=uses+1, last_used=excluded.last_used", n, now())

    def close(self):
        with self.lock: self.con.close()
