# Conversation 10 — Retrieval Pipeline: Document Structure Plan

**Date:** 2026-12-02

## User Prompt
> now let's work on retrival pipeline 
> 
> first let's discuss plan for document structure

## Dataset Inspection Findings (Verified)
Inspected [backend/mwi_dataset-main](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main) before proposing the document schema:
1. **Documents (`documents/`):** Contains **30 files** total (vs. 25 listed in [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md)):
   - **20 PDFs** (sampled [Employee_Handbook_2026.pdf](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents/Employee_Handbook_2026.pdf) and [Q3_2026_Financial_Summary.pdf](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents/Q3_2026_Financial_Summary.pdf)): Page 1 contains a structured metadata table (`Document ID`, `Version`, `Effective Date`, `Classification`, `Document Owner`, `Approved By`), numbered sections, tables, and `Page X of Y` footers.
   - **5 DOCX** files: Contrary to [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md#L178-L179), all 5 DOCX files *do* include a `Classification` field alongside `Document ID`, `Version`, `Effective Date`, `Owner`, and `Approved By` (e.g., `Internal - Partner Onboarding`, `Internal - Communications & Legal`, `Internal - Commercial & Legal`, `Internal & External Agency Template`, `Internal - Vendor Governance`).
   - **3 MD** and **2 TXT** files: Contain structured header blocks (`Document ID`, `Version`, `Effective Date`, `Owner`/`Maintainers`, `Scope`/`Audience`) and numbered or banner-delimited sections.
2. **SQLite (`role_permissions`):** Column is `permission_scope` (not `scope`), containing **22 distinct scopes** in [mwi_enterprise.db](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/database/mwi_enterprise.db).
3. **Emails (`emails/emails.json`):** 200 JSON records with keys `email_id`, `thread_id`, `timestamp_utc`, `sender`, `recipients`, `cc`, `subject`, `body`, `attachments` (2 emails have attachments referencing `emails/attachments/*.txt`).
4. **Slack (`slack/channels.json`, `slack/messages.json`):** 7 channels (`CH-01`–`CH-07`, 3 private: `#trust-and-safety`, `#mod-ops`, `#incident-response` with `member_user_ids` counts 27, 13, 60) and 650 messages (`message_id`, `channel_id`, `channel_name`, `thread_ts`, `is_thread_reply`, `user_id`, `emp_id`, `timestamp_utc`, `text`).

## Proposed Document Structure Plan
- **Layer A — ChromaDB `Document` Schema (`documents`, `emails`, `slack`):**
  - Single ChromaDB collection with primitive-only metadata (`source_type`, `source_id`, `chunk_id`, `chunk_index`, `title`, `citation_tag`, standardized hyphenated `access_tier` (`BASELINE` | `SCOPE-GATED` | `VP-TIER`), `required_scope`, and optional serialized participant/member IDs).
  - Format-specific parsing preserving page numbers for PDFs (`[DOC: filename#pX]`), section identifiers without fabricated page numbers for DOCX/MD/TXT, email header+body normalization with attachment linkage, and Slack thread/small-window grouping preserving all constituent `SL-xxxx` message IDs.
- **Layer B — Unified Runtime `EvidenceItem`:** Common post-retrieval wrapper across Vector, SQLite, and Logs branches so central `can_access()`, citation validation, LLM context assembly, and `SourceViewer` operate uniformly.
- **Open Decisions Flagged for User Confirmation:** Full 30-document access-tier/scope mapping, non-PDF citation format, email and Slack private-channel visibility policies, attachment indexing mode, and baseline chunking confirmation.

## Implementations
- Created [conversation10.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation10.md).
- No application code modified yet (planning/discussion phase).
