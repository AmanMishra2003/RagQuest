# RagQuest Implementation Challenges

This folder documents the technical challenges encountered while building the MWI Company Knowledge Assistant (**ChatBuddy**), the root causes observed in code and live model/DB runs, and how each issue was resolved or mitigated.

| File | Scope | Key Challenges Covered |
| :--- | :--- | :--- |
| [01-dataset-and-ingestion-challenges.md](file:///Users/mac/Desktop/RagQuest/challenges/01-dataset-and-ingestion-challenges.md) | Parsing, Chunking & ChromaDB | Dataset inventory mismatches, nested-parentheses PDF header bug, character vs. token budget overflow, Chroma primitive metadata & Slack thread grouping |
| [02-role-access-and-sqlite-challenges.md](file:///Users/mac/Desktop/RagQuest/challenges/02-role-access-and-sqlite-challenges.md) | RBAC & SQLite Resolution | Duplicate job titles across employees, `22` vs `21` permission scopes, `2026-11-25` UTC revocation cutoffs, fail-closed `UNASSIGNED` handling |
| [03-zeroshot-classification-and-gating-challenges.md](file:///Users/mac/Desktop/RagQuest/challenges/03-zeroshot-classification-and-gating-challenges.md) | DeBERTa Zero-Shot Gate & Caching | NLI score collapse on multi-term labels, off-topic trivia escaping (`World Cup`, `cookies`), empty `__len__` cache bug, leadership vs. `hr_directory` false denials, keyword-cache poisoning |
| [04-frontend-backend-and-runtime-challenges.md](file:///Users/mac/Desktop/RagQuest/challenges/04-frontend-backend-and-runtime-challenges.md) | FastAPI, React UI & Environment | Role-switch async race condition, mobile probability-grid overflow, model preload locking, offline sandboxed cache & dependency resolution |
| [05-permission-gate-leak-and-label-grouping.md](file:///Users/mac/Desktop/RagQuest/challenges/05-permission-gate-leak-and-label-grouping.md) | Early Gate Leak & Margin Tree | Compound label under-scoring (`payouts`, `salary`, `fraud`), `T_high`-first leak fix, single-concept `max` pooling, top-group + `INTENT_MARGIN` tree, and `baseline_org_id` |
