# Conversation 18 — What Is Needed Next for Chunking & Indexing

**Date:** 2026-12-02

## User Prompt
> ok what do i need to do for chunking

## Summary of Guidance
- Clarified that **chunking itself is already complete and tested** (`1,208` chunks across all 30 documents, 200 emails + 2 attachments, and 650 Slack messages, `0` token-limit violations).
- Listed how the user can run/inspect chunking locally (`scripts/preview_chunks.py` and `pytest tests/test_chunking.py -v`).
- Listed the **two decisions needed from the user** before moving to the next step (ChromaDB indexing):
  1. Confirm the 3-tier access-policy mapping (`BASELINE`, `SCOPE-GATED`, `VP-TIER`) for the 30 documents, 200 emails, and 7 Slack channels (currently fail-closed at `UNASSIGNED`).
  2. Approve adding `chromadb` to persist the chunk embeddings into `storage/chroma_db/`.
- Created [conversation18.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation18.md).
