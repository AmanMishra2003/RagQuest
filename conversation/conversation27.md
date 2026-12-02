# Conversation 27 — When to Use `--reset` on `mwi_knowledge_base`

**Date:** 2026-12-02

## User Prompt
> why do i wanna reset mwi_knowledge_base

## Summary of Explanation
- Explained when `--reset` is needed vs. unnecessary:
  - **Use `--reset` when:** chunking parameters change (preventing orphaned old `::chunk_N` IDs), the embedding model changes, or source files are deleted/renamed.
  - **Skip `--reset` when:** only updating metadata on existing `chunk_id`s or adding new documents without changing old splits (`upsert_documents` updates matching IDs in place).
  - **Never** run `--reset` during normal query/API runtime—only during intentional re-indexing.
- Created [conversation27.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation27.md).
