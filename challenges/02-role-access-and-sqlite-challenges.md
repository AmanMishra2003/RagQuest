# 02 — Role Resolution & SQLite Access Control Challenges

## 1. Duplicate Job Titles Across Different Employees
- **Problem:** Selecting a job role (e.g., `Backend Engineer`) cannot simply query `employees WHERE role = ?` or derive permissions from job titles.
- **Root Cause Observed:** In [mwi_enterprise.db](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/database/mwi_enterprise.db), `60` employees share `34` distinct job titles—for example, `Backend Engineer` appears on both `EMP-003` (Lavanya Pillai) and `EMP-052` (Aarav Shetty), and `EMP-052` intentionally has `0` active scopes as a no-permission test contrast.
- **Resolution:** Enforced a strict 1-to-1 backend `ROLE_TO_PROFILE` map in [role_map.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/role_map.py) (`Backend Engineer → EMP-052`) and required [resolver.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/resolver.py) to verify `emp_id` and `role` in SQLite before querying `role_permissions` by `emp_id`.

## 2. Permission Scope Count Discrepancy (`22` vs. `21`)
- **Problem:** [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md#L361) reported `21` permission scopes, creating risk of missing a scope if hardcoded from docs.
- **Root Cause Observed:** Querying `SELECT DISTINCT permission_scope FROM role_permissions` in SQLite revealed **`22` distinct scopes**, all active for at least one of the `34` mapped employees at `2026-11-25T23:59:59Z`.
- **Resolution:** Scopes are always resolved dynamically from SQLite `role_permissions` rather than hardcoded per employee.

## 3. Fixed-Date Revocation Semantics
- **Problem:** Using wall-clock `NOW()` or ignoring `revoked_at` would misclassify revoked permissions in the historical dataset (`2026-07-01` to `2026-11-25`).
- **Root Cause Observed:** `granted_at` and `revoked_at` are ISO-8601 UTC strings, and three mapped role employees carry revoked rows prior to `2026-11-25`:
  - `EMP-087` (`DevOps Engineer`): `prod-sec-admin` revoked `2026-09-01T00:00:00Z`
  - `EMP-034` (`Build & Release Engineer`): `infra-ssh` revoked `2026-09-23T22:49:56Z`
  - `EMP-024` (`Systems Engineer`): `staging-deploy` revoked `2026-11-01T07:15:38Z`
- **Resolution:** Normalized `evaluation_date` (`2026-11-25`) to `2026-11-25T23:59:59Z` in [resolver.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/resolver.py#L29-L36) and enforced `granted_at <= ? AND (revoked_at IS NULL OR revoked_at > ?)` in read-only SQLite URI mode (`?mode=ro`), covered by time-travel assertions in [test_access_control.py](file:///Users/mac/Desktop/RagQuest/backend/tests/test_access_control.py#L58-L80).

## 4. Fail-Closed Defaults Before Policy Sign-Off
- **Problem:** Vector chunks in ChromaDB had to be ingested and tested before all source-level policies (30 docs, 200 emails, 7 Slack channels) were finalized.
- **Resolution:** Tagged every ingested chunk with `access_tier="UNASSIGNED"` in [schema.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/schema.py#L38) and ensured `can_access()` in [policy.py](file:///Users/mac/Desktop/RagQuest/backend/app/access/policy.py#L28-L62) returns `False` for `UNASSIGNED`, missing tiers, or `SCOPE-GATED` items with empty `required_scope` and `allowed_emp_ids`.
