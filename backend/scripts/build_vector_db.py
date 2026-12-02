"""Create chunks, generate embeddings, and store them in ChromaDB (no reset)."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.chunker import chunk_all_sources
from app.services import EmbeddingManager, ModelManager, VectorStoreManager


def main() -> None:
    model_manager = ModelManager()
    embedding_manager = EmbeddingManager(model_manager=model_manager)
    vector_store = VectorStoreManager(embedding_manager=embedding_manager)

    # 1. Create chunks
    chunks = chunk_all_sources(model_manager=model_manager, enforce_tokens=True)

    # 2. Create embeddings
    embeddings = embedding_manager.embed_documents(chunks)

    # 3. Store in ChromaDB (updates/inserts without resetting)
    stored = vector_store.upsert_documents(chunks, embeddings=embeddings)
    print(f"Upserted {stored} chunks. Total in ChromaDB: {vector_store.count()}")


if __name__ == "__main__":
    main()
