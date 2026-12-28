"""Small SQLite layer. JSON columns are encoded and decoded here."""
import json
import sqlite3
import threading
import time
import uuid

from . import config

_lock = threading.RLock()
_conn = None
JSON_COLS = {"options", "words", "hashtags", "platforms", "seen"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, source TEXT, title TEXT, status TEXT,
  stage TEXT, progress REAL, error TEXT, options TEXT, src_path TEXT, duration REAL,
  automation_id TEXT, created REAL);
CREATE TABLE IF NOT EXISTS clips(id TEXT PRIMARY KEY, project_id TEXT, idx INTEGER, start REAL,
  "end" REAL, title TEXT, hook TEXT, cta TEXT, description TEXT, hashtags TEXT, score INTEGER,
  reason TEXT, words TEXT, options TEXT, status TEXT, error TEXT, version INTEGER, length REAL, created REAL);
CREATE TABLE IF NOT EXISTS posts(id TEXT PRIMARY KEY, clip_id TEXT, due REAL, platforms TEXT,
  status TEXT, error TEXT, created REAL);
CREATE TABLE IF NOT EXISTS automations(id TEXT PRIMARY KEY, url TEXT, options TEXT, enabled INTEGER,
  seen TEXT, auto_post INTEGER, min_score INTEGER, last_check REAL, error TEXT, created REAL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""
TABLES = {"projects", "clips", "posts", "automations"}


def connect():
    global _conn
    with _lock:
        if _conn:
            _conn.close()
        config.ensure_dirs()
        _conn = sqlite3.connect(config.DATA / "shortsmith.db", check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.executescript(SCHEMA)
        _conn.commit()


def _row(r):
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        d[k] = json.loads(d[k]) if d[k] else None
    return d


def _enc(d):
    return {k: json.dumps(v) if k in JSON_COLS else v for k, v in d.items()}


def insert(table, **vals):
    assert table in TABLES
    vals = {"id": uuid.uuid4().hex[:12], "created": time.time(), **vals}
    e = _enc(vals)
    cols = ",".join(f'"{k}"' for k in e)
    with _lock:
        _conn.execute(f"INSERT INTO {table}({cols}) VALUES({','.join('?' * len(e))})", list(e.values()))
        _conn.commit()
    return get(table, vals["id"])


def update(table, id, **vals):
    assert table in TABLES
    e = _enc(vals)
    with _lock:
        _conn.execute(f"UPDATE {table} SET {','.join(f'{chr(34)}{k}{chr(34)}=?' for k in e)} WHERE id=?",
                      [*e.values(), id])
        _conn.commit()


def get(table, id):
    assert table in TABLES
    with _lock:
        return _row(_conn.execute(f"SELECT * FROM {table} WHERE id=?", (id,)).fetchone())


def query(table, where="1", args=(), order="created DESC"):
    """`where` and `order` are trusted literals from this package, never user input."""
    assert table in TABLES
    with _lock:
        return [_row(r) for r in _conn.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY {order}", args)]


def delete(table, where, args):
    assert table in TABLES
    with _lock:
        _conn.execute(f"DELETE FROM {table} WHERE {where}", args)
        _conn.commit()


def settings():
    with _lock:
        saved = {r["key"]: json.loads(r["value"]) for r in _conn.execute("SELECT * FROM settings")}
    return {**config.DEFAULT_SETTINGS, **saved}


def save_settings(vals):
    with _lock:
        for k, v in vals.items():
            if k in config.DEFAULT_SETTINGS:
                _conn.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v)))
        _conn.commit()
