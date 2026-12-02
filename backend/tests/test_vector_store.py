"""Tests for VectorStoreManager and persisted ChromaDB ingestion."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.access import can_access_email, can_access_slack, can_read, resolve_employee_access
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
    assert store.count() == 1210

    hits = store.query("Bengaluru HQ hybrid workplace core days", n_results=3)
    assert len(hits) == 3
    top_sources = {h["metadata"]["source_id"] for h in hits}
    assert "Employee_Handbook_2026.pdf" in top_sources

    backend_ctx = resolve_employee_access("Backend Engineer")
    finance_ctx = resolve_employee_access("Finance Operations Lead")
    mod_ctx = resolve_employee_access("Content Moderator")
    vp_eng_ctx = resolve_employee_access("VP of Engineering")
    vp_part_ctx = resolve_employee_access("VP of Partnerships")

    # Zero UNASSIGNED chunks in ChromaDB
    raw_all = store.get_collection().get(include=["metadatas"])
    assert all(m.get("access_tier") in settings.valid_access_tiers for m in raw_all["metadatas"])

    # Baseline handbook readable by Backend Engineer
    assert can_read(hits[0], backend_ctx) is True

    # Q3 financial report readable by Finance + both VPs, denied to Backend Engineer
    fin_hits = store.query(
        "Q3 2026 financial summary creator payouts",
        n_results=5,
        where={"source_id": "Q3_2026_Financial_Summary.pdf"},
    )
    assert fin_hits
    assert can_read(fin_hits[0], backend_ctx) is False
    assert can_read(fin_hits[0], finance_ctx) is True
    assert can_read(fin_hits[0], vp_eng_ctx) is True
    assert can_read(fin_hits[0], vp_part_ctx) is True

    # Private Slack #mod-ops (CH-05) enforces membership even against VPs
    mod_ops_hits = store.query(
        "moderation shift desk appeal queue",
        n_results=5,
        where={"channel_id": "CH-05"},
    )
    assert mod_ops_hits
    assert can_access_slack(mod_ops_hits[0], mod_ctx) is True
    assert can_access_slack(mod_ops_hits[0], backend_ctx) is False
    assert can_access_slack(mod_ops_hits[0], vp_eng_ctx) is False
    assert can_access_slack(mod_ops_hits[0], vp_part_ctx) is False

    # HDFC fraud alert email attachment (EM-0070) readable by Finance & VPs, denied to Backend Engineer
    fraud_email_hits = store.query(
        "HDFC Corporate Fraud Alert NovaTalent",
        n_results=5,
        where={"email_id": "EM-0070"},
    )
    assert fraud_email_hits
    assert can_access_email(fraud_email_hits[0], backend_ctx) is False
    assert can_access_email(fraud_email_hits[0], finance_ctx) is True
    assert can_access_email(fraud_email_hits[0], vp_eng_ctx) is True
