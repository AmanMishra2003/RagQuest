# Ingestion & Chunking Pipeline — Implementation & Reasoning

**Date:** 2026-12-02  
**Scope:** Document, Email, and Slack parsing/chunking + `ModelManager` & `EmbeddingManager` (Pre-ChromaDB Vector Ingestion Stage)

---

## 1. Goal & Architectural Role

Before storing vectors in ChromaDB or building retrieval branches, all unstructured/semi-structured text sources (**Documents**, **Emails + Attachments**, and **Slack**) must be converted into normalized LangChain `Document` chunks with:
1. **Verified source provenance & exact citation tags** (`[DOC: filename#pX]`, `[DOC: filename#<section>]`, `[EMAIL: EM-xxxx]`, `[SLACK: SL-xxxx]`).
2. **Chroma-safe primitive metadata** (`str`, `int`, `float`, `bool` only — no nested dicts/lists).
3. **Fail-closed access metadata** (`access_tier="UNASSIGNED"` until the access-policy map is confirmed, never defaulting to `"BASELINE"`).
4. **Guaranteed embedding token fit** against `sentence-transformers/all-MiniLM-L6-v2` (`max_seq_length = 256`, 384-dimensional embeddings).

---

## 2. Dataset Inspection Findings That Shaped the Design

Inspected [mwi_dataset-main](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main) before writing code (per `architecture.md` Section 0: *Do Not Assume*):
- **Documents (`documents/`):** **30 files** total (not 25 as `architecture.md` stated):
  - **20 PDFs:** Page 1 contains a structured header/metadata table (`Document ID`, `Version`, `Effective Date`, `Classification`, `Document Owner`, `Approved By`) and repeating page headers/footers (`MWI Pvt. Ltd. | ...`, `Effective: ...`, `Page X of Y`).
  - **5 DOCX files:** Contrary to `architecture.md`, all 5 DOCX files *do* carry a `Classification` field in their header table alongside `Document ID`, `Version`, `Effective Date`, `Owner`, and `Approved By`.
  - **3 Markdown + 2 TXT files:** Structured header blocks (`Document ID`, `Version`, `Effective Date`, `Owner`/`Maintainers`) and numbered or dashed-banner sections.
- **Emails (`emails/emails.json` + `emails/attachments/`):** 200 records (`42`–`1,590` body chars, avg `782` chars), plus 2 `.txt` attachments (`dmca_notice_apex_audio_vortex.txt` on `EM-0018`, `hdfc_fraud_alert_nov17.txt` on `EM-0070`).
- **Slack (`slack/channels.json`, `users.json`, `messages.json`):** 7 channels (`3` private: `#trust-and-safety`, `#mod-ops`, `#incident-response`), 60 users (`U-xxx` -> `EMP-xxx`), and 650 messages across **212 `(channel_id, thread_ts)` threads** (`1`–`14` messages/thread, avg `3.07`).

---

## 3. Implemented File Structure & Reasoning

```text
backend/
├── pyproject.toml
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── model_manager.py
│   │   └── embedding_manager.py
│   └── ingestion/
│       ├── __init__.py
│       ├── schema.py
│       ├── documents_loader.py
│       ├── emails_loader.py
│       ├── slack_loader.py
│       └── chunker.py
├── scripts/
│   └── preview_chunks.py
└── tests/
    └── test_chunking.py
```

### A. Dependency & Config Layer
- **[pyproject.toml](file:///Users/mac/Desktop/RagQuest/backend/pyproject.toml)** & **[requirements.txt](file:///Users/mac/Desktop/RagQuest/backend/requirements.txt)**
  - **Implementation:** Configured with `uv` (`langchain-core`, `langchain-text-splitters`, `pymupdf`, `python-docx`, `sentence-transformers`, `pytest`). `requirements.txt` stores the clean direct dependencies without transitive/Linux-CUDA lockfile noise.
  - **Reasoning:** Keeps setup reproducible across `uv` and standard `pip` environments while avoiding premature installation of unapproved dependencies.
- **[config.py](file:///Users/mac/Desktop/RagQuest/backend/app/config.py)**
  - **Implementation:** Frozen `Settings` dataclass resolving paths relative to `BACKEND_DIR` (with env var overrides), chunking thresholds (`chunk_size_chars=750`, `chunk_overlap_chars=120`, `email_whole_threshold_chars=900`, `slack_window_max_chars=800`), and standardized hyphenated tier constants (`BASELINE`, `SCOPE-GATED`, `VP-TIER`, fail-closed `UNASSIGNED`).
  - **Reasoning:** Eliminates hardcoded working-directory assumptions and keeps chunking parameters and tier strings consistent across ingestion, retrieval, and tests.

### B. Service Layer (`ModelManager` & `EmbeddingManager`)
- **[model_manager.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/model_manager.py)** (`class ModelManager`)
  - **Implementation:** Lazy-loads and caches `SentenceTransformer` models in `_embedding_models` protected by `threading.Lock` (`self._lock`). Exposes `get_embedding_model()`, `get_tokenizer()`, `get_max_seq_length()`, `count_tokens()`, and `clear_cache()`. Defaults to `local_files_only=True` with fallback to `False` on cache miss.
  - **Reasoning:**
    - *Why lazy + cached:* Loading PyTorch and model weights on every request or ingestion call would be slow and memory-heavy.
    - *Why `self._lock` (simple explanation):* Think of the cache like one shared coffee pot—if two users send a question at the exact same millisecond before the model is loaded, without a lock both threads see an empty cache and load two copies of the heavy model into RAM at once. `with self._lock:` makes the second thread wait briefly so the model loads **only once** and both threads share it.
    - *Why runtime `max_seq_length`:* Reads the true `model.max_seq_length` directly from the loaded model instead of assuming a limit.
- **[embedding_manager.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/embedding_manager.py)** (`class EmbeddingManager`)
  - **Implementation:** Built on `ModelManager`; provides `embed_texts()`, `embed_documents()`, `embed_query()`, `embedding_dimension` (`384`), and `validate_token_lengths()`.
  - **Reasoning:** Separates model lifecycle (`ModelManager`) from embedding operations and token-budget auditing (`EmbeddingManager`), ensuring ingestion and query-time retrieval use identical normalization and embedding logic.

### C. Functional Chunking Layer (`app/ingestion/`)
Chunking is implemented as pure, composable functions rather than heavy class hierarchies:
- **[schema.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/schema.py)**
  - **Functions:** `slugify_section()`, `validate_chroma_metadata()`, `build_chunk_metadata()`, `split_text_with_prefix()`.
  - **Reasoning:**
    - Centralizes metadata construction so every chunk across PDF/DOCX/MD/TXT/Email/Slack carries uniform keys (`source_type`, `source_id`, `chunk_id`, `chunk_index`, `title`, `citation_tag`, `access_tier`, `required_scope`, `allowed_emp_ids`).
    - Rejects non-primitive metadata types immediately before ChromaDB ingestion.
    - `split_text_with_prefix()` subtracts the provenance prefix length from `chunk_size` so prepending `[DOC: ...]` or `[EMAIL: ...]` headers never silently pushes chunks over the character budget.
- **[documents_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/documents_loader.py)**
  - **Functions:** `chunk_pdf_file()`, `chunk_docx_file()`, `chunk_markdown_file()`, `chunk_text_file()`, `load_and_chunk_documents()`, plus shared `_emit_section_chunks()`.
  - **Reasoning:**
    - **PDFs (`pymupdf`):** Extracted **page-by-page** so `[DOC: filename#pX]` citations map to true page numbers. Repeating page headers/footers (`MWI Pvt. Ltd. | ...`, `Effective: ...`, `Page X of Y`, top-right classification repeat) are stripped so boilerplate doesn't pollute embeddings, while Page-1 metadata (`doc_id`, `version`, `effective_date`, `classification`, `owner`) is preserved in metadata on every page's chunks.
    - **DOCX (`python-docx`):** Iterates paragraphs and tables in true document order (`_iter_docx_blocks`), extracts the Page-1 header table separately, converts body tables to Markdown pipe syntax (keeping financial/SLA numbers aligned with column headers), and chunks by numbered section headings citing `[DOC: filename#<section_slug>]`—never fabricating `#pX` page numbers.
    - **MD & TXT:** Splits by Markdown `##` headings or TXT dashed-rule banners, using `_emit_section_chunks()` to share identical chunk emission logic with DOCX.
- **[emails_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/emails_loader.py)**
  - **Functions:** `chunk_email_record()`, `chunk_email_attachment()`, `load_and_chunk_emails()`.
  - **Reasoning:** Since most emails average `782` chars, emails fitting `<= 900` chars stay whole as 1 chunk (`[EMAIL: EM-xxxx]`). Longer emails split while repeating the compact header block (`Email ID`, `Thread`, `Date`, `From`, `To`, `CC`, `Subject`, `Attachments`) on continuation chunks so retrieval never loses who sent/received a fragment. The 2 `.txt` attachments (`EM-0018`, `EM-0070`) are linked via `parent_email_id` and `is_attachment=True` so they inherit parent email citation and future access rules.
- **[slack_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/slack_loader.py)**
  - **Functions:** `group_slack_threads()`, `chunk_slack_thread()`, `load_and_chunk_slack()`.
  - **Reasoning:** Joins `channels.json`, `users.json`, and `messages.json`, grouping strictly by `(channel_id, thread_ts)` in chronological order so unrelated conversations never merge. Long threads split into bounded windows (`~800` chars) with a 1-message overlap for conversational continuity, preserving `primary_message_id`, comma-separated `message_ids`, `participant_emp_ids`, and `is_private`.
- **[chunker.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/chunker.py)**
  - **Functions:** `enforce_token_limit()`, `chunk_all_sources()`, `summarize_chunks()`.
  - **Reasoning:** Character counts (`750` chars) are only an approximation of BPE/WordPiece tokens—dense tables, IDs, or hashes can exceed `256` tokens. `enforce_token_limit()` runs the real `all-MiniLM-L6-v2` tokenizer over every chunk and cleanly sub-splits any chunk exceeding `max_seq_length` while keeping its provenance header and regenerating unique `chunk_id`s.

### D. Verification Tooling
- **[preview_chunks.py](file:///Users/mac/Desktop/RagQuest/backend/scripts/preview_chunks.py):** Dry-run script printing aggregate counts, character/token statistics, and sample chunks per format.
- **[test_chunking.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_chunking.py):** Pytest suite verifying manager behavior, 100% dataset coverage, citation integrity, zero mixed Slack threads, primitive metadata, fail-closed `UNASSIGNED` tier, unique `chunk_id`s, and `0` token-budget violations.

---

## 4. Verified Run Results

- **`backend/.venv/bin/pytest backend/tests/test_chunking.py -v`:** **5 passed** in `6.21s`.
- **`backend/.venv/bin/python backend/scripts/preview_chunks.py`:**
  - **Total chunks:** `1,208` (`document`: `413` [`pdf`: `260`, `docx`: `61`, `txt`: `42`, `md`: `50`], `email`: `540`, `slack`: `255`)
  - **Character lengths:** min `61`, max `763`, avg `529.85`
  - **Token budget (`sentence-transformers/all-MiniLM-L6-v2`):** `max_seq_length = 256`, min `29`, max `256`, avg `167.53`, `over_limit_count = 0`, `embedding_dimension = 384`.

---

## 5. Pending Next Steps (Not Yet Implemented)
1. Approve the **3-tier access-policy map** (`BASELINE` / `SCOPE-GATED` / `VP-TIER`) for the 30 documents, 200 emails, and 7 Slack channels (currently fail-closed at `UNASSIGNED`).
2. Add **ChromaDB indexing** (`backend/app/ingestion/vector_store.py` / `ingest_dataset.py`) using `EmbeddingManager`.
3. Implement **SQLite** and **Logs** retrieval branches + pre-retrieval authorization + parallel coordinator.
