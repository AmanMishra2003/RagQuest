"""Dry-run script to preview chunking output, metadata, and token-length stats."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.chunker import chunk_all_sources, summarize_chunks
from app.services.embedding_manager import EmbeddingManager
from app.services.model_manager import ModelManager


def main() -> None:
    model_manager = ModelManager()
    embedding_manager = EmbeddingManager(model_manager=model_manager)

    chunks = chunk_all_sources(model_manager=model_manager, enforce_tokens=True)
    summary = summarize_chunks(chunks, embedding_manager=embedding_manager)
    summary["embedding_dimension"] = embedding_manager.embedding_dimension

    print("=== CHUNKING SUMMARY ===")
    print(json.dumps(summary, indent=2))

    # Print 1 sample chunk per source_type and document format
    seen_buckets: set[str] = set()
    print("\n=== SAMPLE CHUNKS ===")
    for doc in chunks:
        bucket = doc.metadata.get("file_format") or doc.metadata.get("source_type")
        if doc.metadata.get("is_attachment"):
            bucket = "email_attachment"
        if bucket in seen_buckets:
            continue
        seen_buckets.add(str(bucket))
        print(f"\n--- Sample [{bucket}] ---")
        print("Metadata:", json.dumps(doc.metadata, ensure_ascii=False))
        print("Content:\n" + doc.page_content[:420] + ("..." if len(doc.page_content) > 420 else ""))


if __name__ == "__main__":
    main()
