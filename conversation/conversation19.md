# Conversation 19 — Draft 3-Tier Access Policy Map (Documents, Emails, Slack)

**Date:** 2026-12-02

## User Prompt
> yes *(approving drafting the 30-document + email + Slack access-policy table for review)*

## Inspection Notes Used for Policy Drafting
- Verified all 30 documents' Page-1 `Classification`, `Document ID`, `Owner`, and `Approved By` in [documents](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/documents).
- Verified active `role_permissions` in [mwi_enterprise.db](file:///Users/mac/Desktop/RagQuest/backend/mwi_dataset-main/database/mwi_enterprise.db) as of `2026-11-25` (notably: Moderation Lead `EMP-054` has `fraud-override, mod-write` without `mod-read`; `EMP-002` has `prod-sec-admin, repo-write, staging-deploy` without `infra-ssh`; `EMP-052` has `None`).
- Verified Slack `channels.json` memberships (`CH-07 #incident-response` has `is_private=True` with all `60` employees; `CH-04 #trust-and-safety` includes `EMP-052` in `member_user_ids`).
- Verified `emails.json` routing aliases (`all-hands@mwi.in`, `dmca@mwi.in`, `finance-ap@mwi.in`, `pr@mwi.in`, `creators-support@mwi.in`, `eng-release@mwi.in`) and noted `0` emails restricted solely to `EMP-001` & `EMP-002`.

## Output
- Presented the full proposed access-policy table for all **30 documents**, **200 emails (+ 2 attachments)**, and **7 Slack channels** for user confirmation (no code or Chroma index modified yet).
- Created [conversation19.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation19.md).
