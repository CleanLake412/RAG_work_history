"""Shared configuration helpers (env loading, defaults)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_DB_PATH = str(Path(__file__).resolve().parent.parent.parent / "data" / "collector.db")


def get_db_path(cli_value: str | None) -> str:
    return cli_value or os.getenv("COLLECTOR_DB_PATH", DEFAULT_DB_PATH)
