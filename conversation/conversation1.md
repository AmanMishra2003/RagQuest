# Conversation 1 — `architecture.md` Analysis

**Date:** 2026-12-02

## User Prompt
> can you analyse architecture.md do not implement anything just analyse it and give me key take aways

## Summary of Discussion
- Analyzed [architecture.md](file:///Users/mac/Desktop/RagQuest/architecture.md) without modifying code or implementing anything.
- Identified the core engineering invariant (Section 20): **only evidence authorized for the selected employee may enter the LLM context or be returned through the source-view API**.
- Highlighted the main architectural pillars:
  1. **Fail-closed, backend-enforced 3-tier access control** (`BASELINE`, `SCOPE-GATED`, `VP-TIER`) resolved per fixed employee ID against SQLite as of `2026-11-25`.
  2. **Source-appropriate retrieval**: ChromaDB for documents, emails, and Slack; direct read-only parameterized SQLite queries; deterministic line-preserving filtering for logs; parallel execution without a mandatory intent classifier.
  3. **Four confirmed deterministic guardrails**: post-retrieval authorization assertion, citation verification against current-request retrieved evidence, canary-token check, and regex/keyword input pre-filter (plus Prompt Guard 2 as proposed first choice).
  4. **Strict governance** separating `CONFIRMED`, `PROPOSED`, and `UNDECIDED` items, plus an inspect-first vertical-slice workflow.
  5. **Open risks/gaps**: 15 unresolved policy/UX decisions (especially source-to-tier/scope mappings), indirect prompt injection scanning status, Prompt Guard 2 availability, and hyphen vs. underscore naming inconsistency in tier metadata.

## Implementations
- None (analysis only, as requested).
