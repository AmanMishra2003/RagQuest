"""Re-authorizing source detail and PDF file endpoints for the interactive SourceViewer."""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import pymupdf
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.access import (
    EmployeeAccessContext,
    can_access_email,
    can_access_log,
    can_access_slack,
    can_access_sql_table,
    can_read,
    filter_sql_row,
)
from app.config import settings
from app.ingestion.documents_loader import (
    chunk_docx_file,
    chunk_markdown_file,
    chunk_text_file,
)
from app.ingestion.policy_registry import (
    DOCUMENT_POLICIES,
    get_document_policy,
    get_email_policy,
    get_slack_channel_policy,
    load_employee_email_map,
    policy_to_metadata_kwargs,
    resolve_email_participant_emp_ids,
)
from app.retrieval.log_retriever import LOG_FILE_POLICIES, LOG_SECRET_RE, normalize_log_line
from app.retrieval.sql_retriever import TABLE_PRIMARY_KEYS
from app.routes.dependencies import resolve_role_context

router = APIRouter(tags=["sources"])

PAGE_HASH_RE = re.compile(r"#p(\d+)\b", re.IGNORECASE)
SLACK_MSG_ID_RE = re.compile(r"^SL-\d+$", re.IGNORECASE)
EMAIL_ID_RE = re.compile(r"^EM-\d+$", re.IGNORECASE)


def _extract_page_number(citation: str | None, page: int | None) -> int | None:
    if page is not None and page >= 1:
        return page
    if citation:
        match = PAGE_HASH_RE.search(citation)
        if match:
            return int(match.group(1))
    return None


def _authorize_document_or_403(filename: str, context: EmployeeAccessContext) -> Path:
    if "/" in filename or "\\" in filename or ".." in filename or filename not in DOCUMENT_POLICIES:
        raise HTTPException(status_code=404, detail="Requested source was not found.")
    policy = get_document_policy(filename)
    if not can_read(policy_to_metadata_kwargs(policy), context):
        raise HTTPException(
            status_code=403,
            detail="Your current role is not authorized to view this source.",
        )
    path = settings.documents_dir / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Requested source was not found.")
    return path


@router.get("/api/sources/{source_id:path}/file")
def get_source_pdf_file(
    source_id: str,
    role: str = Query(..., min_length=1),
) -> FileResponse:
    """Stream an authorized PDF document for in-app react-pdf rendering."""
    context = resolve_role_context(role)
    doc_path = _authorize_document_or_403(source_id, context)
    if doc_path.suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="File streaming is available for PDF sources only.")
    return FileResponse(
        path=doc_path,
        media_type="application/pdf",
        filename=doc_path.name,
    )


@router.get("/api/sources/{source_id:path}")
def get_source_detail(
    source_id: str,
    role: str = Query(..., min_length=1),
    citation: str | None = Query(default=None),
    page: int | None = Query(default=None),
) -> dict[str, Any]:
    """Re-verify employee authorization and return structured source content."""
    context = resolve_role_context(role)
    clean_id = source_id.strip()

    # 1. Document (PDF, DOCX, MD, TXT)
    if clean_id in DOCUMENT_POLICIES:
        return _build_document_payload(clean_id, context, citation=citation, page=page)

    # 2. Email or Email Attachment (EM-xxxx or EM-xxxx::att::filename)
    if EMAIL_ID_RE.match(clean_id) or "::att::" in clean_id:
        return _build_email_payload(clean_id, context)

    # 3. Slack message ID (SL-xxxx) or channel_id::thread_ts
    if SLACK_MSG_ID_RE.match(clean_id) or re.match(r"^CH-\d+::", clean_id):
        return _build_slack_payload(clean_id, context)

    # 4. SQLite record (<table>:<primary_key>)
    if ":" in clean_id:
        prefix, _, suffix = clean_id.partition(":")
        if prefix in TABLE_PRIMARY_KEYS and suffix:
            return _build_sql_payload(prefix, suffix, context)
        if prefix in LOG_FILE_POLICIES and suffix.isdigit():
            return _build_log_payload(prefix, int(suffix), context)

    raise HTTPException(status_code=404, detail="Requested source was not found.")


def _build_document_payload(
    filename: str,
    context: EmployeeAccessContext,
    *,
    citation: str | None,
    page: int | None,
) -> dict[str, Any]:
    doc_path = _authorize_document_or_403(filename, context)
    ext = doc_path.suffix.lower()

    if ext == ".pdf":
        target_page = _extract_page_number(citation, page) or 1
        pages: list[dict[str, Any]] = []
        with pymupdf.open(doc_path) as pdf:
            total_pages = pdf.page_count
            target_page = max(1, min(target_page, total_pages))
            for idx in range(total_pages):
                pages.append({"page_number": idx + 1, "text": pdf[idx].get_text("text").strip()})
        active_text = pages[target_page - 1]["text"] if pages else ""
        return {
            "source_id": filename,
            "type": "document",
            "file_format": "pdf",
            "title": doc_path.stem.replace("_", " "),
            "citation": citation or f"[DOC: {filename}#p{target_page}]",
            "page_number": target_page,
            "total_pages": len(pages),
            "pdf_path": f"/api/sources/{filename}/file",
            "content": active_text,
            "pages": pages,
            "verified_role": context.role,
        }

    # DOCX, MD, TXT: preserve exact sections without fabricating page numbers
    if ext == ".docx":
        chunks = chunk_docx_file(doc_path)
    elif ext == ".md":
        chunks = chunk_markdown_file(doc_path)
    else:
        chunks = chunk_text_file(doc_path)

    sections: list[dict[str, str]] = []
    seen_sections: set[str] = set()
    for chunk in chunks:
        sec_title = str(chunk.metadata.get("section_title", "Section"))
        sec_cit = str(chunk.metadata.get("citation_tag", ""))
        if sec_title not in seen_sections:
            seen_sections.add(sec_title)
            sections.append({"section_title": sec_title, "citation": sec_cit, "text": chunk.page_content})
        else:
            sections[-1]["text"] += "\n\n" + chunk.page_content

    full_text = "\n\n".join(s["text"] for s in sections)
    return {
        "source_id": filename,
        "type": "document",
        "file_format": ext.lstrip("."),
        "title": doc_path.stem.replace("_", " "),
        "citation": citation or f"[DOC: {filename}#overview]",
        "sections": sections,
        "content": full_text,
        "verified_role": context.role,
    }


def _build_email_payload(source_id: str, context: EmployeeAccessContext) -> dict[str, Any]:
    email_id = source_id.split("::att::", 1)[0].upper()
    att_name = source_id.split("::att::", 1)[1] if "::att::" in source_id else None

    records = json.loads(settings.emails_json_path.read_text(encoding="utf-8"))
    record = next((r for r in records if str(r.get("email_id", "")).upper() == email_id), None)
    if record is None:
        raise HTTPException(status_code=404, detail="Requested email source was not found.")

    policy = get_email_policy(str(record.get("thread_id", "")))
    email_map = load_employee_email_map()
    participant_emp_ids = resolve_email_participant_emp_ids(record, email_map)
    auth_meta = {
        **policy_to_metadata_kwargs(policy),
        "participant_emp_ids": participant_emp_ids,
    }
    if not can_access_email(auth_meta, context):
        raise HTTPException(status_code=403, detail="Your current role is not authorized to view this email.")

    attachment_items: list[dict[str, str]] = []
    for name in record.get("attachments") or []:
        att_path = settings.email_attachments_dir / name
        if att_path.is_file():
            attachment_items.append(
                {
                    "filename": name,
                    "content": att_path.read_text(encoding="utf-8", errors="replace").strip(),
                }
            )

    if att_name:
        matched_att = next((a for a in attachment_items if a["filename"] == att_name), None)
        body_text = matched_att["content"] if matched_att else record.get("body", "")
    else:
        body_text = str(record.get("body", ""))

    return {
        "source_id": source_id,
        "type": "email",
        "email_id": email_id,
        "thread_id": str(record.get("thread_id", "")),
        "title": str(record.get("subject", email_id)),
        "citation": f"[EMAIL: {email_id}]",
        "sender": str(record.get("sender", "")),
        "recipients": list(record.get("recipients") or []),
        "cc": list(record.get("cc") or []),
        "timestamp_utc": str(record.get("timestamp_utc", "")),
        "subject": str(record.get("subject", "")),
        "body": body_text,
        "attachments": attachment_items,
        "content": body_text,
        "verified_role": context.role,
    }


def _build_slack_payload(source_id: str, context: EmployeeAccessContext) -> dict[str, Any]:
    channels = json.loads((settings.slack_dir / "channels.json").read_text(encoding="utf-8"))
    users = json.loads((settings.slack_dir / "users.json").read_text(encoding="utf-8"))
    messages = json.loads((settings.slack_dir / "messages.json").read_text(encoding="utf-8"))

    channels_by_id = {str(c["channel_id"]): c for c in channels}
    users_by_id = {str(u["user_id"]): u for u in users}

    highlight_msg_id: str | None = None
    if SLACK_MSG_ID_RE.match(source_id):
        highlight_msg_id = source_id.upper()
        target_msg = next((m for m in messages if str(m.get("message_id", "")).upper() == highlight_msg_id), None)
        if target_msg is None:
            raise HTTPException(status_code=404, detail="Requested Slack message was not found.")
        channel_id = str(target_msg["channel_id"])
        thread_ts = str(target_msg["thread_ts"])
    else:
        channel_id, _, thread_ts = source_id.partition("::")

    channel_meta = channels_by_id.get(channel_id)
    if channel_meta is None:
        raise HTTPException(status_code=404, detail="Requested Slack channel was not found.")

    member_emp_ids = ",".join(
        sorted(
            {
                str(users_by_id[str(uid)]["emp_id"]).strip()
                for uid in (channel_meta.get("member_user_ids") or [])
                if str(uid) in users_by_id and users_by_id[str(uid)].get("emp_id")
            }
        )
    )
    policy = get_slack_channel_policy(channel_id, member_emp_ids=member_emp_ids)
    auth_meta = {
        **policy_to_metadata_kwargs(policy),
        "is_private": bool(channel_meta.get("is_private", False)),
    }
    if not can_access_slack(auth_meta, context):
        raise HTTPException(status_code=403, detail="Your current role is not authorized to view this Slack channel.")

    thread_msgs = [
        m for m in messages if str(m.get("channel_id")) == channel_id and str(m.get("thread_ts")) == thread_ts
    ]
    thread_msgs.sort(key=lambda m: (str(m.get("timestamp_utc", "")), str(m.get("message_id", ""))))
    if not thread_msgs:
        raise HTTPException(status_code=404, detail="Requested Slack thread was not found.")

    formatted_msgs: list[dict[str, Any]] = []
    for msg in thread_msgs:
        user = users_by_id.get(str(msg.get("user_id", "")), {})
        formatted_msgs.append(
            {
                "message_id": str(msg["message_id"]),
                "sender": str(user.get("name") or msg.get("emp_id") or "Unknown"),
                "emp_id": str(msg.get("emp_id") or user.get("emp_id") or ""),
                "timestamp_utc": str(msg.get("timestamp_utc", "")),
                "text": str(msg.get("text", "")),
                "is_highlighted": str(msg["message_id"]).upper() == highlight_msg_id,
            }
        )

    channel_name = str(channel_meta.get("channel_name", channel_id))
    primary_id = highlight_msg_id or formatted_msgs[0]["message_id"]
    plain_text = "\n".join(
        f"[{m['message_id']} | {m['timestamp_utc']} | {m['sender']}]: {m['text']}" for m in formatted_msgs
    )
    return {
        "source_id": source_id,
        "type": "slack",
        "channel_id": channel_id,
        "channel_name": channel_name,
        "is_private": bool(channel_meta.get("is_private", False)),
        "thread_ts": thread_ts,
        "title": f"Slack {channel_name} ({primary_id})",
        "citation": f"[SLACK: {primary_id}]",
        "messages": formatted_msgs,
        "content": plain_text,
        "verified_role": context.role,
    }


def _build_sql_payload(table_name: str, primary_key: str, context: EmployeeAccessContext) -> dict[str, Any]:
    if table_name not in TABLE_PRIMARY_KEYS:
        raise HTTPException(status_code=404, detail="Requested SQL source was not found.")
    if not can_access_sql_table(table_name, context):
        raise HTTPException(status_code=403, detail="Your current role is not authorized to view this table.")

    pk_col = TABLE_PRIMARY_KEYS[table_name]
    db_resolved = settings.db_path.resolve()
    with sqlite3.connect(f"file:{db_resolved}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            f"SELECT * FROM {table_name} WHERE {pk_col} = ? LIMIT 1",
            (primary_key,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Requested SQL record was not found.")

    filtered = filter_sql_row(table_name, dict(row), context)
    if filtered is None:
        raise HTTPException(status_code=403, detail="Your current role is not authorized to view this record.")

    columns = list(filtered.keys())
    return {
        "source_id": f"{table_name}:{primary_key}",
        "type": "sql",
        "table_name": table_name,
        "primary_key_column": pk_col,
        "primary_key": primary_key,
        "title": f"{table_name} · {primary_key}",
        "citation": f"[SQL: {table_name}:{primary_key}]",
        "columns": columns,
        "rows": [filtered],
        "content": ", ".join(f"{k}={'NULL' if v is None else repr(v)}" for k, v in filtered.items()),
        "verified_role": context.role,
    }


def _build_log_payload(filename: str, target_line: int, context: EmployeeAccessContext) -> dict[str, Any]:
    policy = LOG_FILE_POLICIES.get(filename)
    if policy is None or target_line < 1:
        raise HTTPException(status_code=404, detail="Requested log source was not found.")
    if not can_access_log(policy.to_metadata(), context):
        raise HTTPException(status_code=403, detail="Your current role is not authorized to view this log file.")

    file_path = settings.logs_dir / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Requested log file was not found.")

    start_line = max(1, target_line - 2)
    end_line = target_line + 2
    csv_headers: list[str] | None = None
    target_entry: dict[str, Any] | None = None
    context_lines: list[dict[str, Any]] = []

    with file_path.open("r", encoding="utf-8", errors="replace") as handle:
        for idx, raw_line in enumerate(handle, start=1):
            if policy.file_format == "csv" and idx == 1:
                csv_headers = next(csv.reader(io.StringIO(raw_line.rstrip("\r\n"))))
                continue
            if idx < start_line:
                continue
            if idx > end_line:
                break
            if LOG_SECRET_RE.search(raw_line):
                continue
            norm = normalize_log_line(raw_line, file_format=policy.file_format, csv_headers=csv_headers)
            entry = {
                "line_number": idx,
                "timestamp_utc": norm["timestamp_utc"],
                "fields": norm["fields"],
                "raw_line": norm["raw_line"],
                "is_target": idx == target_line,
            }
            context_lines.append(entry)
            if idx == target_line:
                target_entry = entry

    if target_entry is None:
        raise HTTPException(status_code=404, detail="Requested log line was not found or is restricted.")

    return {
        "source_id": f"{filename}:{target_line}",
        "type": "log",
        "filename": filename,
        "file_format": policy.file_format,
        "line_number": target_line,
        "title": f"{filename} (line {target_line})",
        "citation": f"[LOG: {filename}:{target_line}]",
        "timestamp_utc": target_entry["timestamp_utc"],
        "fields": target_entry["fields"],
        "raw_line": target_entry["raw_line"],
        "context_lines": context_lines,
        "content": target_entry["raw_line"],
        "verified_role": context.role,
    }
