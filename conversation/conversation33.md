# Conversation 33 — Explaining the 3 Entries Inside `storage/chroma_db`

**Date:** 2026-12-02

## User Prompt
> what are three file in storage

## Verified Findings & Explanation
Inspected `collections` and `segments` inside [chroma.sqlite3](file:///Users/mac/Desktop/RagQuest/storage/chroma_db/chroma.sqlite3):
1. [chroma.sqlite3](file:///Users/mac/Desktop/RagQuest/storage/chroma_db/chroma.sqlite3): Main ChromaDB SQLite file storing collection metadata (`mwi_knowledge_base`, dimension `384`), chunk text, IDs, and metadata (`METADATA` segment).
2. `326300c5-0110-4835-8f69-eb5065a6fc9c/`: Active HNSW vector-index segment (`VECTOR`, `urn:chroma:segment/vector/hnsw-local-persisted`) currently referenced by `mwi_knowledge_base`.
3. `223996d5-a866-4da0-bdd7-018a6499e4f6/`: Leftover HNSW folder from the earlier collection before `--reset` was run (no longer referenced in `chroma.sqlite3`).
- Created [conversation33.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation33.md).
