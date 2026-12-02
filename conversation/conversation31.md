# Conversation 31 — Difference Between `ModelManager` and `EmbeddingManager`

**Date:** 2026-12-02

## User Prompt
> how model_manager and embedding manager different

## Summary of Explanation
- Contrasted [model_manager.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/model_manager.py) (`ModelManager`) and [embedding_manager.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/embedding_manager.py) (`EmbeddingManager`):
  - **`ModelManager`** owns model lifecycle: thread-safe lazy loading (`self._lock`), in-memory model caching, offline/online fallback, tokenizer access, `get_max_seq_length()`, `count_tokens()`, and `clear_cache()` (and can later host the DeBERTa zero-shot model too).
  - **`EmbeddingManager`** sits on top of `ModelManager` and owns vector/embedding tasks: `embed_texts()`, `embed_documents()`, `embed_query()`, `embedding_dimension` (`384`), and `validate_token_lengths()`.
- Created [conversation31.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation31.md).
