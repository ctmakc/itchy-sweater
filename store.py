"""Everything a sweater remembers. One SQLite file on the Sprite's own disk."""
import sqlite3
import threading
import time

SCHEMA = """
create table if not exists sweater(id integer primary key, kind text not null, key text not null unique,
  tz text, name text, created real not null);
create table if not exists promise(id integer primary key, sweater int not null references sweater(id) on delete cascade,
  what text not null, tag text not null, created real not null, due real not null, level int not null default 0,
  status text not null default 'open', closed real, last_line text);
create index if not exists promise_open on promise(status, due);
create table if not exists nap(start real primary key, stop real not null, why text);
create table if not exists seen(id text primary key, at real not null);
create table if not exists kv(k text primary key, v text);
"""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.db.executescript("pragma journal_mode=wal; pragma synchronous=normal; pragma foreign_keys=on;" + SCHEMA)

    def q(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, a).fetchall()]

    def x(self, sql, *a):
        with self.lock:
            c = self.db.execute(sql, a)
            return c.lastrowid if sql.lstrip()[:6].lower() == "insert" else c.rowcount

    def get(self, k, default=None):
        r = self.q("select v from kv where k=?", k)
        return r[0]["v"] if r else default

    def put(self, k, v):
        self.x("insert into kv values(?,?) on conflict(k) do update set v=excluded.v", k, str(v))

    def first_time(self, key):
        """True once per key: Telegram retries, and a retry must not become a second promise."""
        with self.lock:
            return self.db.execute("insert or ignore into seen values(?,?)", (key, time.time())).rowcount == 1

    def sweater(self, kind, key, tz=None, name=None):
        with self.lock:
            r = self.q("select * from sweater where key=?", key)
            if r:
                return r[0]
            self.x("insert into sweater(kind,key,tz,name,created) values(?,?,?,?,?)", kind, key, tz, name, time.time())
            return self.q("select * from sweater where key=?", key)[0]

    def open(self, sid):
        return self.q("select * from promise where sweater=? and status='open' order by due", sid)

    def rows(self, sid, limit=40):
        r = self.q("select id,what,tag,status,closed from promise where sweater=? and status!='open' "
                   "order by closed desc limit ?", sid, limit)
        return r[::-1]

    def close(self, pid, status):
        """Atomic: a promise is kept or broken once, whoever gets there first."""
        return self.x("update promise set status=?, closed=? where id=? and status='open'", status, time.time(), pid) == 1
