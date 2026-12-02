"""Unit and integration tests for ModelManager, EmbeddingManager, and chunking."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.ingestion import (
    chunk_all_sources,
    load_and_chunk_documents,
    load_and_chunk_emails,
    load_and_chunk_slack,
    summarize_chunks,
    validate_chroma_metadata,
)
from app.services import EmbeddingManager, ModelManager


@pytest.fixture(scope="module")
def model_manager() -> ModelManager:
    return ModelManager(local_files_only=True)


@pytest.fixture(scope="module")
def embedding_manager(model_manager: ModelManager) -> EmbeddingManager:
    return EmbeddingManager(model_manager=model_manager)


def test_model_and_embedding_manager_basics(
    model_manager: ModelManager,
    embedding_manager: EmbeddingManager,
) -> None:
    max_len = model_manager.get_max_seq_length()
    assert max_len > 0
    assert embedding_manager.max_seq_length == max_len
    assert embedding_manager.embedding_dimension == 384

    vec = embedding_manager.embed_query("MWI creator monetization policy")
    assert len(vec) == 384
    assert all(isinstance(v, float) for v in vec)


def test_documents_chunking_covers_all_30_files_and_citations() -> None:
    doc_chunks = load_and_chunk_documents()
    assert len(doc_chunks) > 0

    expected_files = {
        p.name for p in settings.documents_dir.iterdir() if p.is_file() and not p.name.startswith(".")
    }
    chunked_files = {str(d.metadata["source_id"]) for d in doc_chunks}
    assert chunked_files == expected_files
    assert len(chunked_files) == 30

    for doc in doc_chunks:
        validate_chroma_metadata(doc.metadata)
        assert doc.metadata["source_type"] == "document"
        assert doc.metadata["access_tier"] in settings.valid_access_tiers
        assert doc.metadata["access_tier"] != settings.unassigned_access_tier
        citation = str(doc.metadata["citation_tag"])
        if doc.metadata["file_format"] == "pdf":
            assert re.match(r"^\[DOC: .+\.pdf#p\d+\]$", citation), citation
        else:
            # Non-PDF formats must never fabricate page numbers
            assert not re.search(r"#p\d+\]$", citation), citation
            assert re.match(r"^\[DOC: .+#.+\]$", citation), citation


def test_emails_chunking_covers_all_200_emails_and_attachments() -> None:
    email_chunks = load_and_chunk_emails()
    raw_emails = json.loads(settings.emails_json_path.read_text(encoding="utf-8"))
    expected_ids = {str(e["email_id"]) for e in raw_emails}
    chunked_ids = {str(d.metadata["email_id"]) for d in email_chunks}
    assert chunked_ids == expected_ids
    assert len(chunked_ids) == 200

    attachment_chunks = [d for d in email_chunks if d.metadata.get("is_attachment")]
    assert len(attachment_chunks) >= 2
    assert {str(d.metadata["parent_email_id"]) for d in attachment_chunks} == {"EM-0018", "EM-0070"}

    for doc in email_chunks:
        validate_chroma_metadata(doc.metadata)
        assert doc.metadata["source_type"] == "email"
        assert doc.metadata["access_tier"] in settings.valid_access_tiers
        assert doc.metadata["access_tier"] != settings.unassigned_access_tier
        assert doc.metadata["citation_tag"] == f"[EMAIL: {doc.metadata['email_id']}]"


def test_slack_chunking_covers_all_650_messages_without_mixing_threads() -> None:
    slack_chunks = load_and_chunk_slack()
    raw_msgs = json.loads((settings.slack_dir / "messages.json").read_text(encoding="utf-8"))
    expected_msg_ids = {str(m["message_id"]) for m in raw_msgs}
    msg_to_thread = {str(m["message_id"]): (str(m["channel_id"]), str(m["thread_ts"])) for m in raw_msgs}

    covered_msg_ids: set[str] = set()
    for doc in slack_chunks:
        validate_chroma_metadata(doc.metadata)
        assert doc.metadata["source_type"] == "slack"
        assert doc.metadata["access_tier"] in settings.valid_access_tiers
        assert doc.metadata["access_tier"] != settings.unassigned_access_tier
        assert re.match(r"^\[SLACK: SL-\d+\]$", str(doc.metadata["citation_tag"]))

        ids = [i for i in str(doc.metadata["message_ids"]).split(",") if i]
        assert len(ids) >= 1
        covered_msg_ids.update(ids)
        chunk_threads = {msg_to_thread[i] for i in ids}
        assert len(chunk_threads) == 1, f"Mixed threads in chunk {doc.metadata['chunk_id']}"

    assert covered_msg_ids == expected_msg_ids
    assert len(covered_msg_ids) == 650


def test_full_chunking_token_budget_and_embeddings(
    model_manager: ModelManager,
    embedding_manager: EmbeddingManager,
) -> None:
    chunks = chunk_all_sources(model_manager=model_manager, enforce_tokens=True)
    summary = summarize_chunks(chunks, embedding_manager=embedding_manager)
    assert summary["total_chunks"] > 0
    assert summary["token_budget"]["over_limit_count"] == 0

    # Verify chunk_id uniqueness across entire dataset
    chunk_ids = [str(d.metadata["chunk_id"]) for d in chunks]
    assert len(chunk_ids) == len(set(chunk_ids))

    # Smoke-test batch embedding on a slice of real chunks across sources
    sample_vecs = embedding_manager.embed_documents(chunks[:8])
    assert len(sample_vecs) == 8
    assert all(len(v) == 384 for v in sample_vecs)
