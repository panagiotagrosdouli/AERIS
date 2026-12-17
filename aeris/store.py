import os
import sqlite3
from contextlib import contextmanager

@contextmanager
def db():
    c=sqlite3.connect(os.environ.get("AERIS_DB","aeris.db"),timeout=10)
    c.row_factory=sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS roads(id TEXT PRIMARY KEY, name TEXT NOT NULL, lat1 REAL NOT NULL, lon1 REAL NOT NULL, lat2 REAL NOT NULL, lon2 REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, road_id TEXT NOT NULL REFERENCES roads(id), source TEXT NOT NULL, observed_at TEXT NOT NULL, positive INTEGER NOT NULL, sensitivity REAL NOT NULL, specificity REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS obs_road_time ON observations(road_id,observed_at);
        """)
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
