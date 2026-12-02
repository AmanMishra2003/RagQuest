"""CLI script for rebuilding/inspecting the MWI dataset in persistent ChromaDB."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.chunker import chunk_all_sources, summarize_chunks
from app.services import EmbeddingManager, ModelManager, VectorStoreManager


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest MWI dataset into ChromaDB.")
    parser.add_argument("--reset", action="store_true", help="Reset collection before ingesting.")
    parser.add_argument("--batch-size", type=int, default=128, help="Upsert batch size.")
    args = parser.parse_args()

    model_manager = ModelManager()
    embedding_manager = EmbeddingManager(model_manager=model_manager)
    vector_store = VectorStoreManager(embedding_manager=embedding_manager)

    if args.reset:
        vector_store.reset_collection()

    chunks = chunk_all_sources(model_manager=model_manager, enforce_tokens=True)
    embeddings = embedding_manager.embed_documents(chunks, batch_size=args.batch_size)
    stored = vector_store.upsert_documents(chunks, embeddings=embeddings, batch_size=args.batch_size)
    summary = summarize_chunks(chunks, embedding_manager=embedding_manager)

    print(
        json.dumps(
            {
                "chroma_path": str(vector_store.persist_directory),
                "collection_name": vector_store.collection_name,
                "upserted_count": stored,
                "collection_total_count": vector_store.count(),
                "summary": summary,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
