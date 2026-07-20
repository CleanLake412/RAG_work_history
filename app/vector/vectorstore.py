"""Chroma PersistentClient wrapper used by both ingest.py and ask.py."""
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings


def get_vectorstore(
    *, chroma_dir: str, collection_name: str, embedding_model: str, api_key: str | None
) -> Chroma:
    embeddings = OpenAIEmbeddings(model=embedding_model, api_key=api_key)
    return Chroma(
        collection_name=collection_name,
        embedding_function=embeddings,
        persist_directory=chroma_dir,
    )


def delete_by_document_id(vectorstore: Chroma, document_id: int) -> None:
    """Remove any previously embedded chunks for this document_id (no-op if none exist)."""
    existing = vectorstore.get(where={"document_id": document_id})
    ids = existing.get("ids") or []
    if ids:
        vectorstore.delete(ids=ids)


def upsert_document_chunks(vectorstore: Chroma, chunks: list[Document]) -> None:
    if not chunks:
        return
    ids = [c.id for c in chunks]
    vectorstore.add_documents(chunks, ids=ids)
