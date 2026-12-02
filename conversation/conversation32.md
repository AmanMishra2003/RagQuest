# Conversation 32 — Locating Persisted ChromaDB Embeddings on Disk

**Date:** 2026-12-02

## User Prompt
> where is embedding stored i cannot see any store in directory

## Summary of Findings & Explanation
- Verified the persisted ChromaDB directory at the **project root** (outside `backend/`): [storage/chroma_db](file:///Users/mac/Desktop/RagQuest/storage/chroma_db) (configured in [config.py](file:///Users/mac/Desktop/RagQuest/backend/app/config.py) as `PROJECT_ROOT / "storage" / "chroma_db"`).
- Listed the actual files on disk:
  - [chroma.sqlite3](file:///Users/mac/Desktop/RagQuest/storage/chroma_db/chroma.sqlite3) (~15.3 MB — stores chunk text, IDs, and metadata)
  - HNSW segment folders (`data_level0.bin`, `header.bin`, `length.bin`, `link_lists.bin`, `index_metadata.pickle` — stores the `384`-d vector index)
- Created [conversation32.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation32.md).
