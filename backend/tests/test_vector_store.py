"""Tests for VectorStoreManager and persisted ChromaDB ingestion."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.ingestion.schema import build_chunk_metadata
from app.services import EmbeddingManager, ModelManager, VectorStoreManager


@pytest.fixture(scope="module")
def embedding_manager() -> EmbeddingManager:
    return EmbeddingManager(model_manager=ModelManager(local_files_only=True))


def test_vector_store_upsert_query_and_idempotency(
    tmp_path: Path,
    embedding_manager: EmbeddingManager,
) -> None:
    store = VectorStoreManager(
        persist_directory=tmp_path / "chroma_test",
        collection_name="test_collection",
        embedding_manager=embedding_manager,
    )
    docs = [
        Document(
            page_content="[DOC: Employee_Handbook_2026.pdf | p1] Privilege annual leave is 20 working days per year.",
            metadata=build_chunk_metadata(
                source_type="document",
                source_id="Employee_Handbook_2026.pdf",
                chunk_index=0,
                title="Employee Handbook",
                citation_tag="[DOC: Employee_Handbook_2026.pdf#p1]",
            ),
        ),
        Document(
            page_content="[EMAIL: EM-0018] Formal DMCA takedown notice for VortexPlays.",
            metadata=build_chunk_metadata(
                source_type="email",
                source_id="EM-0018",
                chunk_index=0,
                title="DMCA Notice",
                citation_tag="[EMAIL: EM-0018]",
            ),
        ),
    ]

    assert store.upsert_documents(docs, batch_size=1) == 2
    assert store.count() == 2

    # Precomputed embeddings path + idempotent re-upsert
    precomputed = embedding_manager.embed_documents(docs)
    assert store.upsert_documents(docs, embeddings=precomputed) == 2
    assert store.count() == 2

    with pytest.raises(ValueError, match="embeddings length"):
        store.upsert_documents(docs, embeddings=precomputed[:1])

    hits = store.query("annual leave entitlement days", n_results=2)
    assert len(hits) == 2
    assert hits[0]["metadata"]["source_id"] == "Employee_Handbook_2026.pdf"
    assert hits[0]["metadata"]["access_tier"] == settings.unassigned_access_tier

    email_hits = store.query("takedown", n_results=5, where={"source_type": "email"})
    assert len(email_hits) == 1
    assert email_hits[0]["metadata"]["citation_tag"] == "[EMAIL: EM-0018]"

    store.reset_collection()
    assert store.count() == 0


def test_persisted_mwi_chroma_collection_populated(
    embedding_manager: EmbeddingManager,
) -> None:
    store = VectorStoreManager(embedding_manager=embedding_manager)
    assert store.count() == 1208

    hits = store.query("Bengaluru HQ hybrid workplace core days", n_results=3)
    assert len(hits) == 3
    top_sources = {h["metadata"]["source_id"] for h in hits}
    assert "Employee_Handbook_2026.pdf" in top_sources
