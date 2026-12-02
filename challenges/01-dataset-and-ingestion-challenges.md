# 01 — Dataset & Ingestion Challenges

## 1. Documentation vs. Actual Dataset Mismatches
- **Problem:** [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md#L171-L179) listed `25` documents (`16` PDF, `4` DOCX, `3` MD, `2` TXT) and stated that DOCX files did not have an established `Classification` field.
- **Root Cause Observed:** Inspecting [backend/mwi_dataset-main/documents](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents) directly showed **`30` documents** (`20` PDF, `5` DOCX, `3` MD, `2` TXT), and all `5` DOCX files contain a structured Page-1 metadata table with `Document ID`, `Version`, `Effective Date`, `Classification`, and `Owner`.
- **Resolution:** Built format-specific header extractors in [documents_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/documents_loader.py) based on the actual files rather than assumptions, and verified 100% coverage across all `30` files in [test_chunking.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_chunking.py).

## 2. Nested-Parentheses PDF Classification Bug
- **Problem:** [Information_Security_Onboarding_Guide.pdf](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents/Information_Security_Onboarding_Guide.pdf) ingested with `classification = ')'` instead of `'Internal - Engineering & IT Security'`.
- **Root Cause Observed:** Page 1's running top line is:
  `MWI Pvt. Ltd. | SEC-ONB-014 (v2.3 (Nov 2026 Addendum))`
  The original regex `r"^MWI Pvt\. Ltd\.\s*\|\s*(\S+)\s*\(([^)]+)\)\s*(.+)$"` stopped at the inner `)` of `(Nov 2026 Addendum)` and captured the trailing `)` as `classification`, preventing the metadata-table fallback from populating the true value.
- **Resolution:** Updated `_extract_pdf_header_metadata()` in [documents_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/documents_loader.py#L60-L71) to use `r"^MWI Pvt\. Ltd\.\s*\|\s*(\S+)\s*\((.+)\)\s*(.*)$"` and only assign `meta["classification"]` from line 1 when non-empty, allowing the `Classification` block to populate `'Internal - Engineering & IT Security'`. Verified in [test_access_control.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_access_control.py#L92-L97).

## 3. Character Chunk Size vs. Model Token Budget Overflow
- **Problem:** Recursive character splitting at `750` characters still produced chunks that exceeded `sentence-transformers/all-MiniLM-L6-v2`'s `max_seq_length` (`256` tokens), silently truncating dense Markdown tables, IDs, or log-like strings during embedding.
- **Root Cause Observed:** Dense punctuation, hyphens (`EMP-001`), and pipe-delimited table cells tokenize into far more WordPiece tokens per character than prose.
- **Resolution:** Added `enforce_token_limit()` in [chunker.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/chunker.py#L63-L85) using `ModelManager.count_tokens()` from the loaded model's real tokenizer. Oversized chunks are sub-split while preserving the `[DOC: ...]` / `[EMAIL: ...]` provenance prefix and regenerating unique `chunk_id`s (`over_limit_count = 0` across all `1,208` chunks).

## 4. ChromaDB Primitive Metadata & Multi-Message Slack Threads
- **Problem:** ChromaDB rejects nested dicts and list metadata values, while Slack chunks group multiple messages from a thread into one bounded window (`~800` chars).
- **Resolution:**
  - Enforced `CHROMA_PRIMITIVE_TYPES = (str, int, float, bool)` in `validate_chroma_metadata()` ([schema.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/schema.py#L22-L28)).
  - Serialized grouped Slack message IDs and participant employee IDs as comma-separated strings (`message_ids`, `participant_emp_ids`) in [slack_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/slack_loader.py#L76-L77), while keeping `[SLACK: primary_message_id]` as the citation tag.
