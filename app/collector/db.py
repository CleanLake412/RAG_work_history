"""Shared SQLite storage for collected documents.

Every sub-tool (folder scan, Chatwork, Backlog, ...) writes into the same
``documents`` table. ``(source_type, external_id)`` is unique. Collectors for
sources that never change once ingested (e.g. Chatwork messages) can rely on
plain ``insert_document`` (INSERT OR IGNORE) for "Resume" safety. Collectors
for sources that *can* change after ingestion (e.g. a Backlog issue gaining
new comments) should use ``get_occurred_at`` to compare the source's current
updated-timestamp against what's stored, and call ``update_document`` when it
has moved forward.
"""
import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    client TEXT NOT NULL,
    project_id TEXT NOT NULL,
    external_id TEXT NOT NULL,
    source_path TEXT,
    title TEXT,
    content TEXT NOT NULL,
    occurred_at TEXT,
    extra TEXT,
    ingested_at TEXT NOT NULL,
    UNIQUE(source_type, external_id)
);

CREATE TABLE IF NOT EXISTS schedule_state (
    target_key TEXT PRIMARY KEY,
    last_run_at TEXT NOT NULL
);
"""


def connect(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def get_occurred_at(
    conn: sqlite3.Connection, source_type: str, external_id: str
) -> str | None:
    """Return the stored occurred_at for a document, or None if it isn't ingested yet.

    Source updated-timestamps (e.g. Backlog's issue.updated) can be compared against
    this to detect whether an already-ingested record has since changed upstream.
    """
    row = conn.execute(
        "SELECT occurred_at FROM documents WHERE source_type = ? AND external_id = ? LIMIT 1",
        (source_type, external_id),
    ).fetchone()
    return row[0] if row else None


def update_document(
    conn: sqlite3.Connection,
    *,
    source_type: str,
    external_id: str,
    content: str,
    ingested_at: str,
    title: str | None = None,
    occurred_at: str | None = None,
    extra: dict | None = None,
) -> None:
    """Overwrite an already-ingested document's content/metadata in place."""
    conn.execute(
        """
        UPDATE documents
        SET title = ?, content = ?, occurred_at = ?, extra = ?, ingested_at = ?
        WHERE source_type = ? AND external_id = ?
        """,
        (
            title,
            content,
            occurred_at,
            json.dumps(extra, ensure_ascii=False) if extra is not None else None,
            ingested_at,
            source_type,
            external_id,
        ),
    )


def get_last_run_at(conn: sqlite3.Connection, target_key: str) -> str | None:
    row = conn.execute(
        "SELECT last_run_at FROM schedule_state WHERE target_key = ?", (target_key,)
    ).fetchone()
    return row[0] if row else None


def set_last_run_at(conn: sqlite3.Connection, target_key: str, when: str) -> None:
    conn.execute(
        """
        INSERT INTO schedule_state (target_key, last_run_at) VALUES (?, ?)
        ON CONFLICT(target_key) DO UPDATE SET last_run_at = excluded.last_run_at
        """,
        (target_key, when),
    )
    conn.commit()


def insert_document(
    conn: sqlite3.Connection,
    *,
    source_type: str,
    client: str,
    project_id: str,
    external_id: str,
    content: str,
    ingested_at: str,
    source_path: str | None = None,
    title: str | None = None,
    occurred_at: str | None = None,
    extra: dict | None = None,
) -> bool:
    """Insert a document row. Returns False if it already existed."""
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO documents
            (source_type, client, project_id, external_id, source_path,
             title, content, occurred_at, extra, ingested_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source_type,
            client,
            project_id,
            external_id,
            source_path,
            title,
            content,
            occurred_at,
            json.dumps(extra, ensure_ascii=False) if extra is not None else None,
            ingested_at,
        ),
    )
    return cur.rowcount > 0
