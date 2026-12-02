# Hierarchical RBAC & Source Policy Tagging — Implementation Overview

**Date:** 2026-12-02  
**Scope:** Hierarchical 3-tier access control, read-vs-action separation, source-specific guards (ChromaDB, Emails, Slack, SQLite, Logs), centralized source policy tagging (`30` documents, `40` email threads / `200` emails + `2` attachments, `7` Slack channels), and full ChromaDB re-ingestion (`0` `UNASSIGNED` chunks).

---

## 1. Core Design: No Job Roles Stored on Chunks

Chunks in ChromaDB **never** store job-role strings (e.g., `"Backend Engineer"`). Instead:
- **At query time** ([role_map.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/role_map.py), [resolver.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/resolver.py)): the backend resolves the selected UI role to **one fixed `emp_id`**, queries active `allowed_scopes` from SQLite `role_permissions` as of `2026-11-25T23:59:59Z`, and computes `is_authorized_vp` (`True` only for `EMP-001` and `EMP-002`).
- **On each chunk** ([schema.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/schema.py), [policy_registry.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/policy_registry.py)): metadata stores the **3-tier policy requirement** (`access_tier`, `required_scope`, `scope_match_mode`, `member_emp_ids` / `participant_emp_ids` / `allowed_emp_ids`, and optional restriction/secret flags).

---

## 2. Hierarchical RBAC & Read-vs-Action Separation

### Implemented in [resolver.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/resolver.py), [policy.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/policy.py), and [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py)

1. **Three-Tier Read Evaluation (`can_read()` / `can_access()`):**
   - **`BASELINE`**: Readable by all valid employees.
   - **`VP-TIER`**: Readable only by verified VPs (`EMP-001`, `EMP-002`).
   - **`SCOPE-GATED`**: Readable if SQLite `allowed_scopes` match `required_scope` (`ANY` or `ALL`), **or** if `is_authorized_vp` is `True` and the item has no explicit restriction (`is_restricted`, `vp_read_allowed=False`, `sensitivity` restriction, or excluded `allowed_emp_ids`).
   - **Fail-Closed Defaults:** `UNASSIGNED`, unknown tiers, missing metadata, invalid `scope_match_mode`, and any secret/credential flag (`contains_secrets`, `contains_credentials`, `SENSITIVITY=CREDENTIALS`) always return `False`.
2. **Operational Action Separation (`can_perform_action()`):**
   - Action scopes (`payout-approve`, `fraud-override`, `prod-release`, `prod-sec-admin`, `repo-write`, `staging-deploy`, `comms-publish`, `onboarding-admin`, `contract-override-vp`) are evaluated **strictly against SQLite `allowed_scopes` with zero VP hierarchy bypass**.
3. **Early Gate Alignment (`ZeroShotIntentGate`):**
   - `IntentDomainSpec.vp_read_allowed` (`True` by default for ordinary `SCOPE-GATED` read domains) allows `EMP-001` and `EMP-002` through the DeBERTa early gate for cross-department read queries while leaving deterministic item/SQL/Slack/log enforcement to `policy.py`.
4. **Source-Specific Policy Guards:**
   - **Emails (`can_access_email()`):** Evaluates attachment restrictions (`attachment_policy`), `allowed_emp_ids`, tier/scope/VP read, and non-restricted `participant_emp_ids`.
   - **Slack (`can_access_slack()`):** Enforces `is_private` + `member_emp_ids` (VPs do not bypass private-channel membership unless `vp_membership_override=True`), plus message/channel tier & scope checks.
   - **SQLite (`can_access_sql_table()`, `filter_sql_row()`):** Independent `SQL_TABLE_POLICIES` govern all 11 tables, keep `role_permissions` restricted (`vp_read_allowed=False`), and redact `employees.workstation_ip` for callers lacking `infra-ssh` / `prod-sec-admin` / `read-only-audit`.
   - **Logs (`can_access_log()`):** Independent read checks blocking credentials and explicitly restricted events.

---

## 3. Source Policy Tagging & ChromaDB Re-Ingestion

Created [policy_registry.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/policy_registry.py) and wired it into [documents_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/documents_loader.py), [emails_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/emails_loader.py), and [slack_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/slack_loader.py):

- **Documents (`30` files):** `6` `BASELINE` (Handbook, Q1/Q2 Town Halls, Community Guidelines, Glossary, Escalation Directory) + `24` `SCOPE-GATED` (`ANY`) mapped by classification and owner/domain scopes.
- **Emails (`40` threads / `200` emails + `2` attachments):** `3` `all-hands@mwi.in` threads (`THR-0002`, `THR-0011`, `THR-0033`) as `BASELINE`; `37` threads + attachments (`dmca_notice_apex_audio_vortex.txt`, `hdfc_fraud_alert_nov17.txt`) as `SCOPE-GATED` (`ANY`) with `participant_emp_ids` resolved from SQLite `employees` and corporate alias responders.
- **Slack (`7` channels / `650` messages):** `CH-01` (`#general`) as `BASELINE`; `CH-02..CH-07` as `SCOPE-GATED` (`ANY`) with `member_emp_ids` populated from `channels.json` → `users.json` (`#mod-ops` and `#trust-and-safety` enforce `is_private=True` membership).

### Re-Ingestion Output (`ingest_dataset.py --reset`)
- **Collection:** `/Users/mac/Desktop/RagQuest/storage/chroma_db` (`mwi_knowledge_base`)
- **Total chunks:** `1,210` (`document`: `415`, `email`: `540`, `slack`: `255`)
- **Access tiers:** `SCOPE-GATED`: `1,045`, `BASELINE`: `165`, **`UNASSIGNED`: `0`**
- **Token budget (`all-MiniLM-L6-v2`):** `max_tokens = 256`, **`over_limit_count = 0`**

---

## 4. Automated Verification

Ran `backend/.venv/bin/pytest backend/tests -v`: **58 passed in 128.55s**:
- [test_access_control.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_access_control.py) (`10 passed`): 34-role resolution, revocations, VP cross-department reads, Lead/IC isolation, `can_perform_action()` separation, explicit restrictions, secret blocking, Slack/email/SQL/log guards.
- [test_intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_intent_gate.py) (`36 passed`): Off-topic cache, zero-scope denials, per-domain allows, mixed-scope forwarding, VP cross-department early gate.
- [test_chunking.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_chunking.py) (`5 passed`): All 30 docs, 200 emails + 2 attachments, 650 Slack messages tagged with valid non-`UNASSIGNED` tiers and `0` token-budget violations.
- [test_vector_store.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_vector_store.py) (`2 passed`): Verified live ChromaDB (`1,210` chunks, `0` `UNASSIGNED`) enforces `Employee_Handbook_2026.pdf`, `Q3_2026_Financial_Summary.pdf`, private `#mod-ops`, and `EM-0070` fraud alert access across roles.
- [test_server_routes.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_server_routes.py) (`5 passed`): FastAPI `/api/health`, `/api/roles`, `/api/classify`, `/api/chat`, unknown role `400`, and CORS checks.
