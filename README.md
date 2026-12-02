# RagQuest — ChatBuddy (MWI Knowledge Assistant)

An RBAC-enforced, multi-source Enterprise RAG Knowledge Assistant built for **Media Wave Interactive (MWI Pvt. Ltd.)**.  
ChatBuddy lets employees query company PDFs/documents, a read-only 11-table SQLite database, operational logs, emails, and Slack threads while enforcing strict role-based permissions, injection defenses, cross-encoder reranking, citation verification, and an interactive evidence viewer.

---

## Screenshots

### Multi-Source Financial & Policy Investigation (SQLite + Policy PDF + Emails)
![ChatBuddy Q1 Payout Exception Investigation](docs/screenshots/q1-payout-investigation.png)

### Cloud Security Incident & ACL Audit Investigation (Audit Logs + Security PDF + Emails)
![ChatBuddy Q2 Cloud Bucket Exposure Investigation](docs/screenshots/q2-bucket-exposure.png)

---

## Architecture Overview

```mermaid
flowchart TD
    U["User Query + Selected Role"] --> RR["Role Resolution (SQLite role -> emp_id & active scopes)"]
    RR --> IG["InputSecurityGuard (Contextual SQLi & Prompt Injection)"]
    IG -->|"Blocked"| NA["Exact Refusal: Na ah mate!!!"]
    IG -->|"Safe"| ZG["ZeroShotIntentGate (DeBERTa-v3-xsmall NLI + OffTopicQueryCache)"]
    ZG -->|"DENY_OFF_TOPIC"| NOINFO["No information regarding this"]
    ZG -->|"DENY_UNAUTHORIZED"| DENY["Role Permission Denial"]
    ZG -->|"ALLOW"| QA["QueryAnalyzer (IDs, Tech Tokens, SQL Intents, Log Targets)"]

    QA --> PAR["RetrievalCoordinator (ThreadPoolExecutor Parallel Branches)"]
    PAR --> VEC["Vector + Email Rerank (ChromaDB 20 -> RBAC -> CrossEncoder Top 3) + Exact-ID Top 3"]
    PAR --> SQL["SQLite Branch (Parameterized Templates -> Column Redaction -> Top 3)"]
    PAR --> LOG["Logs Branch (Deterministic Scan -> Secret Filter -> Top 3)"]

    VEC --> MRG["Merge, Deduplicate & verify_item_authorized() (Max 15 Items)"]
    SQL --> MRG
    LOG --> MRG

    MRG --> CB["Context Builder (Final Auth Check + Tag Sanitization)"]
    CB --> LLM["AnswerGenerator (nvidia/nemotron-3.5-lightning-30b-a3b)"]
    LLM --> OG["OutputSecurityGuard (Canary, Secrets, workstation_ip, Citation Guard)"]
    OG --> UI["Structured Markdown + Supporting Evidence + Interactive Source Viewer"]
```

---

## Key Features

### 1. Three-Tier Role-Based Access Control (RBAC)
- **Untrusted Frontend Principle:** The React UI sends only a job-role title (out of **34** company roles) and question.
- **SQLite Identity Resolution:** Maps role titles to fixed `emp_id`s and evaluates active permissions at `2026-11-25` across `BASELINE`, `SCOPE-GATED`, `VP-TIER` (`EMP-001`, `EMP-002`), and fail-closed `UNASSIGNED` policies (`backend/app/access/policy.py`).
- **Row & Column Redaction:** Restricts sensitive SQLite columns (such as `workstation_ip` for non-infrastructure roles) and blocks private Slack channels, restricted logs, and secret-bearing rows prior to LLM context construction.

### 2. Multi-Layer Security & Citation Guardrails
- **Contextual Input Guard (`backend/app/security/input_guard.py`):** Blocks SQL injection and instruction-override / privilege-escalation / secret-dump attempts with `"Na ah mate!!!"` while allowing legitimate technical or audit questions mentioning SQL concepts.
- **Zero-Shot Intent Gate (`backend/app/security/intent_gate.py`):** Uses `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` + `OffTopicQueryCache` to short-circuit off-topic or clearly unauthorized requests before retrieval.
- **Output Security Guard (`backend/app/security/output_guard.py`):**
  - Performs hard blocks on per-request canary token leaks, API keys/secrets, and unauthorized `workstation_ip` disclosures.
  - Normalizes Unicode dashes, separates parenthetical decorations (e.g., `(Section 4.2)`), expands verified page/log/email/Slack ranges, and strips individual unverified citations cleanly instead of needlessly discarding valid synthesized answers (failing closed to `build_structured_evidence_fallback()` only if zero verified citations remain).

### 3. Hybrid Parallel Retrieval & Reranking (`backend/app/retrieval/`)
- **Vector Semantic + Cross-Encoder Rerank:** Queries `20` ChromaDB candidates, filters by RBAC and deduplicates **before** reranking with `cross-encoder/ms-marco-MiniLM-L-6-v2`, retaining top `3` general semantic chunks (`SEMANTIC_FINAL_K=3`) and top `3` semantic email chunks (`EMAIL_FINAL_K=3`).
- **Exact-ID Bypass:** Entity IDs (`CR-`, `PAY-`, `INC-`, `EM-`, `SL-`, `OVR-`, etc.), `s3://` buckets, and names are retrieved directly via `Exact-ID` lookup (`EXACT_FINAL_K=3`, prioritizing distinct sources) without being evicted by semantic caps.
- **SQLite & Logs:** Parameterized read-only SQL queries (`SQL_FINAL_K=3`) and deterministic log scanning (`LOG_FINAL_K=3`) run in `ThreadPoolExecutor` workers alongside caller-thread vector/rerank execution.

### 4. Structured Answer Viewer (`frontend/ChatBuddy/`)
- **Markdown & Tables:** Renders indented chatbot answers, GFM Markdown tables, clickable inline citations, and collapsible grouped Supporting Evidence (`react-markdown` + `remark-gfm`).
- **Interactive Source Viewer (`SourceViewer.jsx`):** Re-authorizes every click via `GET /api/sources/{source_id}?role=...` and renders:
  - **PDFs** with `react-pdf` page navigation and cited-page highlighting (`/api/sources/{id}/file`)
  - **DOCX / MD / TXT** sectioned text without fabricated page numbers
  - **SQLite records** in horizontally scrollable tables distinguishing `NULL` from `""`
  - **Logs** with line numbers and parsed JSON/KV fields
  - **Emails & Slack threads** in structured email and chat layouts across desktop modals and mobile full-screen views

---

## Project Structure

```text
RagQuest/
├── backend/
│   ├── app/
│   │   ├── access/        # Role map, SQLite resolver, three-tier RBAC policy
│   │   ├── ingestion/     # Document, email, and Slack chunk loaders + metadata schema
│   │   ├── llm/           # Context sanitization/packing & Nemotron OpenAI-compatible generator
│   │   ├── retrieval/     # QueryAnalyzer, VectorRetriever, SqlRetriever, LogRetriever, Coordinator
│   │   ├── routes/        # FastAPI routers (/api/health, /api/roles, /api/classify, /api/chat, /api/sources)
│   │   ├── security/      # InputSecurityGuard, ZeroShotIntentGate, OutputSecurityGuard
│   │   ├── services/      # ModelManager (CPU embeddings/NLI/CrossEncoder) & VectorStoreManager
│   │   └── config.py      # Centralized settings and .env loader
│   ├── mwi_dataset-main/  # Enterprise documents, SQLite DB, emails, Slack, and logs
│   ├── scripts/           # Dataset ingestion & ChromaDB build scripts
│   ├── tests/             # Pytest suite (access control, chunking, intent gate, retrieval, security, API)
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── server.py          # FastAPI entry point
└── frontend/
    └── ChatBuddy/         # React 19 + Vite UI with react-pdf & react-markdown
```

---

## Setup & Running Locally

### 1. Environment Variables
Create a `.env` file in the repository root (`/RagQuest/.env`):

```env
NVIDIA_API_KEY=your_nvidia_nim_or_openrouter_api_key
LLM_BASE_URL=https://integrate.api.nvidia.com/v1
LLM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
```

*(Supports NVIDIA NIM `https://integrate.api.nvidia.com/v1` and OpenRouter `https://openrouter.ai/api/v1` for `sk-or-...` keys or `OPENROUTER_API_KEY`.)*

### 2. Backend Setup & Vector Index
```bash
# Install backend dependencies (using uv or pip inside backend/.venv)
uv --project backend sync

# Optional: rebuild persisted ChromaDB index into ./storage/chroma_db
backend/.venv/bin/python backend/scripts/build_vector_db.py

# Start FastAPI server (defaults to http://0.0.0.0:8000)
backend/.venv/bin/python backend/server.py
```

### 3. Frontend Setup
```bash
npm --prefix frontend/ChatBuddy install
npm --prefix frontend/ChatBuddy run dev
```

Open `http://localhost:5173` in your browser.

---

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health status, evaluation date, and role count |
| `GET` | `/api/roles` | List of 34 public MWI job-role profiles (no scopes exposed) |
| `POST` | `/api/classify` | Runs RBAC resolution + `ZeroShotIntentGate` probabilities |
| `POST` | `/api/chat` | Full pipeline: input guard → intent gate → parallel retrieval → Nemotron + output guard |
| `GET` | `/api/sources/{source_id}` | Re-authorizes and returns structured source payload for the interactive viewer |
| `GET` | `/api/sources/{source_id}/file` | Re-authorizes and streams authorized PDF bytes for `react-pdf` |

---

## Tests & Linting

```bash
# Backend unit & integration tests
backend/.venv/bin/pytest backend/tests -v

# Frontend lint & production build
npm --prefix frontend/ChatBuddy run lint
npm --prefix frontend/ChatBuddy run build
```
