# Conversation 22 — Query-Time Authorization & Intent-Gate Architecture Check

**Date:** 2026-12-02

## User Prompt
> i want to be sure about this architecture 
> so when user write query backend will get the user id
> from that id we will get user role and permission
> and based on that we will put them in a sector
> and another model will determine is query alright and within user permission to get answered

## Architecture Verification & Clarifications
Checked the user's mental model against [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md), [api.js](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/services/api.js), and the Three-Tier Access Control specification:
1. **Role → Employee ID Resolution:** [api.js](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/services/api.js#L19-L25) sends `{ role, question }` (not a client-trusted `emp_id` or scope list). The backend validates `role`, resolves the single fixed `emp_id`, verifies the employee in SQLite `employees`, and loads active `permission_scope` values from `role_permissions` as of `2026-11-25` plus VP identity check (`EMP-001` / `EMP-002`).
2. **Replacing Coarse "Sector" With Exact Authorization Profile:** Warned that grouping by department/title ("sector") is unsafe because permissions vary within the same department (e.g., `EMP-052` in Engineering has `None`, `EMP-022` has `prod-release`, `EMP-002` has `prod-sec-admin`). Instead, the backend builds an exact per-employee `AuthContext` (`emp_id`, `allowed_scopes`, `is_vp`) and uses that to gate which sources/partitions can be queried.
3. **Query Safety & Zero-Shot Intent Gate (`MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`):**
   - Regex input pre-filter checks for prompt injection ("is query alright").
   - DeBERTa zero-shot NLI classifies query intent and rejects clearly unauthorized/off-topic queries early ("within user permission").
   - **Defense-in-depth invariant:** Uncertain or mixed-tier queries (e.g. `BASELINE` + `SCOPE-GATED`) pass through to parallel retrieval, where every retrieval branch (ChromaDB, SQLite, Logs) AND the central `can_access()` gate enforce per-item `BASELINE` / `SCOPE-GATED` / `VP-TIER` rules (`ALL` semantics) before any context reaches the LLM.
- Created [conversation22.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation22.md).
