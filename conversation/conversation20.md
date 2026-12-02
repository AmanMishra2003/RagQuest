# Conversation 20 — Verification of 34 Role-to-Employee Mappings Against SQLite

**Date:** 2026-12-02

## User Prompt
> *(Pasted 34-role → Employee ID → Name → Department → Active permission scopes table)*
> i think this is the accesspolicies can u check it

## Verification Results (Verified Against `mwi_enterprise.db`)
- Checked all **34** role mappings against `employees` and `role_permissions` (`WHERE revoked_at IS NULL OR revoked_at > '2026-11-25T23:59:59Z'`) in [mwi_enterprise.db](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/database/mwi_enterprise.db):
  - **0 mismatches** across `role`, `emp_id`, `name`, `department`, and active `permission_scope` sets.
  - Verified `employees` table schema (`emp_id`, `name`, `role`, `department`, `email`, `manager_id`, `workstation_ip`) and `34` distinct roles.
  - Verified `9` revoked permission rows in `role_permissions` (`revoked_at` formatted as ISO-8601 UTC `YYYY-MM-DDTHH:MM:SSZ` between `2026-09-01T00:00:00Z` and `2026-11-18T08:15:00Z`), all properly excluded as of `2026-11-25`.
- Clarified that this mapping defines **who each role is and what scopes they hold** (subject/user side), whereas we still need confirmation on the **resource-side policy table** (`access_tier` + `required_scope` for the 30 documents, 200 emails, and 7 Slack channels) and `chromadb` installation approval.
- Created [conversation20.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation20.md).
