# Conversation 15 — Clean Direct Dependencies in `backend/requirements.txt`

**Date:** 2026-12-02

## User Prompt
> bro add dependencies in requirement.txt

## Summary of Changes
- Replaced the lockfile-exported transitive dump in [requirements.txt](file:///Users/mac/Desktop/RagQuest/backend/requirements.txt) with the clean direct project dependencies matching [pyproject.toml](file:///Users/mac/Desktop/RagQuest/backend/pyproject.toml):
  - `langchain-core>=0.3.0`
  - `langchain-text-splitters>=0.3.0`
  - `pymupdf>=1.24.0`
  - `python-docx>=1.1.0`
  - `sentence-transformers>=3.0.0`
  - `pytest>=8.0.0`
- Created [conversation15.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation15.md).
