# Conversation 11 — Chunking Pipeline Pre-Implementation Preview

**Date:** 2026-12-02

## User Prompt
> yes complete chunking process we will do advance implementation later
> 
> give me a preview what are u goint to implement before implenting

## Pre-Implementation Inspection Findings (Verified)
1. **All 20 PDFs (`documents/`):** Inspected Page-1 headers and classifications (`Internal - All Employees`, `Internal - All Hands`, `Public & Internal Governance`, `Internal - Confidential Financial Report`, `Internal - Security Standard`, `Internal - Incident Response`, `Internal - Legal & Security Governance`, `Internal & Legal Operations`, `Internal - Compliance & Risk`, `Internal - Trust & Safety Operations`, `Internal - Finance & Payment Engineering`, `Internal - Product & Finance`, `Internal - Engineering Postmortem`, `Internal - Engineering Architecture`, `Internal - Engineering & IT Security`, `Internal - Campaign Operations`, `Internal & Partner Governance`, `Internal & Partner Preview Specification`), plus `Document ID`, `Version`, `Effective Date`, `Document Owner`, and `Page 1 of Y` footers.
2. **Emails (`emails/emails.json` + `emails/attachments/`):** 200 emails with body lengths 42–1,590 chars (avg 782 chars). Two emails carry `.txt` attachments:
   - `EM-0018`: `dmca_notice_apex_audio_vortex.txt` (1,703 chars, 38 lines)
   - `EM-0070`: `hdfc_fraud_alert_nov17.txt` (2,304 chars, 37 lines)
3. **Slack (`slack/users.json`, `slack/messages.json`):** 60 users (`U-xxx` -> `EMP-xxx`), 650 messages grouped across 212 `(channel_id, thread_ts)` threads (1–14 messages per thread, avg 3.07).

## Proposed Chunking Implementation Preview (Pending User Approval)
- **Backend Setup (`backend/pyproject.toml` via `uv`):** `langchain-core`, `langchain-text-splitters`, `pymupdf`, `python-docx`, `sentence-transformers`, `pytest`.
- **Modules Planned:**
  - `backend/app/config.py`
  - `backend/app/ingestion/schema.py`
  - `backend/app/ingestion/documents_loader.py`
  - `backend/app/ingestion/emails_loader.py`
  - `backend/app/ingestion/slack_loader.py`
  - `backend/app/ingestion/chunker.py`
  - `backend/scripts/preview_chunks.py`
  - `backend/tests/test_chunking.py`
- **Chunking Rules:** Baseline recursive chunking (`~750–800` chars target, `~120` chars overlap) validated against `all-MiniLM-L6-v2`'s actual `max_seq_length`, preserving exact `[DOC: file#pX]` (PDF), `[DOC: file#<section>]` (DOCX/MD/TXT), `[EMAIL: EM-xxxx]`, and `[SLACK: SL-xxxx]` provenance with fail-closed `access_tier="UNASSIGNED"` until policy mapping is approved.

## Implementations
- Created [conversation11.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation11.md).
- No application code written yet (awaiting user approval of the preview).
