# Conversation 3 — Hyphen Tier Standardization & Partial-Scope Queries

**Date:** 2026-12-02

## User Prompt
- Use hyphen for standardization.
- Question: *"what if use want multiple information and user have only particular information scope"*

## Summary of Discussion & Decisions
1. **Access-Tier String Standardization:** Confirmed hyphenated values everywhere: `"BASELINE"`, `"SCOPE-GATED"`, `"VP-TIER"` (updating code/metadata to match prose rather than underscores).
2. **Handling Multi-Information Requests with Partial Scopes:**
   - **Across multiple items (partial retrieval):** Each retrieved item is checked independently by `can_access()`. Authorized items enter the LLM context and are answered with citations; unauthorized items are stripped *before* reaching the LLM. The assistant answers only the authorized portion and states it lacks accessible information for the rest, without leaking that restricted records exist. If zero items are authorized, no restricted evidence reaches the LLM and a safe insufficient-evidence/no-access response is returned.
   - **Within a single item requiring multiple scopes:** Per [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md#L433-L436) and Section 18 Item 9, `ALL` vs. `ANY` semantics is currently `UNDECIDED` (needs dataset inspection and explicit confirmation; `ALL` is the stricter fail-closed option if a single item carries multiple scopes).

## Implementations
- Created [conversation3.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation3.md).
- No application code modified yet.
