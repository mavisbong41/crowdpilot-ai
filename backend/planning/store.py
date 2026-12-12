from contextlib import contextmanager, closing
import sqlite3

from fastapi import HTTPException


SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY,
    tenant TEXT NOT NULL,
    venue TEXT NOT NULL,
    author TEXT NOT NULL,
    revision INTEGER NOT NULL,
    state TEXT NOT NULL,
    digest TEXT NOT NULL,
    payload TEXT NOT NULL,
    expires INTEGER NOT NULL,
    reviewer TEXT,
    receipt TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS scope ON plans(tenant, venue);
CREATE TABLE IF NOT EXISTS versions (
    plan_id TEXT NOT NULL REFERENCES plans(id),
    revision INTEGER NOT NULL,
    digest TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(plan_id, revision)
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id TEXT NOT NULL REFERENCES plans(id),
    revision INTEGER NOT NULL,
    actor TEXT NOT NULL,
    event TEXT NOT NULL,
    created TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


@contextmanager
def transaction(path, write=False):
    with closing(sqlite3.connect(path, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def scoped(db, actor, plan_id):
    row = db.execute("SELECT * FROM plans WHERE id=? AND tenant=? AND venue=?",
                     (plan_id, actor.tenant, actor.venue)).fetchone()
    if row is None:
        raise HTTPException(404, "Plan unavailable in this workspace")
    return row


def audit(db, actor, row, event):
    db.execute("INSERT INTO events(plan_id,revision,actor,event) VALUES (?,?,?,?)",
               (row["id"], row["revision"], actor.subject, event))
