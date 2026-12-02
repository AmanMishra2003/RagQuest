"""Ingestion package for parsing and chunking documents, emails, and Slack."""

from app.ingestion.chunker import chunk_all_sources, enforce_token_limit, summarize_chunks
from app.ingestion.documents_loader import load_and_chunk_documents
from app.ingestion.emails_loader import load_and_chunk_emails
from app.ingestion.policy_registry import (
    DOCUMENT_POLICIES,
    EMAIL_THREAD_POLICIES,
    SLACK_CHANNEL_POLICIES,
    SourceAccessPolicy,
    get_document_policy,
    get_email_policy,
    get_slack_channel_policy,
)
from app.ingestion.schema import build_chunk_metadata, slugify_section, validate_chroma_metadata
from app.ingestion.slack_loader import load_and_chunk_slack

__all__ = [
    "DOCUMENT_POLICIES",
    "EMAIL_THREAD_POLICIES",
    "SLACK_CHANNEL_POLICIES",
    "SourceAccessPolicy",
    "build_chunk_metadata",
    "chunk_all_sources",
    "enforce_token_limit",
    "get_document_policy",
    "get_email_policy",
    "get_slack_channel_policy",
    "load_and_chunk_documents",
    "load_and_chunk_emails",
    "load_and_chunk_slack",
    "slugify_section",
    "summarize_chunks",
    "validate_chroma_metadata",
]
