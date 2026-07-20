"""Read-only access to the collector's SQLite DB (app.collector's documents table).

This tool never writes to the collector DB -- it opens it with SQLite's
``mode=ro`` URI flag so an accidental write raises instead of silently
corrupting the upstream collector's data.
"""
import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SourceDocument:
    id: int
    source_type: str
    client: str
    project_id: str
    external_id: str
    source_path: str | None
    title: str | None
    content: str
    occurred_at: str | None
    extra: str | None
    ingested_at: str


def connect(db_path: str) -> sqlite3.Connection:
    if not Path(db_path).exists():
        raise FileNotFoundError(
            f"collector DB not found at {db_path!r}. Run app.collector.main first, "
            "or set COLLECTOR_DB_PATH / --collector-db-path."
        )
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def fetch_new_documents(
    conn: sqlite3.Connection, watermark: str | None
) -> list[SourceDocument]:
    """Return documents inserted or updated since ``watermark`` (a stored ingested_at).

    Ordered by (ingested_at, id) so the caller can safely advance the watermark
    to the max ingested_at among the returned rows once they're all processed.
    """
    if watermark is None:
        rows = conn.execute(
            "SELECT * FROM documents ORDER BY ingested_at, id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM documents WHERE ingested_at > ? ORDER BY ingested_at, id",
            (watermark,),
        ).fetchall()
    return [SourceDocument(**dict(row)) for row in rows]
