# Role Classification & Role Access Control — Implementation & Reasoning

**Date:** 2026-12-02  
**Scope:** Backend role-to-employee resolution, SQLite active-permission lookup (`2026-11-25`), three-tier `can_access()` policy engine, DeBERTa zero-shot intent & permission gate, PDF classification parsing fix, and automated verification tests.

---

## 1. Goal & Core Architectural Invariants

Before connecting FastAPI endpoints or multi-source retrieval branches, the backend must enforce the security boundaries defined in [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md):

1. **Zero-trust frontend:** The UI ([roles.js](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/data/roles.js), [api.js](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/services/api.js)) sends only a job-role name—never employee IDs or permission scopes.
2. **One fixed employee per role, queried in SQLite:** Because multiple employees share titles (e.g., `Backend Engineer` maps to both `EMP-003` and `EMP-052`), permissions are never inferred from job titles. Each role resolves to one fixed `emp_id`, and active scopes are queried from [mwi_enterprise.db](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/database/mwi_enterprise.db) as of `2026-11-25`.
3. **Three-tier fail-closed access control:** `BASELINE`, `SCOPE-GATED`, and `VP-TIER` (`EMP-001`, `EMP-002` only). Missing, unknown, or `UNASSIGNED` metadata always returns `False`.
4. **Defense-in-depth early classification gate:** `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` screens out clearly off-topic or strictly unauthorized single-domain queries before retrieval, while forwarding authorized, mixed-scope, and ambiguous queries to retrieval where deterministic `can_access()` remains the hard boundary.

---

## 2. Dataset & Schema Inspection Findings

Inspecting [mwi_enterprise.db](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/database/mwi_enterprise.db) and the ingested documents before writing access code surfaced four critical facts:

- **Employee & role alignment:** `employees` contains `60` rows across `34` distinct `role` values. All `34` `(role, employeeId, name, department)` entries in [roles.js](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/data/roles.js) match `employees` with `0` mismatches.
- **Permission scope count:** `role_permissions` (`120` rows) contains **`22` distinct `permission_scope` values** (not `21` as noted in `architecture.md`), and all `22` are active across the `34` mapped employees at `2026-11-25T23:59:59Z`.
- **Timestamp & revocation semantics:** `granted_at` and `revoked_at` use ISO-8601 UTC strings (`YYYY-MM-DDTHH:MM:SSZ`). Three mapped roles carry revoked permissions that must be excluded at `2026-11-25T23:59:59Z`:
  - `EMP-087` (`DevOps Engineer`): `prod-sec-admin` revoked `2026-09-01T00:00:00Z` (retains `staging-deploy`)
  - `EMP-034` (`Build & Release Engineer`): `infra-ssh` revoked `2026-09-23T22:49:56Z` (retains `staging-deploy`)
  - `EMP-024` (`Systems Engineer`): `staging-deploy` revoked `2026-11-01T07:15:38Z` (retains `infra-ssh`)
- **PDF classification extraction bug:** [Information_Security_Onboarding_Guide.pdf](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents/Information_Security_Onboarding_Guide.pdf) has nested parentheses in its page-1 header (`MWI Pvt. Ltd. | SEC-ONB-014 (v2.3 (Nov 2026 Addendum))`), which caused `([^)]+)` in [documents_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/documents_loader.py) to capture `')'` as `classification` instead of `'Internal - Engineering & IT Security'`.

---

## 3. Implemented File Structure

```text
backend/
├── pyproject.toml
├── requirements.txt
├── app/
│   ├── config.py
│   ├── access/
│   │   ├── __init__.py
│   │   ├── role_map.py
│   │   ├── resolver.py
│   │   └── policy.py
│   ├── security/
│   │   ├── __init__.py
│   │   └── intent_gate.py
│   ├── services/
│   │   └── model_manager.py
│   └── ingestion/
│       └── documents_loader.py
└── tests/
    ├── test_access_control.py
    └── test_intent_gate.py
```

---

## 4. Module-by-Module Implementation Details

### A. Role Map & SQLite Permission Resolver (`app/access/`)

- **[role_map.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/role_map.py)**
  - Defines `VP_EMPLOYEE_IDS = frozenset({"EMP-001", "EMP-002"})`, `UnknownRoleError`, and `RoleProfile` for all `34` roles (`ROLE_PROFILES`, `ROLE_TO_PROFILE`).
  - `get_role_profile(role)` validates the requested role name and rejects unknown/empty values.
  - `list_public_roles()` returns `{role, employeeId, name, department}` for `GET /api/roles` without exposing scopes.

- **[resolver.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/resolver.py)**
  - Defines `EmployeeAccessContext` (`emp_id`, `name`, `role`, `department`, `email`, `allowed_scopes`, `is_vp`, `evaluation_date`).
  - `resolve_employee_access(role, db_path, evaluation_date)`:
    1. Maps `role → emp_id` via `get_role_profile(role)`.
    2. Opens SQLite in strict read-only URI mode (`file:<path>?mode=ro`).
    3. Verifies the employee exists in `employees` and `row["role"] == profile.role` (raises `EmployeeResolutionError` otherwise).
    4. Queries active scopes using `_normalize_eval_cutoff(evaluation_date)` (`2026-11-25T23:59:59Z`):
       ```sql
       SELECT permission_scope
       FROM role_permissions
       WHERE emp_id = ?
         AND granted_at <= ?
         AND (revoked_at IS NULL OR revoked_at > ?)
       ```

- **[policy.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/policy.py)** & **[access/\_\_init\_\_.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/__init__.py)**
  - `can_access(item, context)` accepts LangChain `Document` objects, Chroma hit dicts (`{"metadata": {...}}`), or flat metadata dicts:
    - `BASELINE` → `True`
    - `VP-TIER` → `context.is_vp and context.emp_id in VP_EMPLOYEE_IDS`
    - `SCOPE-GATED` → verifies `required_scope` (supports `ALL`/`ANY` via `scope_match_mode`) against `context.allowed_scopes` and optional `allowed_emp_ids` CSV against `context.emp_id`; fails closed (`False`) if both are empty.
    - `UNASSIGNED`, missing, or unrecognized tier → `False`.
  - `filter_authorized_items(items, context)` filters sequences using `can_access()` before LLM context construction or source-view responses.

### B. Zero-Shot Query Intent & Permission Gate (`app/security/` & `app/services/`)

- **[config.py](file:///Users/mac/Desktop/RagQuest/backend/app/config.py)**
  - Added `intent_model_name` (`MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`) and calibrated threshold defaults:
    - `intent_t_low = 0.35` (relevance floor)
    - `intent_t_maybe = 0.45` (mixed-scope protection line)
    - `intent_t_high = 0.70` (confident intent / early-refusal line)

- **[model_manager.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/model_manager.py)**
  - Added thread-safe, cached `get_zero_shot_classifier()` loading `AutoTokenizer` + `AutoModelForSequenceClassification` + Hugging Face `zero-shot-classification` pipeline on CPU (`device=-1` by default) with `local_files_only` support.
  - Downloaded and verified `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` in the local Hugging Face cache.

- **[intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py)** & **[security/\_\_init\_\_.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/__init__.py)**
  - Defines `DEFAULT_DOMAIN_SPECS` (9 MWI domain labels mapped to `BASELINE`, `SCOPE-GATED` scopes, or `VP-TIER`, plus 1 `OFF_TOPIC` label).
  - **Calibration finding:** Long comma-joined multi-term labels paired with `"This question is about {}."` caused NLI score collapse (`<= 0.06`) because DeBERTa treated 5-item lists as conjunctions. Switching to concise domain labels (`"finance and creator payouts"`, `"DMCA and copyright legal compliance"`, `"company handbook and workplace policy"`, `"general trivia or weather"`, etc.) with `"This text is about {}."` raised true positives to `0.85–0.9967` while keeping unrelated labels at `0.001–0.04`.
  - **4-Case Evaluation (`ZeroShotIntentGate.evaluate`):**
    1. Empty query or (`max_mwi < T_low` and `off_topic >= T_high` without MWI entity IDs like `EMP-`, `CR-`, `INC-`, `MWI`) → `DENY_OFF_TOPIC` (`allow_retrieval=False`).
    2. Ambiguous / low confidence (no MWI domain `>= T_high`) → `ALLOW` (`allow_retrieval=True`; deterministic `can_access()` enforces safety).
    3. Any plausibly involved MWI domain (`>= T_maybe`) is authorized for `context` → `ALLOW` (handles both single-domain authorized and mixed-scope queries).
    4. At least one MWI domain `>= T_high` and zero authorized MWI domains `>= T_maybe` → `DENY_UNAUTHORIZED` (`allow_retrieval=False`) without leaking protected record existence.

### C. Ingestion Header Fix & Dependencies

- **[documents_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/documents_loader.py#L60-L71)**: Updated top-header regex to `r"^MWI Pvt\. Ltd\.\s*\|\s*(\S+)\s*\((.+)\)\s*(.*)$"` with non-empty classification guard so nested version parentheses fall back cleanly to the `Classification` metadata table row.
- **[pyproject.toml](file:///Users/mac/Desktop/RagQuest/backend/pyproject.toml)** & **[requirements.txt](file:///Users/mac/Desktop/RagQuest/backend/requirements.txt)**: Added `transformers>=4.40.0` and `torch>=2.0.0`.

---

## 5. Verification Outputs

Ran `backend/.venv/bin/pytest backend/tests -v`: **18 passed** in `12.60s`:

- **[test_access_control.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_access_control.py)** (`5 passed`):
  - All 34 roles resolve cleanly in SQLite without exposing scopes.
  - Unknown roles and missing SQLite employee rows fail closed.
  - Per-employee scopes (`EMP-052` = `∅`) and `2026-11-25` revocations (`EMP-087`, `EMP-034`, `EMP-024`) behave accurately (including pre-revocation check at `2026-08-15`).
  - `can_access()` and `filter_authorized_items()` enforce `BASELINE`, `SCOPE-GATED`, `VP-TIER`, participant lists, and fail-closed `UNASSIGNED`/missing metadata.
  - [Information_Security_Onboarding_Guide.pdf](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents/Information_Security_Onboarding_Guide.pdf) extracts `classification = "Internal - Engineering & IT Security"`.
- **[test_intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_intent_gate.py)** (`6 passed`, live `deberta-v3-xsmall-zeroshot-v1.1-all-33`):
  - Weather query → `DENY_OFF_TOPIC`
  - Finance payouts query as `EMP-052` → `DENY_UNAUTHORIZED`
  - Finance payouts query as `EMP-040` → `ALLOW`
  - Handbook leave/remote-work query as `EMP-052` → `ALLOW`
  - Mixed DMCA + payouts query as `EMP-050` → `ALLOW`
  - `CR-112` entity query as `EMP-052` → not blocked as `DENY_OFF_TOPIC`
- **[test_chunking.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_chunking.py)** (`5 passed`) & **[test_vector_store.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_vector_store.py)** (`2 passed`).

---

## 6. Next Implementation Stages

1. **Source Policy Tagging & ChromaDB Re-Ingestion (Phase 2):** Confirm and apply `(access_tier, required_scope, allowed_emp_ids)` policies for the `30` documents, `200` emails + `2` attachments, `7` Slack channels, `11` SQLite tables, and `6` log files, then re-run `ingest_dataset.py --reset` so `0` chunks remain `UNASSIGNED`.
2. **Parallel Retrieval & FastAPI Endpoints:** Build Vector, SQLite, and deterministic Log retrieval branches with pre-retrieval permission checks, Prompt Guard 2 + regex pre-filter, Gemini generation + canary/citation verification, and `/api/roles`, `/api/chat`, `/api/sources/{source_id}`, `/api/health`.
