# Conversation 26 — Explaining `build_vector_db.py --reset`

**Date:** 2026-12-02

## User Prompt
> backend/.venv/bin/python backend/scripts/build_vector_db.py --reset
> what deos this do

## Summary of Explanation
- Broke down each part of the command:
  1. `backend/.venv/bin/python`: Uses the isolated virtual environment inside `backend/.venv` with all installed dependencies.
  2. `backend/scripts/build_vector_db.py`: Runs the 3-step pipeline (`chunk_all_sources()` → `embed_documents()` → `upsert_documents()`) to store `1,208` chunks and `384`-d embeddings in `storage/chroma_db` (`mwi_knowledge_base`) and print a JSON summary.
  3. `--reset`: Deletes and recreates the ChromaDB collection before inserting so no stale chunks remain from earlier runs (omitting `--reset` updates existing IDs in place).
- Created [conversation26.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation26.md).
