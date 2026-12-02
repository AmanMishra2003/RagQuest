# Conversation 4 — Adding `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` to `architecture.md`

**Date:** 2026-12-02

## User Prompt
> add this to architecture we will use this model "MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33" to determine what user is asking and does he has permission to ask this question based on role permission

## Summary of Changes
Updated [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md) to incorporate `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` as a query-time zero-shot intent and role-permission gate while preserving deterministic defense-in-depth:
- **Section 2 (Confirmed Decisions):** Added the zero-shot query intent & permission gate decision and clarified that parallel retrieval still avoids a mandatory source-routing classifier.
- **Section 8 (Query-Time Flow):** Updated Step 5 to classify user intent and check whether the mapped employee's active role permissions allow asking the question before retrieval (denying clearly unauthorized intent early while forwarding uncertain/mixed-scope queries to parallel retrieval with deterministic per-item access enforcement).
- **Section 10 (Security and Guardrails):** Added a *Zero-Shot Query Intent & Permission Gate* subsection specifying that `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` runs locally via Hugging Face Transformers (subject to runtime/license verification) and **complements—never replaces—** deterministic `can_access` checks.
- **Section 15 (Dependencies):** Updated `transformers` / `torch` notes to cover `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`.
- **Section 17 (Testing Plan):** Added security test coverage for authorized, unauthorized, and mixed-scope prompts across roles.
- **Section 18 (Open Decisions):** Added Item 16 for calibrating candidate label mappings, confidence thresholds, and early-deny vs. partial-retrieval behavior.

## Implementations
- Edited [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md).
- Created [conversation4.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation4.md).
