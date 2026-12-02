"""Email and email-attachment loader and chunking functions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from app.config import settings
from app.ingestion.policy_registry import (
    get_email_policy,
    load_employee_email_map,
    policy_to_metadata_kwargs,
    resolve_email_participant_emp_ids,
)
from app.ingestion.schema import build_chunk_metadata, split_text_with_prefix


def _format_email_header(record: dict[str, Any]) -> str:
    """Build a compact header block repeated across chunks of an email."""
    recipients = ", ".join(record.get("recipients") or [])
    cc = ", ".join(record.get("cc") or [])
    attachments = ", ".join(record.get("attachments") or [])
    lines = [
        f"[EMAIL: {record['email_id']} | Thread: {record.get('thread_id', '')} | {record.get('timestamp_utc', '')}]",
        f"From: {record.get('sender', '')} | To: {recipients}",
    ]
    if cc:
        lines.append(f"CC: {cc}")
    lines.append(f"Subject: {record.get('subject', '')}")
    if attachments:
        lines.append(f"Attachments: {attachments}")
    return "\n".join(lines)


def chunk_email_record(
    record: dict[str, Any],
    *,
    whole_threshold_chars: int = settings.email_whole_threshold_chars,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
    email_to_emp_id: dict[str, str] | None = None,
) -> list[Document]:
    """Keep short emails whole and split oversized emails while preserving email_id."""
    email_id = str(record["email_id"])
    thread_id = str(record.get("thread_id", ""))
    policy = get_email_policy(thread_id)
    resolved_map = email_to_emp_id if email_to_emp_id is not None else load_employee_email_map()
    participant_emp_ids = resolve_email_participant_emp_ids(record, resolved_map)

    header = _format_email_header(record)
    body = str(record.get("body", "")).strip()
    recipients = record.get("recipients") or []
    cc = record.get("cc") or []
    attachments = record.get("attachments") or []

    effective_limit = max(chunk_size, whole_threshold_chars)
    if len(header) + 1 + len(body) <= effective_limit:
        texts = [f"{header}\n\n{body}" if body else header]
    else:
        texts = split_text_with_prefix(
            body,
            header,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    chunks: list[Document] = []
    for idx, text in enumerate(texts):
        metadata = build_chunk_metadata(
            source_type="email",
            source_id=email_id,
            chunk_index=idx,
            title=str(record.get("subject", email_id)),
            citation_tag=f"[EMAIL: {email_id}]",
            participant_emp_ids=participant_emp_ids,
            **policy_to_metadata_kwargs(policy),
            extra={
                "email_id": email_id,
                "thread_id": thread_id,
                "timestamp_utc": str(record.get("timestamp_utc", "")),
                "sender": str(record.get("sender", "")),
                "recipients_csv": ", ".join(recipients),
                "cc_csv": ", ".join(cc),
                "has_attachments": bool(attachments),
                "attachment_names": ", ".join(attachments),
                "is_attachment": False,
            },
        )
        chunks.append(Document(page_content=text, metadata=metadata))
    return chunks


def chunk_email_attachment(
    attachment_path: Path,
    parent_email: dict[str, Any],
    *,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
    email_to_emp_id: dict[str, str] | None = None,
) -> list[Document]:
    """Chunk a text email attachment while preserving parent email_id provenance."""
    email_id = str(parent_email["email_id"])
    thread_id = str(parent_email.get("thread_id", ""))
    policy = get_email_policy(thread_id)
    resolved_map = email_to_emp_id if email_to_emp_id is not None else load_employee_email_map()
    participant_emp_ids = resolve_email_participant_emp_ids(parent_email, resolved_map)

    text = attachment_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return []

    prefix = (
        f"[EMAIL ATTACHMENT: {attachment_path.name} | Parent: {email_id} | "
        f"Subject: {parent_email.get('subject', '')}]"
    )
    parts = split_text_with_prefix(
        text,
        prefix,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    chunks: list[Document] = []
    for idx, chunk_text in enumerate(parts):
        metadata = build_chunk_metadata(
            source_type="email",
            source_id=f"{email_id}::att::{attachment_path.name}",
            chunk_index=idx,
            title=f"{attachment_path.name} ({email_id})",
            citation_tag=f"[EMAIL: {email_id}]",
            participant_emp_ids=participant_emp_ids,
            **policy_to_metadata_kwargs(policy),
            extra={
                "email_id": email_id,
                "parent_email_id": email_id,
                "thread_id": thread_id,
                "timestamp_utc": str(parent_email.get("timestamp_utc", "")),
                "sender": str(parent_email.get("sender", "")),
                "recipients_csv": ", ".join(parent_email.get("recipients") or []),
                "cc_csv": ", ".join(parent_email.get("cc") or []),
                "has_attachments": True,
                "attachment_names": attachment_path.name,
                "is_attachment": True,
            },
        )
        chunks.append(Document(page_content=chunk_text, metadata=metadata))
    return chunks


def load_and_chunk_emails(
    emails_json_path: Path | None = None,
    attachments_dir: Path | None = None,
    *,
    whole_threshold_chars: int = settings.email_whole_threshold_chars,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
) -> list[Document]:
    """Load emails.json and its attachments and return normalized Document chunks."""
    json_path = emails_json_path or settings.emails_json_path
    att_dir = attachments_dir or settings.email_attachments_dir
    if not json_path.exists():
        raise FileNotFoundError(f"Emails JSON not found: {json_path}")

    records = json.loads(json_path.read_text(encoding="utf-8"))
    email_to_emp_id = load_employee_email_map()
    all_chunks: list[Document] = []

    for record in records:
        all_chunks.extend(
            chunk_email_record(
                record,
                whole_threshold_chars=whole_threshold_chars,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                email_to_emp_id=email_to_emp_id,
            )
        )
        for att_name in record.get("attachments") or []:
            att_path = att_dir / att_name
            if not att_path.exists():
                raise FileNotFoundError(
                    f"Attachment '{att_name}' referenced by {record['email_id']} not found at {att_path}"
                )
            all_chunks.extend(
                chunk_email_attachment(
                    att_path,
                    record,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                    email_to_emp_id=email_to_emp_id,
                )
            )
    return all_chunks
