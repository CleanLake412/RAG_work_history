"""Local sync-state store for this tool (separate from the collector's DB).

Tracks the ``ingested_at`` watermark up to which the collector's documents
have already been embedded into the vector store, so re-running only
processes what's new or changed since the last successful run.
"""
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sync_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_ingested_at TEXT,
    updated_at TEXT NOT NULL
);
"""


def connect(state_db_path: str) -> sqlite3.Connection:
    Path(state_db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(state_db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def get_watermark(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT last_ingested_at FROM sync_state WHERE id = 1"
    ).fetchone()
    return row[0] if row else None


def set_watermark(conn: sqlite3.Connection, watermark: str, when: str) -> None:
    conn.execute(
        """
        INSERT INTO sync_state (id, last_ingested_at, updated_at) VALUES (1, ?, ?)
        ON CONFLICT(id) DO UPDATE SET last_ingested_at = excluded.last_ingested_at,
                                       updated_at = excluded.updated_at
        """,
        (watermark, when),
    )
    conn.commit()


def reset(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM sync_state WHERE id = 1")
    conn.commit()
