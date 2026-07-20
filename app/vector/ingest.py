"""Incrementally embeds new/updated collector documents into the Chroma vector store.

Usage:
    python -m app.vector.ingest [--dry-run] [--reset] [--collector-db-path PATH]
"""
import argparse
import shutil
from datetime import datetime, timezone

from . import config, source_db, state
from .chunker import build_chunks
from .vectorstore import delete_by_document_id, get_vectorstore, upsert_document_chunks


def run(
    *,
    collector_db_path: str,
    chroma_dir: str,
    collection_name: str,
    state_db_path: str,
    chunk_size: int,
    chunk_overlap: int,
    embedding_model: str,
    api_key: str | None,
    dry_run: bool,
    reset: bool,
) -> None:
    if reset:
        shutil.rmtree(chroma_dir, ignore_errors=True)
        state_conn = state.connect(state_db_path)
        state.reset(state_conn)
        print(f"Reset: cleared {chroma_dir!r} and watermark in {state_db_path!r}.")

    state_conn = state.connect(state_db_path)
    watermark = state.get_watermark(state_conn)

    src_conn = source_db.connect(collector_db_path)
    docs = source_db.fetch_new_documents(src_conn, watermark)

    if not docs:
        print(f"No new documents since watermark={watermark!r}. Nothing to do.")
        return

    print(f"Found {len(docs)} new/updated document(s) since watermark={watermark!r}.")

    total_chunks = 0
    if dry_run:
        for doc in docs:
            chunks = build_chunks(doc, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            total_chunks += len(chunks)
        print(
            f"[dry-run] would embed {total_chunks} chunk(s) across {len(docs)} document(s); "
            "no OpenAI/Chroma calls made, watermark not advanced."
        )
        return

    vectorstore = get_vectorstore(
        chroma_dir=chroma_dir,
        collection_name=collection_name,
        embedding_model=embedding_model,
        api_key=api_key,
    )

    for doc in docs:
        delete_by_document_id(vectorstore, doc.id)
        chunks = build_chunks(doc, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        upsert_document_chunks(vectorstore, chunks)
        total_chunks += len(chunks)

    new_watermark = max(d.ingested_at for d in docs)
    state.set_watermark(state_conn, new_watermark, datetime.now(timezone.utc).isoformat())

    print(
        f"Embedded {total_chunks} chunk(s) across {len(docs)} document(s). "
        f"Watermark advanced to {new_watermark!r}."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collector-db-path")
    parser.add_argument("--chroma-dir")
    parser.add_argument("--collection")
    parser.add_argument("--state-db-path")
    parser.add_argument("--chunk-size", type=int)
    parser.add_argument("--chunk-overlap", type=int)
    parser.add_argument("--api-key")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chunk documents and report counts without calling OpenAI/Chroma or advancing the watermark.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the Chroma collection directory and watermark, then do a full rebuild.",
    )
    args = parser.parse_args()

    run(
        collector_db_path=config.get_collector_db_path(args.collector_db_path),
        chroma_dir=config.get_chroma_dir(args.chroma_dir),
        collection_name=config.get_chroma_collection(args.collection),
        state_db_path=config.get_state_db_path(args.state_db_path),
        chunk_size=config.get_chunk_size(args.chunk_size),
        chunk_overlap=config.get_chunk_overlap(args.chunk_overlap),
        embedding_model=config.get_embedding_model(),
        api_key=config.get_openai_api_key(args.api_key),
        dry_run=args.dry_run,
        reset=args.reset,
    )


if __name__ == "__main__":
    main()
