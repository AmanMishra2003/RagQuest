# ChatBuddy (MWI Knowledge Assistant) — High-Level System Design & Architecture Context

> Use this specification directly to generate an accurate High-Level System Design (HLD) diagram. Every component, model name, database, optimization, and execution sequence listed below reflects the exact implemented codebase (`RagQuest`).

---

## 1. Exact Technology Stack, Models & Storage

### Presentation Layer (Frontend)
- **Framework:** React 19 + Vite (`frontend/ChatBuddy`)
- **Rendering & Inspection:** `react-markdown` + `remark-gfm` (structured Markdown & SQL tables), `react-pdf` + `pdfjs-dist` worker (interactive PDF page viewer)
- **Client Trust Boundary:** Untrusted client. Sends only `{ role, question }` to `/api/chat` and `{ source_id, role, citation }` to `/api/sources/{source_id}`; never handles permission scopes or authorization logic.

### Application & API Layer (Backend)
- **API Framework:** FastAPI + Uvicorn (`backend/server.py`, port `8000`, CORS enabled for `localhost:5173` / `4173`)
- **HTTP Client for LLM:** `httpx` (OpenAI-compatible `/chat/completions`)

### Local ML Models (`ModelManager` — CPU, `local_files_only=True`)
1. **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (384-dim normalized vectors; used for ChromaDB indexing/querying and `OffTopicQueryCache` cosine similarity)
2. **Zero-Shot Intent Classifier:** `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` (Hugging Face NLI `zero-shot-classification` pipeline)
3. **Cross-Encoder Reranker:** `cross-encoder/ms-marco-MiniLM-L-6-v2` (loaded on CPU with `dtype=torch.float64` to prevent macOS ARM64 `float32` SIGBUS crash, guarded by thread-safe `_inference_lock`)

### External LLM
- **Primary Model:** **`nvidia/nemotron-3.5-lightning-30b-a3b`**
- **Endpoint:** NVIDIA NIM OpenAI-compatible Chat Completions API (`https://integrate.api.nvidia.com/v1/chat/completions`, with automatic routing to OpenRouter `https://openrouter.ai/api/v1` when using `sk-or-` / `OPENROUTER_API_KEY`)
- **Runtime Parameters:** `temperature=0.2`, `top_p=0.95`, `max_tokens=8192`, `stream=False`, `chat_template_kwargs={"enable_thinking": False}` (disables chain-of-thought leakage + prevents reasoning token truncation)

### Data & Vector Storage
1. **Vector Database:** **Persistent ChromaDB** (`storage/chroma_db`, collection `mwi_knowledge_base`, `hnsw:space: cosine`, `1,210` normalized chunks, `0` `UNASSIGNED`)
   - Stores normalized chunks from **30 Documents** (`16` PDF, `4` DOCX, `3` MD, `2` TXT; `750` chars / `120` overlap), **200 Emails + Attachments** (`<= 900` chars kept whole), and **650 Slack Messages** across 7 channels (grouped in same-thread windows `<= 800` chars).
2. **Relational Database:** **SQLite** (`backend/mwi_dataset-main/database/mwi_enterprise.db`) opened strictly in **read-only URI mode (`?mode=ro`)**
   - 11 tables: `employees`, `role_permissions`, `agencies`, `creators`, `channel_status`, `dmca_strikes`, `projects`, `transactions`, `payouts`, `fraud_overrides`, `incidents`.
3. **Operational Logs:** **6 Raw Log Files** (`backend/mwi_dataset-main/logs/`: `auth_access.log`, `cloud_acl_audit.json`, `moderation_audit.log`, `rtmp_ingest.log`, `gifting_events.csv`, `payment_gateway.csv`) scanned deterministically by 1-based line number.

---

## 2. Exact Request-to-Response Data Sequence (`POST /api/chat`)

Draw the main flow strictly in this numbered order:

1. **Step 1 — Request Entry & Role Resolution (`app/access/resolver.py`, `role_map.py`)**
   - Receives `{ role, question }`.
   - Maps role title (1 of 34 fixed roles) → SQLite `employees` & `role_permissions` lookup (evaluated at fixed date `2026-11-25`) → produces immutable `EmployeeAccessContext` (`emp_id`, `name`, `department`, `allowed_scopes`, `is_authorized_vp`).
2. **Step 2 — Contextual Input Security Guard (`app/security/input_guard.py`)**
   - Screens for SQL injection (`' OR '1'='1`, stacked DDL/DML, `UNION SELECT`, comment evasion, `sqlite_master` probing) and explicit prompt-injection / role-impersonation / system-prompt & secret-dumping attempts.
   - Allows legitimate technical/audit questions mentioning SQL keywords (`SELECT`, `SQL_EXEC DELETE`).
   - **If blocked:** Immediately returns `"Na ah mate!!!"` (0 retrieval, 0 LLM calls).
3. **Step 3 — Early Zero-Shot Intent & Permission Gate (`app/security/intent_gate.py`)**
   - **Optimization A — `OffTopicQueryCache`:** If query lacks MWI entity IDs, embeds query with `all-MiniLM-L6-v2` and checks cosine similarity `>= 0.90` against previously confirmed off-topic queries. Hit → fast-path `DENY_OFF_TOPIC`.
   - **DeBERTa NLI Scoring:** Evaluates query across 10 internal MWI domain groups (`baseline_company`, `baseline_org_id`, `finance_payouts`, `dmca_legal`, `trust_safety_mod`, `engineering_infra`, `partnerships_crm`, `hr_directory`, `product_comms`, `vp_executive`) + `off_topic`, plus a 2-way `work_relevance` check (`T_low=0.35`, `T_maybe=0.45`, `T_high=0.70`, `margin=0.18`, `work_relevance_min=0.60`).
   - **Early Exits (0 retrieval, 0 LLM):**
     - `DENY_OFF_TOPIC` → records embedding in cache, returns `"No information regarding this"`.
     - `DENY_UNAUTHORIZED` → denies early if top domain requires scopes the employee lacks.
   - `ALLOW` → proceeds to Step 4.
4. **Step 4 — Deterministic Query Analysis (`app/retrieval/query_analyzer.py`)**
   - Extracts entity IDs (`EMP-`, `CR-`, `AG-`, `PAY-`, `TXN-`, `PGW-`, `VWR-`, `INC-`, `PRJ-`, `STR-`, `OVR-`, `EM-`, `SL-`, `SK-`), technical tokens (`s3://`, IPs, `ingest-bom-xx`, `SEV-1/2`, `PUT_BUCKET_ACL`, `ERR_DROP_CONN`, `OOM`, `SQL_EXEC`), phrase synonyms, SQL table intents (`sql_intents`), log file targets (`log_targets`), names, and keywords.
5. **Step 5 — Hybrid Parallel Retrieval (`app/retrieval/coordinator.py`)**
   - Uses `ThreadPoolExecutor(max_workers=2)` to execute all 3 retrieval branches concurrently:
     - **Caller Thread (Vector + Email + Exact-ID — avoids macOS small worker-thread stack crashes):**
       - **5A. General Semantic + Rerank:** ChromaDB top `20` (`SEMANTIC_CANDIDATE_K=20`) across Docs/Emails/Slack → validate + deduplicate + **pre-rerank RBAC filter** (`can_read`, `can_access_email`, `can_access_slack`) → `CrossEncoder` (`ms-marco-MiniLM-L-6-v2`) → sort descending → retain top **`3`** (`SEMANTIC_FINAL_K=3`, preserving separate `cosine_similarity` & `reranker_score`).
       - **5B. Dedicated Email Semantic + Rerank (`retrieve_emails`):** ChromaDB `where={"source_type": "email"}` top `20` → RBAC filter & dedupe → `CrossEncoder` → top **`3`** (`EMAIL_FINAL_K=3`).
       - **5C. Exact-ID Bypass (`_collect_exact_matches`):** Queries ChromaDB directly by `email_id` metadata & `$contains` on entity/technical tokens (`limit=2` per token). Authorizes hits, prioritizes distinct `source_id`s, **bypasses CrossEncoder**, retains up to **`3`** (`EXACT_FINAL_K=3`), and merges/deduplicates with semantic hits by `chunk_id`.
     - **Worker Thread 1 (SQLite Branch — `sql_retriever.py`):** Runs constrained, read-only parameterized SQL templates on authorized tables (`can_access_sql_table`) → redacts restricted columns (`workstation_ip`) via `filter_sql_row()` → returns top **`3`** (`SQL_FINAL_K=3`).
     - **Worker Thread 2 (Log Branch — `log_retriever.py`):** Scans authorized log files (`can_access_log`), scores lines deterministically (`anchor_hits * 10 + soft_hits * 1.5`), drops any lines matching `LOG_SECRET_RE` → returns top **`3`** (`LOG_FINAL_K=3`).
6. **Step 6 — Central Merge, Sort & Second-Line RBAC Gate (`coordinator.py`)**
   - Combines SQL, Logs, and Vector items; sorts Exact-ID items first, then descending score; deduplicates by `item_id`.
   - Enforces **`verify_item_authorized(item, context)`** centrally on every merged item; caps total items at **`15`** (`max_total_items=15`).
7. **Step 7 — Pre-LLM Authorization & Indirect-Injection Isolation (`app/llm/context_builder.py`)**
   - Re-checks `verify_item_authorized()` on every item immediately before prompt construction.
   - Strips XML delimiter spoofing (`<evidence>`, `<system>`, `<instruction>`, `<prompt>`).
   - Builds `allowed_citations` allowlist (exact `citation_tag`, Slack thread `message_ids`, doc-level tags) and delimited `<evidence>` prompt blocks.
8. **Step 8 — LLM Synthesis (`app/llm/generator.py`)**
   - Single Chat Completions call to **`nvidia/nemotron-3.5-lightning-30b-a3b`** (`max_tokens=8192`, `enable_thinking=False`).
   - Strips any `<think>...</think>` or unmatched `</think>` prefixes via `_extract_completion_text()`.
   - LLM connects evidence via cross-table/cross-source reasoning in context, omits unused chunks, and formats concise indented bullets + grouped `Supporting Evidence` (or returns exact `"No information regarding this"` when evidence does not answer the query).
9. **Step 9 — Post-Generation Output Security & Citation Guard (`app/security/output_guard.py`)**
   - **Hard Security Blocks (Whole-Answer Rejection):** Rejects immediately if per-request `MWI-CANARY-...` token, API key/password pattern, or unauthorized `workstation_ip` appears.
   - **Smart Per-Citation Verification:** Normalizes Unicode dashes (`–`, `—`, `−` → `-`), separates verifiable identity from parenthetical decoration (e.g., `(Section 4.2)`), expands verified ranges (`#p1–#p3`, `LOG: file:a–b`, `EM-..`, `SL-..`) & comma lists, and ignores `[TYPE: ...]` placeholders.
   - **Per-Item Removal:** Quietly removes any single unverified citation instead of discarding valid prose; fails closed to `build_structured_evidence_fallback()` **only** if invalid citations occurred and zero verified citations remain (or on API/key errors).
10. **Step 10 — Response & Re-Authorized Interactive Source Inspection (`app/routes/sources.py`)**
    - Returns `{ answer, sources, grouped_evidence, security, generation, retrieval, classification }` (clearing `sources`/`grouped_evidence` when answer is `"No information regarding this"`).
    - Clicking any citation triggers `GET /api/sources/{source_id}?role=...` (or `/file` for PDF streaming), which **re-executes RBAC verification per request** before rendering PDF pages (`react-pdf`), SQLite tables (`NULL` vs `""`), numbered log lines, emails, or Slack threads.

---

## 3. Summary of Key Optimizations Used (Highlight in HLD)
1. **Startup Model Preloading & Thread-Safe Caching (`server.py` lifespan + `ModelManager`):** Preloads `all-MiniLM-L6-v2`, `deberta-v3-xsmall`, and `ms-marco-MiniLM-L-6-v2` once on startup; `torch.set_num_threads(1)`, `TOKENIZERS_PARALLELISM=false`, `dtype=torch.float64` on CPU to eliminate macOS SIGBUS/OpenMP contention.
2. **Early-Exit Cost Saving Pipeline (`InputSecurityGuard` → `OffTopicQueryCache` → `ZeroShotIntentGate`):** Rejects attacks, cached off-topic repeats (`cos >= 0.90`), and unauthorized domain queries before running embeddings, reranking, SQL, logs, or NVIDIA NIM calls.
3. **Caller-Thread Vector + Worker-Thread SQL/Log Concurrency:** `ThreadPoolExecutor(max_workers=2)` overlaps SQLite & disk log I/O with PyTorch embedding/rerank compute while keeping PyTorch safely on the caller thread.
4. **RBAC-Before-Rerank Filtering:** Authorizes and deduplicates the `20` ChromaDB candidates *before* CrossEncoder inference so the reranker never wastes compute on unauthorized chunks.
5. **Dual-Path Exact-ID Bypass + Distinct-Source Prioritization:** Prevents exact entity IDs (`PAY-8801`, `EM-0054`, `INC-2026-020`) from being evicted by semantic top-3 limits while capping multi-chunk spam (`limit=2`/token, `EXACT_FINAL_K=3`, `SEMANTIC_FINAL_K=3`, `EMAIL_FINAL_K=3`, `SQL_FINAL_K=3`, `LOG_FINAL_K=3`, `max_total_items=15`).
6. **Non-Brittle Per-Citation Guard + Reasoning Disable (`enable_thinking=False`):** Prevents token-budget truncation and CoT leaks in Nemotron 3.5 Lightning, and strips individual bad citations cleanly without falling back to raw chunk dumps.
