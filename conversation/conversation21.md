# Conversation 21 — Three-Tier Access Control Spec Confirmation & Dataset Scope Clues

**Date:** 2026-12-02

## User Prompt
> *(Pasted MWI — Three-Tier Content Access Control Model specification: Tier 1 BASELINE, Tier 2 SCOPE-GATED, Tier 3 VP-TIER, Authorization Rules 1–9, Important Implementation Principle)*
> this ?

## Verification & Synthesis
- Confirmed this specification is the **authoritative Three-Tier Access-Control Model**, resolving:
  - **Multiple restrictions (`ALL` semantics):** Rule 5 explicitly states that if multiple restrictions apply to a piece of evidence, **ALL** applicable checks must pass.
  - **Per-item classification & fail-closed rule:** Classify individual evidence items (not whole queries), fail closed on missing/unknown `access_tier`, and report unresolved mappings for manual review rather than inventing them.
- Checked all 30 documents in [documents](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents) for explicit `role_permissions` references:
  - Found in [Information_Security_Onboarding_Guide.pdf](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents/Information_Security_Onboarding_Guide.pdf) (Page 3, Section 5 Firewall Matrix) explicit dataset mappings for log/DB targets: `auth_access.log` (`infra-ssh` / `staging-deploy`), `cloud_acl_audit.json` (`prod-sec-admin`), `moderation_audit.log` (`mod-write`, `fraud-override`), and Finance Payout Approval Console (`payout-approve`, `finance-ledger`).
  - Confirmed that document `Classification` labels (`Internal - Security Standard`, `Internal - Confidential Financial Report`, etc.) do not have an automated scope mapping table inside the dataset, so manual confirmation of the 30-document/email/Slack map is required before indexing them as accessible in ChromaDB.
- Created [conversation21.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation21.md).
