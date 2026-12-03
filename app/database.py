"""SQLite connection and table creation."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "trailside.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaign_daily (
    date TEXT NOT NULL,
    platform TEXT NOT NULL,
    account_id TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    campaign_name TEXT NOT NULL,
    currency TEXT NOT NULL,
    spend_cents INTEGER NOT NULL,
    impressions INTEGER NOT NULL,
    clicks INTEGER NOT NULL,
    purchases INTEGER NOT NULL,
    revenue_cents INTEGER NOT NULL,
    UNIQUE (platform, account_id, campaign_id, date)
)
"""


@contextmanager
def connect():
    """One transaction: commits on success, rolls back on error, always closes."""
    conn = sqlite3.connect(os.environ.get("TRAILSIDE_DB", DEFAULT_DB))
    try:
        with conn:
            conn.execute(SCHEMA)
            yield conn
    finally:
        conn.close()
