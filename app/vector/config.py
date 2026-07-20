"""Shared configuration helpers (env loading, defaults)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

DEFAULT_COLLECTOR_DB_PATH = str(_REPO_ROOT / "data" / "collector.db")
DEFAULT_CHROMA_DIR = str(_REPO_ROOT / "data" / "chroma")
DEFAULT_STATE_DB_PATH = str(_REPO_ROOT / "data" / "state.db")
DEFAULT_CHROMA_COLLECTION = "work_history"
DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 120
DEFAULT_RETRIEVAL_K = 5
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_CHAT_MODEL = "gpt-4o-mini"


def get_openai_api_key(cli_value: str | None = None) -> str | None:
    return cli_value or os.getenv("OPENAI_API_KEY")


def get_embedding_model() -> str:
    return os.getenv("OPENAI_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)


def get_chat_model() -> str:
    return os.getenv("OPENAI_CHAT_MODEL", DEFAULT_CHAT_MODEL)


def get_collector_db_path(cli_value: str | None = None) -> str:
    return cli_value or os.getenv("COLLECTOR_DB_PATH", DEFAULT_COLLECTOR_DB_PATH)


def get_chroma_dir(cli_value: str | None = None) -> str:
    return cli_value or os.getenv("CHROMA_DIR", DEFAULT_CHROMA_DIR)


def get_chroma_collection(cli_value: str | None = None) -> str:
    return cli_value or os.getenv("CHROMA_COLLECTION", DEFAULT_CHROMA_COLLECTION)


def get_state_db_path(cli_value: str | None = None) -> str:
    return cli_value or os.getenv("STATE_DB_PATH", DEFAULT_STATE_DB_PATH)


def get_chunk_size(cli_value: int | None = None) -> int:
    return cli_value or int(os.getenv("CHUNK_SIZE", DEFAULT_CHUNK_SIZE))


def get_chunk_overlap(cli_value: int | None = None) -> int:
    return cli_value or int(os.getenv("CHUNK_OVERLAP", DEFAULT_CHUNK_OVERLAP))


def get_retrieval_k(cli_value: int | None = None) -> int:
    return cli_value or int(os.getenv("RETRIEVAL_K", DEFAULT_RETRIEVAL_K))
