"""Splits a collector SourceDocument into LangChain Documents carrying citation metadata."""
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .source_db import SourceDocument


def build_chunks(
    doc: SourceDocument, *, chunk_size: int, chunk_overlap: int
) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    text = doc.content or ""
    pieces = splitter.split_text(text) if text.strip() else []

    chunks = []
    for i, piece in enumerate(pieces):
        metadata = {
            "document_id": doc.id,
            "source_type": doc.source_type,
            "client": doc.client,
            "project_id": doc.project_id,
            "external_id": doc.external_id,
            "source_path": doc.source_path or "",
            "title": doc.title or "",
            "occurred_at": doc.occurred_at or "",
            "ingested_at": doc.ingested_at,
            "chunk_index": i,
        }
        chunk_id = f"{doc.source_type}:{doc.external_id}:{i}"
        chunks.append(
            Document(page_content=piece, metadata=metadata, id=chunk_id)
        )
    return chunks
