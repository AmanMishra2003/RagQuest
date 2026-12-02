# Conversation 28 — Minimal Non-Resetting Chunk → Embed → Store Script

**Date:** 2026-12-02

## User Prompt
> i do not wanna reset just give me a small script to create embedding and store in vectordb

## Summary of Response
- Provided a minimal 15-line Python script using `ModelManager`, `EmbeddingManager`, `VectorStoreManager`, and `chunk_all_sources()` to chunk, embed, and upsert into ChromaDB without resetting.
- Noted that running [build_vector_db.py](file:///Users/mac/Desktop/RagQuest/backend/scripts/build_vector_db.py) without `--reset` (`backend/.venv/bin/python backend/scripts/build_vector_db.py`) already defaults to `reset=False`.
- Created [conversation28.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation28.md).
