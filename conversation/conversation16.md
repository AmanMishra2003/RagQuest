# Conversation 16 — Why `ModelManager.get_embedding_model` Uses `self._lock`

**Date:** 2026-12-02

## User Prompt
> *(Snippet of `ModelManager.get_embedding_model`)*
> why we are locking this

## Summary of Explanation
- Explained that `self._lock` (`threading.Lock`) prevents a **cache-miss race condition (thundering herd / duplicate model load)** when concurrent FastAPI worker threads or parallel retrieval tasks call `get_embedding_model()` simultaneously before the model is cached.
- Without the lock, two threads could both see `resolved_name not in self._embedding_models` and load duplicate copies of `SentenceTransformer` weights into RAM at the same time (or collide on Hugging Face cache initialization).
- Noted the lock also keeps `clear_cache()` synchronized with `get_embedding_model()`, and mentioned double-checked locking as a simple optimization if multiple heavy models are ever loaded dynamically at runtime.
- Created [conversation16.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation16.md).
