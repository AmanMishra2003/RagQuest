# Conversation 2 — Design Clarifications & Logging Setup

**Date:** 2026-12-02

## User Prompt
- Frontend is a prototype demonstrating backend safety; role switching will use a dropdown selection tab, and each backend request will carry the selected role.
- Dataset is pre-scanned for the hackathon; no need to worry about document scanning for indirect prompt injection.
- Question: *"what do u mean by standerdising metadata value"*
- Decision: Use regex pattern matching for now instead of `Llama-Prompt-Guard-2-86M`.
- Instruction: Record everything discussed and implemented in the `conversation/` folder (`conversation1.md`, `conversation2.md`, etc. — one new file per prompt).

## Summary of Discussion & Decisions
1. **Frontend Role Switching:** Confirmed a simple dropdown/selection tab sends the selected role on each backend request; safety enforcement lives on the backend.
2. **Dataset Trust / Scanning:** Confirmed the hackathon dataset is already scanned, so ingestion-time indirect prompt injection scanning is not required.
3. **Prompt Injection Guard:** Confirmed using regex pattern matching for now instead of `meta-llama/Llama-Prompt-Guard-2-86M`.
4. **Metadata Value Standardization (Clarification):** Explained the mismatch in [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md) between hyphenated tier names in prose (`SCOPE-GATED`, `VP-TIER`) and underscore tier names in the reference `can_access()` Python snippet and example `Document` metadata (`"SCOPE_GATED"`, `"VP_TIER"`). Because `can_access()` fails closed on unknown strings, every layer must use one identical string format.
5. **Conversation Logging Rule:** Established `conversation/conversation<N>.md` per prompt to track discussions, decisions, and implementations.

## Implementations
- Created [conversation1.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation1.md) (retroactively recording Prompt 1).
- Created [conversation2.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation2.md) (recording Prompt 2).
