# Vector Store Implementation (`ChromaDB`) — Changes & Reasoning

**Date:** 2026-12-02  
**Scope:** Persistent ChromaDB vector store (`VectorStoreManager`), CLI dataset ingestion, and verification tests

---

## 1. Overview & Design Goals

After validating the `1,208` chunks produced by `app/ingestion/` (`documents`, `emails`, `slack`), this stage adds persistent vector indexing in **ChromaDB** while enforcing the repository's core architectural invariants:
1. **Single unified collection (`mwi_knowledge_base`)** for `document`, `email`, and `slack` chunks, distinguished by `source_type` metadata (per [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md#L538-L541)).
2. **Cosine similarity space (`hnsw:space: cosine`)** paired with L2-normalized `384`-dimensional `sentence-transformers/all-MiniLM-L6-v2` embeddings via `EmbeddingManager`.
3. **Deterministic, idempotent upserts** keyed by `metadata["chunk_id"]` so re-running ingestion (e.g., after applying access-control classifications) updates records cleanly without creating duplicates.
4. **Fail-closed safety preserved:** Every ingested chunk retains `access_tier="UNASSIGNED"` until the 3-tier access-policy map is confirmed and applied.

---

## 2. Files Added & Modified

### A. Dependencies
- **[pyproject.toml](file:///Users/mac/Desktop/RagQuest/backend/pyproject.toml)** & **`uv.lock`**: Added `chromadb==1.5.9` via `uv add --directory backend chromadb`.
- **[requirements.txt](file:///Users/mac/Desktop/RagQuest/backend/requirements.txt)**: Added `chromadb>=1.5.0` alongside the direct project dependencies.

### B. Configuration & Exports
- **[config.py](file:///Users/mac/Desktop/RagQuest/backend/app/config.py)**
  - Added `chroma_collection_name: str = os.getenv("CHROMA_COLLECTION_NAME", "mwi_knowledge_base")` alongside `chroma_path` (`/Users/mac/Desktop/RagQuest/storage/chroma_db`).
- **[services/\_\_init\_\_.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/__init__.py)**
  - Exported `VectorStoreManager` alongside `ModelManager` and `EmbeddingManager`.

### C. Vector Store Service (`VectorStoreManager`)
- **[vector_store.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/vector_store.py)** (`class VectorStoreManager`)
  - **`__init__(persist_directory, collection_name, embedding_manager)`:** Ensures the persistence directory exists, attaches an `EmbeddingManager`, and opens `chromadb.PersistentClient`.
  - **`get_collection()`:** Gets or creates the unified collection configured with `metadata={"hnsw:space": "cosine"}`.
  - **`count()`:** Returns total stored chunk count in the collection.
  - **`reset_collection()`:** Deletes the existing collection if present and recreates it cleanly for full rebuilds.
  - **`upsert_documents(documents, batch_size=128)`:** Validates Chroma-primitive metadata (`validate_chroma_metadata`) and non-empty `chunk_id` on every `Document`, computes batch embeddings through `EmbeddingManager.embed_texts()`, and calls `collection.upsert(...)`.
  - **`query(query_text, n_results=10, where=None)`:** Embeds the query via `EmbeddingManager.embed_query()`, caps `n_results` safely to `collection.count()` (returning `[]` if empty), executes `collection.query(...)`, and returns normalized hit dicts (`chunk_id`, `content`, `metadata`, `distance`, `score` = `round(1.0 - distance, 6)`).

### D. CLI Ingestion Script
- **[ingest_dataset.py](file:///Users/mac/Desktop/RagQuest/backend/scripts/ingest_dataset.py)**
  - Supports `--reset` (rebuild collection from scratch) and `--batch-size` (default `128`).
  - Runs `chunk_all_sources(..., enforce_tokens=True)`, generates summary/token statistics via `summarize_chunks()`, upserts all chunks via `VectorStoreManager.upsert_documents()`, and prints a JSON report verifying `upserted_count == collection_total_count`.

### E. Automated Tests
- **[test_vector_store.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_vector_store.py)**
  - `test_vector_store_upsert_query_and_idempotency`: Uses an isolated `tmp_path` Chroma directory to verify batch upsert, idempotency on re-upsert, semantic ranking, metadata `where={"source_type": "email"}` filtering, fail-closed `UNASSIGNED` tier preservation, and `reset_collection()`.
  - `test_persisted_mwi_chroma_collection_populated`: Verifies the live persisted `/Users/mac/Desktop/RagQuest/storage/chroma_db` collection (`mwi_knowledge_base`) contains `1,208` chunks and retrieves [Employee_Handbook_2026.pdf](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents/Employee_Handbook_2026.pdf) for `"Bengaluru HQ hybrid workplace core days"`.

---

## 3. Verified Execution Outputs

### Ingestion Run (`backend/.venv/bin/python backend/scripts/ingest_dataset.py --reset`)
- `chroma_path`: `/Users/mac/Desktop/RagQuest/storage/chroma_db`
- `collection_name`: `mwi_knowledge_base`
- `upserted_count`: `1208`
- `collection_total_count`: `1208`
- `embedding_dimension`: `384`
- Breakdown: `document`: `413` (`pdf`: `260`, `docx`: `61`, `txt`: `42`, `md`: `50`), `email`: `540`, `slack`: `255`
- Token budget (`sentence-transformers/all-MiniLM-L6-v2`, `max_seq_length: 256`): min `29`, max `256`, avg `167.53`, `over_limit_count: 0`

### Test Run (`backend/.venv/bin/pytest backend/tests -v`)
- **7 passed** in `7.88s`:
  - `5` tests in [test_chunking.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_chunking.py)
  - `2` tests in [test_vector_store.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_vector_store.py)
