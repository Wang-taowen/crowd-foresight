import sqlite3
import threading
from .config import DB_PATH

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  mode TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  total_days INTEGER NOT NULL,
  current_day INTEGER DEFAULT 0,
  member_count INTEGER DEFAULT 0,
  seed INTEGER DEFAULT 42,
  prompt_tokens INTEGER DEFAULT 0,
  completion_tokens INTEGER DEFAULT 0,
  calls INTEGER DEFAULT 0,
  cost_yuan REAL DEFAULT 0,
  error TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime')),
  finished_at TEXT
);
CREATE TABLE IF NOT EXISTS members (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  alias TEXT NOT NULL,
  is_pro INTEGER DEFAULT 0,
  region TEXT, age_band TEXT, edu TEXT,
  persona TEXT NOT NULL,
  join_day INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  qkey TEXT NOT NULL,
  title TEXT NOT NULL,
  detail TEXT NOT NULL,
  event_deadline TEXT NOT NULL,
  expert_prob REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pub_date TEXT, source TEXT,
  summary TEXT NOT NULL,
  qkeys TEXT NOT NULL,
  unlock_frac REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS forecasts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  qkey TEXT NOT NULL,
  alias TEXT NOT NULL,
  prob INTEGER NOT NULL,
  rationale TEXT,
  evidence_ids TEXT,
  trigger TEXT,
  version INTEGER DEFAULT 1,
  day INTEGER NOT NULL,
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  qkey TEXT NOT NULL,
  alias TEXT NOT NULL,
  target_alias TEXT,
  text TEXT NOT NULL,
  likes INTEGER DEFAULT 0,
  day INTEGER NOT NULL,
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS teams (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  qkey TEXT NOT NULL,
  leader TEXT NOT NULL,
  members TEXT NOT NULL,
  memo TEXT,
  day INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  qkey TEXT NOT NULL,
  day INTEGER NOT NULL,
  seq INTEGER NOT NULL,
  mean_prob REAL NOT NULL,
  n_members INTEGER NOT NULL,
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  day INTEGER NOT NULL,
  etype TEXT NOT NULL,
  alias TEXT, qkey TEXT,
  payload TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS summaries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  qkey TEXT NOT NULL,
  kind TEXT NOT NULL,
  content TEXT NOT NULL,
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
"""

def connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn

def init_db():
    with _lock:
        conn = connect()
        with conn:
            conn.executescript(SCHEMA)
        conn.close()

def query(sql, args=()):
    with _lock:
        conn = connect()
        try:
            rows = conn.execute(sql, args).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

def execute(sql, args=()):
    with _lock:
        conn = connect()
        try:
            with conn:
                cur = conn.execute(sql, args)
                return cur.lastrowid
        finally:
            conn.close()

def executemany(sql, rows):
    with _lock:
        conn = connect()
        try:
            with conn:
                conn.executemany(sql, rows)
        finally:
            conn.close()
