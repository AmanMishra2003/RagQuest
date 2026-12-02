# MWI Company Knowledge Assistant --- Architecture

**Project:** RAG-Quest 2026 · Media Wave Interactive Pvt. Ltd.\
**Target:** 30-hour hackathon MVP\
**Status:** Working architecture baseline for Antigravity

------------------------------------------------------------------------

## 0. Instructions for Antigravity --- Do Not Assume

These rules apply to every implementation task.

1.  **Never assume missing facts.** Inspect the repository, database
    schema, source files, and actual records. If something cannot be
    verified, label it unknown and ask.
2.  Keep statuses separate: `CONFIRMED`, `PROPOSED`, and `UNDECIDED`. Do
    not silently promote a proposal to a confirmed decision.
3.  Do not invent employee records, IDs, permissions, schema fields,
    source metadata, citation IDs, or access policies.
4.  Inspect SQLite using `sqlite_master`, `PRAGMA table_info`, and
    `PRAGMA foreign_key_list` before writing schema-dependent queries.
5.  Access control is security-critical. Unknown or missing access
    metadata must fail closed, never default to public.
6.  The frontend is untrusted. It sends a selected role, not
    permissions. The backend resolves the fixed employee ID and actual
    permissions. Never trust client-supplied employee IDs or permission
    scopes.
7.  Enforce access in every retrieval branch and re-check every
    retrieved item before it reaches the LLM. Filtering only after
    generation is too late.
8.  Do not expose unauthorized content in prompts, API responses, source
    previews, error messages, or debug logs.
9.  Do not add infrastructure, models, dependencies, or architectural
    patterns that are not listed here without explaining the need and
    asking first.
10. Build a working vertical slice before broad implementation. Prefer
    the smallest testable solution over speculative abstractions.
11. Preserve source provenance and citation metadata through parsing,
    chunking, retrieval, and answer generation.
12. Do not remove confirmed guardrails to save time. Report failures and
    propose a change instead.
13. Do not claim something works until it has been implemented and
    tested.
14. If an important requirement is ambiguous, stop at the smallest safe
    boundary, explain the ambiguity, and ask one focused question.

------------------------------------------------------------------------

## 1. Product Goal

Build a company-specific knowledge chatbot for MWI. Users select a
predefined job-role profile and ask questions about information stored
across:

-   Documents: PDF, DOCX, Markdown, TXT.
-   SQLite database.
-   Operational logs.
-   Emails and attachments.
-   Slack messages and channels.

The system retrieves relevant evidence, enforces the selected employee's
actual access, generates grounded answers, and returns verifiable
citations.

### MVP success criteria

-   Role selector works.
-   Each selected role resolves to exactly one fixed employee ID.
-   Backend retrieves that employee's active permissions using the fixed
    evaluation date.
-   BASELINE, SCOPE-GATED, and VP-TIER access is enforced.
-   Documents, emails, and Slack are indexed in ChromaDB.
-   SQLite is queried directly, not embedded wholesale.
-   Logs are searched deterministically, not embedded wholesale.
-   Retrieval branches can run concurrently.
-   Unauthorized evidence never reaches the LLM.
-   Citations are checked against evidence retrieved in the current
    request.
-   Frontend shows answers and authorized source details.

------------------------------------------------------------------------

## 2. Confirmed Decisions

Do not revert these without asking.

  -----------------------------------------------------------------------
  Area                                Decision
  ----------------------------------- -----------------------------------
  Hackathon duration                  30 hours

  Frontend                            React + JavaScript

  Vector database                     ChromaDB

  Role selection                      Job-role selector, not CEO/Employee

  Role mapping                        One fixed employee ID per
                                      selectable role

  Permission assignment               Per individual employee, not
                                      derived from job title

  Access tiers                        BASELINE, SCOPE-GATED, VP-TIER

  Permission evaluation date          `2026-11-25`, not wall-clock time

  VP-TIER identities                  VP Engineering = `EMP-002`; VP
                                      Partnerships = `EMP-001`

  Chat history                        Frontend state only; no separate
                                      history database

  Vector ingestion                    Documents + emails + Slack

  Structured retrieval                SQLite queried directly

  Log retrieval                       Deterministic filtering of original
                                      files

  Retrieval orchestration             Parallel retrieval; no mandatory
                                      source-routing intent classifier

  Query intent & permission gate      `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`
                                      to classify what the user is asking
                                      and check against role permissions
                                      (complements deterministic checks)

  Baseline RAG                        Recursive chunking + dense
                                      retrieval

  Optimizations                       Evaluate parent-child, hybrid
                                      dense + BM25, reranking after
                                      baseline

  Redis                               Stretch goal only

  Prompt injection                    Prompt Guard 2 selected first
                                      choice, subject to availability

  Deterministic guardrails            Four guardrails in Section 10
  -----------------------------------------------------------------------

### Proposed, not confirmed

-   Vite, Tailwind CSS.
-   Python + FastAPI.
-   LangChain `Document` and text splitters.
-   `all-MiniLM-L6-v2` embeddings.
-   Gemini API for answer generation.
-   One ChromaDB collection with `source_type` metadata.
-   Constrained SQL templates.
-   `react-pdf` for PDF viewing.
-   Clear chat history when role changes.
-   Lightweight relevance gate.

Do not silently finalize any proposal that materially affects the
architecture.

------------------------------------------------------------------------

## 3. Dataset Inventory

Repository: `https://github.com/Application-Club-MNNIT/mwi_dataset`

The checked-out dataset is the source of truth. Verify actual paths,
formats, schemas, and records before coding.

### Documents

-   16 PDF, 4 DOCX, 3 MD, 2 TXT.
-   Policies, specifications, postmortems, town halls.
-   PDF citation convention: `[DOC: filename#pX]`.
-   PDFs may contain a page-one `Classification` field,
    e.g. `Internal - All Employees`,
    `Internal - Confidential Financial Report`,
    `Internal - Compliance & Risk`.
-   DOCX files have department information in title lines; equivalent
    classification field not established.
-   Do not fabricate page numbers for formats without a defined page
    convention.

### SQLite

File: `database/mwi_enterprise.db`

Known tables include `employees`, `role_permissions`, `agencies`,
`creators`, `channel_status`, `dmca_strikes`, `projects`,
`transactions`, `payouts`, `fraud_overrides`, and `incidents` (11 tables
total).

Approximately 2,500 transaction rows and 300 payout rows.

Citation: `[SQL: table:primary_key]`.

**Inspect actual columns, primary keys, foreign keys, timestamp formats,
and records.** Do not assume column names based on this document.

### Logs

Six known files:

-   `auth_access.log`
-   `cloud_acl_audit.json`
-   `gifting_events.csv`
-   `moderation_audit.log`
-   `payment_gateway.csv`
-   `rtmp_ingest.log`

Approximately 48,000 lines / 6.2 MB. `auth_access.log` has at least two
line formats.

Citation: `[LOG: filename:line_number]`. Preserve original line numbers.

### Emails

`emails.json` contains approximately 200 structured emails and there are
two text attachments. Known fields include sender, recipients, cc,
subject, body, thread ID, and UTC timestamp.

Citation: `[EMAIL: email_id]`.

Inspect the actual JSON and attachment relationships.

### Slack

`channels.json`, `users.json`, `messages.json`; 7 channels, 3 private
channels (`#trust-and-safety`, `#mod-ops`, `#incident-response`),
approximately 650 messages.

Citation: `[SLACK: message_id]`.

Inspect the actual channel, membership, and message schema. `is_private`
alone must not be assumed to define the complete access policy.

------------------------------------------------------------------------

## 4. Role Selector and Employee Mapping

The CEO/Employee toggle is removed. The frontend selects a job role.
Each role maps to one specific employee, not a union or intersection of
people sharing that title.

The following mapping and scopes were supplied by the user. Verify them
against SQLite before treating them as runtime truth. Runtime
permissions must always be queried from SQLite.

  -----------------------------------------------------------------------------------------
  Job role         Employee ID    Name           Department       Scopes supplied
  ---------------- -------------- -------------- ---------------- -------------------------
  VP of            EMP-002        Meera Krishnan Engineering      `prod-sec-admin`,
  Engineering                                                     `repo-write`,
                                                                  `staging-deploy`

  VP of            EMP-001        Siddharth      Partnerships     `contract-override-vp`,
  Partnerships                    Kapoor                          `creator-crm`,
                                                                  `partner-contract`

  Backend Engineer EMP-052        Aarav Shetty   Engineering      none

  Frontend         EMP-023        Harish Pandey  Engineering      `repo-write`,
  Engineer                                                        `staging-deploy`

  Platform         EMP-012        Divya Sinha    Engineering      `repo-write`,
  Engineer                                                        `staging-deploy`

  QA Engineer      EMP-033        Esha Purohit   Engineering      `repo-write`,
                                                                  `staging-deploy`

  Release Manager  EMP-022        Vikram Mehta   Engineering      `prod-release`,
                                                                  `repo-write`,
                                                                  `staging-deploy`

  Build & Release  EMP-034        Aditi Vaidya   Infrastructure   `staging-deploy`
  Engineer                                                        

  Cloud Network    EMP-004        Akash Saxena   Infrastructure   `infra-ssh`,
  Engineer                                                        `staging-deploy`

  DevOps Engineer  EMP-087        Ananya Rao     Infrastructure   `staging-deploy`

  Junior SRE       EMP-104        Rohan Verma    Infrastructure   `read-only-audit`,
                                                                  `staging-deploy`

  On-Call SRE Lead EMP-015        Kabir Deshmukh Infrastructure   `infra-ssh`,
                                                                  `prod-sec-admin`,
                                                                  `staging-deploy`

  Site Reliability EMP-013        Ishaan Khanna  Infrastructure   `infra-ssh`,
  Engineer                                                        `staging-deploy`

  Systems Engineer EMP-024        Esha Singh     Infrastructure   `infra-ssh`

  Creator          EMP-005        Divya Tiwari   Partnerships     `creator-crm`,
  Onboarding                                                      `partner-contract`
  Specialist                                                      

  Partner Success  EMP-035        Divya Chopra   Partnerships     `creator-crm`,
  Manager                                                         `partner-contract`

  Senior Account   EMP-031        Arjun Sen      Partnerships     `creator-crm`,
  Manager                                                         `partner-contract`

  Content          EMP-006        Tarun Doshi    Trust & Safety   `mod-read`, `mod-write`
  Moderator                                                       

  Moderation Lead  EMP-054        Devika Nair    Trust & Safety   `fraud-override`,
                                                                  `mod-write`

  Policy           EMP-026        Sameer Hegde   Trust & Safety   `mod-read`, `mod-write`
  Enforcement                                                     
  Specialist                                                      

  Trust & Safety   EMP-016        Maya Mukherjee Trust & Safety   `fraud-override`,
  Analyst                                                         `mod-read`, `mod-write`

  Accounts Payable EMP-007        Sahil Pillai   Finance          `finance-ledger`,
  Specialist                                                      `payout-read`

  Finance          EMP-040        Priya Sharma   Finance          `finance-ledger`,
  Operations Lead                                                 `payout-approve`,
                                                                  `payout-read`

  Payroll &        EMP-017        Karthik Shukla Finance          `finance-ledger`,
  Payouts                                                         `payout-read`
  Associate                                                       

  Compliance       EMP-020        Nandini        Legal            `dmca-review`,
  Analyst                         Purohit                         `read-only-audit`

  DMCA Operations  EMP-010        Vivek Bhat     Legal            `dmca-review`,
  Specialist                                                      `read-only-audit`

  Legal Counsel    EMP-050        Amrita Mahajan Legal            `dmca-review`,
                                                                  `read-only-audit`

  Creator          EMP-018        Aditi Mahajan  Communications   `comms-publish`,
  Communications                                                  `pr-inbox`
  Associate                                                       

  PR & Comms       EMP-125        Sneha Kulkarni Communications   `comms-publish`
  Manager                                                         

  Social Media     EMP-028        Ashwin Sethi   Communications   `comms-publish`,
  Specialist                                                      `pr-inbox`

  Product Manager  EMP-039        Shubham Joshi  Product          `analytics-read`,
                                                                  `feature-flags-read`

  UX Designer      EMP-009        Tarun Kulkarni Product          `analytics-read`,
                                                                  `feature-flags-read`

  People           EMP-011        Sahil Kohli    HR               `hr-directory`,
  Operations                                                      `onboarding-admin`
  Partner                                                         

  Technical        EMP-042        Tarun          HR               `hr-directory`,
  Recruiter                       Venkatesh                       `onboarding-admin`
  -----------------------------------------------------------------------------------------

The user reports 21 real permission scopes. Enumerate the authoritative
set from SQLite.

**UNDECIDED:** The frontend may show a curated shortlist of 8--10 roles
or all 34. Do not choose silently.

The frontend sends the selected role. The backend maps it to the
employee ID and fetches the employee row. Do not trust browser-supplied
employee IDs or permissions.

------------------------------------------------------------------------

## 5. Three-Tier Access Control

### BASELINE

Visible to every valid role without a permission-scope check. Examples
may include general employee handbook content and town hall minutes, but
only classify content as baseline when supported by the dataset policy.

### SCOPE-GATED

Visible only when the mapped employee has the required active scope.
Examples include `finance-ledger`, `payout-read`, `dmca-review`,
`fraud-override`, `hr-directory`, `mod-write`, `repo-write`, and
`staging-deploy`.

Permissions are individual employee assignments, not inferred from job
title.

Use the fixed evaluation date `2026-11-25`. Inspect `revoked_at` type
and semantics before writing the final query.

Conceptual SQL only:

``` sql
SELECT <scope_column>
FROM role_permissions
WHERE <employee_id_column> = ?
  AND (revoked_at IS NULL OR revoked_at > ?);
```

Bind the employee ID and fixed evaluation timestamp as parameters.
Replace placeholders only after schema inspection.

### VP-TIER

Accessible only to:

-   VP of Engineering --- `EMP-002`
-   VP of Partnerships --- `EMP-001`

This is an identity/role gate, not a permission scope. Do not invent an
`exec` scope.

### Central access check

``` python
VP_EMPLOYEE_IDS = {"EMP-001", "EMP-002"}

def can_access(item, employee_id, allowed_scopes):
    tier = item.get("access_tier")

    if tier == "BASELINE":
        return True

    if tier == "SCOPE_GATED":
        required_scope = item.get("required_scope")
        return bool(required_scope) and required_scope in allowed_scopes

    if tier == "VP_TIER":
        return employee_id in VP_EMPLOYEE_IDS

    # Missing or unknown tier: fail closed.
    return False
```

If a source item requires multiple scopes, whether it uses ALL or ANY
semantics is undecided. Do not infer it. A single `required_scope` is
sufficient for the initial implementation unless inspection proves
otherwise.

### Access policy decisions still open

-   PDF classification → access tier and scope.
-   DOCX department/title → access tier and scope.
-   Email visibility policy.
-   Slack private-channel membership/access policy.
-   SQLite table-level and record-level access.
-   Log file/event-category access.
-   Per-document overrides.
-   Multiple-scope ALL/ANY semantics.

Do not assume a department automatically grants access to all
departmental content. Unknown/missing metadata must not become public.

------------------------------------------------------------------------

## 6. Ingestion Architecture

Use source-specific loaders. Documents, emails, and Slack become
normalized LangChain `Document` objects and are embedded in ChromaDB.
SQLite and logs use separate retrieval paths.

### Documents

1.  Discover files.
2.  Parse by format.
3.  Preserve filename and page/section provenance.
4.  Extract classification/department signals.
5.  Apply an approved access-policy mapping.
6.  Chunk, embed, and store in ChromaDB.

Suggested parsing: PyMuPDF for PDF, `python-docx` for DOCX, native
Python or LangChain text loaders for MD/TXT. Pick one path per format;
avoid duplicate alternatives without need.

### Emails

1.  Parse actual JSON schema.
2.  Normalize sender, recipients, cc, subject, body, thread ID,
    timestamp, email ID.
3.  Preserve attachment relationships.
4.  Keep small emails whole; split oversized emails.
5.  Preserve email ID in every chunk.
6.  Apply an approved email access policy.
7.  Embed in ChromaDB.

Do not assume recipient fields alone fully define access.

### Slack

1.  Parse messages, users, channels.
2.  Resolve message/channel/user relationships.
3.  Reconstruct thread context where supported.
4.  Use small conversation windows; avoid unrelated message grouping.
5.  Preserve every original message ID represented in a grouped chunk.
6.  Preserve channel ID, privacy flag, timestamps, author, thread
    references.
7.  Apply approved private-channel policy before retrieval.

### SQLite

Do not embed the entire database. Use native `sqlite3` for employee
lookup, permission resolution, structured business queries, and access
enforcement.

Start with constrained, read-only query templates for common query
types. Do not allow unrestricted generated SQL in the MVP.

**Pre-retrieval enforcement:** Check the employee's active permissions
(`allowed_scopes` and VP eligibility) *before* executing any SQL query
template. If the employee lacks permission to access a table or record
category, do not execute queries against it or retrieve records from it
(and skip the SQL branch entirely when no queried tables/records are
authorized).

### Logs

Do not embed all 48,000 lines initially. Use deterministic filtering
over original files by fields actually present: actor, resource, event
type, timestamp, status, keyword. Preserve exact original line numbers.
Support the mixed formats in `auth_access.log` and safely retain
unrecognized lines.

**Pre-retrieval enforcement:** Check the employee's active permissions
*before* scanning or filtering any log file or event category. If the
employee lacks permission to access a log file or log record category, do
not read or retrieve entries from it (and skip the Logs branch entirely
when no log sources are authorized).

------------------------------------------------------------------------

## 7. ChromaDB and Embeddings

**CONFIRMED:** ChromaDB.

**PROPOSED:** one collection for documents, emails, and Slack,
distinguished by `source_type`. This simplifies cross-source semantic
retrieval. Access checks remain independent and must not rely only on
Chroma metadata filtering.

**PROPOSED embedding model:** `sentence-transformers/all-MiniLM-L6-v2`
(384-dimensional embeddings). Verify the loaded model's actual
`max_seq_length`; do not assume it.

Example normalized record:

``` python
Document(
    page_content="Extracted source text...",
    metadata={
        "source_type": "document",
        "source_id": "finance_policy.pdf",
        "access_tier": "SCOPE_GATED",
        "required_scope": "finance-ledger",
        "department": "Finance",
        "citation_tag": "[DOC: finance_policy.pdf#p2]"
    }
)
```

Example only. Chroma metadata must use supported primitive values; avoid
nested dictionaries. For grouped Slack chunks, preserve source IDs using
a supported serialization or separate lookup strategy.

### Initial chunking proposal

  Parameter                          Starting point
  ------------------------------- -----------------
  Chunk target                      180--220 tokens
  Overlap                             30--40 tokens
  Approximate character target                  800
  Approximate character overlap                 120

Character counts are estimates only. Recursive character splitters split
by characters, not tokens. Validate actual token lengths against the
embedding model and preserve page/section metadata.

------------------------------------------------------------------------

## 8. Query-Time Flow

1.  **Receive question + role.**
2.  **Resolve role:** validate against backend mapping; resolve exactly
    one employee ID; verify employee exists in SQLite.
3.  **Resolve permissions:** query active scopes for that employee as of
    `2026-11-25`; build `allowed_scopes`; determine VP eligibility from
    fixed employee IDs.
4.  **Input security:** regex/keyword pre-filter, then Prompt Guard 2.
5.  **Zero-shot query intent & permission gate (`MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`):**
    classify what the user is asking and verify whether the mapped
    employee's active role permissions permit asking that question. Deny
    clearly unauthorized topic intents early without revealing protected
    record existence; forward uncertain or mixed-scope questions to
    parallel retrieval where deterministic per-item access control still
    applies. Combine with the proposed lightweight relevance gate to
    reject clearly unrelated questions. Do not create a mandatory
    `DOCUMENT/SQL/LOGS/MULTI_SOURCE` source-routing classifier.
6.  **Parallel retrieval:**
    -   Vector branch: ChromaDB documents, emails, Slack.
    -   SQL branch: constrained read-only queries, only executed against
        tables/record scopes the employee is authorized to access (skip
        unauthorized DB tables/records without retrieving them).
    -   Logs branch: deterministic filtering, only executed over log
        files/event categories the employee is authorized to access
        (skip unauthorized log files/records without retrieving them).
7.  **Evidence aggregation:** merge, deduplicate without losing
    provenance, re-check access for every item, validate source
    identifiers.
8.  **LLM generation:** send only the question, system instructions, and
    authorized evidence. Prefer one final LLM call, not three separate
    LLM calls for retrieval.
9.  **Output checks:** canary-token check and citation validation.
10. **Return:** answer and authorized source descriptors to frontend.

Every retrieval branch must enforce access. A central post-retrieval
assertion is a second independent check, not a replacement for
branch-level enforcement.

------------------------------------------------------------------------

## 9. Retrieval Optimization Roadmap

Implement in order:

1.  Baseline recursive chunking + dense retrieval.
2.  Evaluate parent-child retrieval.
3.  Evaluate hybrid dense + BM25.
4.  Evaluate cross-encoder reranking.
5.  Redis semantic cache as a stretch goal only.

Measure retrieval quality before adding complexity. If Redis is
implemented, cache keys must account for employee identity or a safe
effective-permission fingerprint so one employee cannot receive another
employee's cached evidence.

------------------------------------------------------------------------

## 10. Security and Guardrails

### Four confirmed deterministic guardrails

1.  **Post-retrieval authorization assertion:** every retrieved item is
    checked against the selected employee's access before it enters the
    LLM context.
2.  **Citation verification:** every citation must match an item
    actually retrieved in the current request and use the source's
    citation convention.
3.  **Canary-token check:** a unique secret token is included in system
    instructions; if it appears in model output, block the response.
    Never reveal it in errors/logs.
4.  **Regex/keyword input pre-filter:** catch obvious prompt-injection
    patterns before model calls. This is a first-pass filter, not a
    complete detector.

### Prompt Guard 2

Selected first choice: `meta-llama/Llama-Prompt-Guard-2-86M` locally
through Hugging Face Transformers, subject to verifying model
availability, access requirements, license/terms, and hardware/runtime
compatibility.

If unavailable, report the issue and ask before selecting a fallback. Do
not silently substitute another classifier.

### Zero-Shot Query Intent & Permission Gate

Selected model: `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`
locally through Hugging Face Transformers, subject to verifying model
availability, license/terms, and hardware/runtime compatibility.

-   **Purpose:** Classify what domain/topic or data category the user
    is asking about and evaluate whether the mapped employee's active
    role permissions (`BASELINE`, `SCOPE-GATED` scopes, or `VP-TIER`)
    permit asking that question before retrieval/generation.
-   **Defense-in-depth boundary:** Because zero-shot NLI classification
    is probabilistic, it serves as an early query-time gate and
    **complements --- never replaces ---** deterministic per-item
    `can_access` checks in every retrieval branch and before LLM context
    construction.
-   **Label mapping & thresholds:** Candidate labels, mapping from
    classified intent to required scopes/tiers, confidence thresholds,
    and handling of mixed/partial-scope questions must be verified
    against the actual dataset before locking behavior.

### Additional requirements

-   Unknown role, employee, tier, or required scope: deny/reject.
-   SQL must be read-only and parameterized.
-   Source-view endpoint rechecks access on every request.
-   Error messages must not reveal protected record existence unless
    policy permits.
-   Do not log secrets or confidential retrieved content.
-   Role switching must not reuse prior-role evidence or context.
    Clearing chat on role switch is proposed, not yet confirmed.
-   Query-time Prompt Guard does not fully solve indirect prompt
    injection inside retrieved documents/emails/Slack. Ingestion-time
    scanning is undecided.
-   Grounded-answer validation with a second model is undecided; do not
    add it to baseline without evaluation and approval.

------------------------------------------------------------------------

## 11. Citations and Source Viewer

  Source     Required citation
  ---------- -------------------------------
  Document   `[DOC: filename#pX]`
  SQLite     `[SQL: table:primary_key]`
  Log        `[LOG: filename:line_number]`
  Email      `[EMAIL: email_id]`
  Slack      `[SLACK: message_id]`

Validate both citation format and membership in the current request's
retrieved evidence. Frontend citations should open a source detail view.
Every source-view request must re-authorize the selected profile.

**PROPOSED:** `react-pdf` for in-app PDF viewing. Do not invent source
URLs, page numbers, or IDs.

------------------------------------------------------------------------

## 12. API Design

Suggested endpoints:

  Method   Endpoint                     Purpose
  -------- ---------------------------- ---------------------------------------------
  GET      `/api/roles`                 Return enabled selector profiles
  POST     `/api/chat`                  Resolve role, authorize, retrieve, generate
  GET      `/api/sources/{source_id}`   Return source after authorization
  GET      `/api/health`                Health check

Example request:

``` json
{
  "role": "Finance Operations Lead",
  "question": "Show me the payout records"
}
```

Example response:

``` json
{
  "answer": "Answer grounded in authorized evidence.",
  "sources": [
    {
      "type": "sql",
      "citation": "[SQL: payouts:PRIMARY_KEY]",
      "source_id": "PRIMARY_KEY"
    }
  ]
}
```

These are illustrative contracts. Confirm actual error formats and
payload details during implementation. Do not accept browser-supplied
permission scopes as authorization claims.

------------------------------------------------------------------------

## 13. Frontend

**CONFIRMED:** React + JavaScript.\
**PROPOSED:** Vite + Tailwind CSS.

Suggested components:

-   `RoleSelector`
-   `SelectedEmployeeProfile`
-   `ChatWindow`
-   `MessageList`
-   `ChatInput`
-   `CitationList`
-   `SourceViewer`
-   `LoadingIndicator`
-   `ErrorMessage`

Frontend state contains selected role, messages, loading/error state,
and currently opened source. No separate chat-history database. Do not
store permissions as trusted frontend state.

When role changes, ensure prior-role messages/evidence are not presented
as if authorized under the new role. Clearing the conversation is
recommended; confirm UX before finalizing.

------------------------------------------------------------------------

## 14. Suggested Project Structure

``` text
mwi-assistant/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── hooks/
│   │   └── App.jsx
│   ├── package.json
│   └── vite.config.js
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   ├── access/
│   │   ├── ingestion/
│   │   ├── retrieval/
│   │   ├── security/
│   │   ├── generation/
│   │   └── services/
│   ├── scripts/
│   │   ├── inspect_database.py
│   │   └── ingest_dataset.py
│   ├── tests/
│   ├── pyproject.toml
│   └── .env.example
├── data/
│   └── mwi_dataset/
├── storage/
│   └── chroma_db/
├── .gitignore
└── README.md
```

Keep the structure lean. Do not create empty abstractions merely to
match this diagram.

------------------------------------------------------------------------

## 15. Dependencies We Plan to Use

These are proposed implementation dependencies, not a requirement to
install every package immediately. Confirm the chosen integration path
and compatible versions before installing. Do not guess or pin arbitrary
versions.

### Backend --- baseline

  Package                      Purpose                       Status
  ---------------------------- ----------------------------- ----------------------
  `fastapi`                    HTTP API                      Proposed
  `uvicorn[standard]`          ASGI server                   Proposed
  `langchain-core`             Common `Document` structure   Proposed
  `langchain-text-splitters`   Recursive chunking            Proposed
  `chromadb`                   Vector database               Confirmed technology
  `sentence-transformers`      Local embedding generation    Proposed
  `pymupdf`                    PDF parsing/page extraction   Proposed
  `python-docx`                DOCX parsing                  Proposed
  `google-genai`               Gemini API client             Proposed

### Backend --- add only if needed

  -------------------------------------------------------------------------
  Package                   Purpose                 Condition
  ------------------------- ----------------------- -----------------------
  `transformers`            Load Prompt Guard 2 &   Required for selected
                            zero-shot intent model  local model routes
                            (`MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`)

  `torch`                   Model inference backend Required by selected
                                                    model/runtime; verify
                                                    platform compatibility

  `langchain-community`     Community               Only if using a loader
                            loaders/integrations    from it

  `langchain-chroma`        LangChain Chroma        Only if using this
                            wrapper                 wrapper

  `langchain-huggingface`   LangChain Hugging Face  Only if chosen
                            integration             integration requires it

  `docx2txt`                Alternative DOCX        Only instead of
                            extraction              `python-docx` path

  `rank-bm25`               BM25 retrieval          Only if hybrid search
                                                    is approved

  `redis`                   Redis client            Stretch goal only

  `pytest`                  Automated tests         Recommended dev
                                                    dependency

  `httpx`                   API tests/HTTP client   If needed
  -------------------------------------------------------------------------

### Frontend --- baseline proposal

  -----------------------------------------------------------------------
  Package                             Purpose
  ----------------------------------- -----------------------------------
  `react`                             UI framework

  `react-dom`                         Browser rendering

  `vite`                              Development server/build

  `tailwindcss`                       Styling

  `@tailwindcss/vite`                 Tailwind + Vite integration, if
                                      using current Tailwind Vite setup

  `lucide-react`                      Icons, optional
  -----------------------------------------------------------------------

### Frontend --- optional

  -----------------------------------------------------------------------
  Package                 Purpose                 Condition
  ----------------------- ----------------------- -----------------------
  `react-pdf`             PDF viewer              If in-app PDF viewing
                                                  is implemented

  `react-markdown`        Render Markdown answers If needed

  `remark-gfm`            Markdown tables/lists   If used with
                                                  `react-markdown`

  `axios`                 HTTP client             Optional; native
                                                  `fetch` is sufficient
                                                  for MVP
  -----------------------------------------------------------------------

### Python standard library --- no installation required

Use `sqlite3`, `json`, `csv`, `re`, `pathlib`, `datetime`, `asyncio`,
and `logging` where appropriate.

### Do not add by default

-   Pinecone or another hosted vector DB.
-   Separate chat-history database.
-   Redis (stretch only).
-   Docker/Kubernetes.
-   Autonomous multi-agent framework.
-   Mandatory query-intent classifier.
-   Multiple LLM calls for each retrieval branch.
-   Second LLM judge for groundedness.
-   BM25/reranking before baseline evaluation.

### Environment variables

Use `.env` locally and commit only `.env.example`.

``` dotenv
GEMINI_API_KEY=
MWI_DB_PATH=../data/mwi_dataset/database/mwi_enterprise.db
CHROMA_PATH=../storage/chroma_db
EVALUATION_DATE=2026-11-25
```

Never commit API keys, model tokens, or secrets. Never put secrets in
frontend variables.

### Example backend setup

Use `uv` if the team adopts it:

``` bash
cd backend
uv init
uv add fastapi "uvicorn[standard]"
uv add langchain-core langchain-text-splitters
uv add chromadb sentence-transformers
uv add pymupdf python-docx
uv add google-genai
```

Transformers/PyTorch dependencies for Prompt Guard and
`MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` should be added after
verifying model access/runtime:

``` bash
uv add transformers torch
```

### Example frontend setup

``` bash
npm create vite@latest frontend -- --template react
cd frontend
npm install
```

Install Tailwind and optional packages using the current official setup
after confirming the chosen versions. Do not guess versions or install
overlapping alternatives.

------------------------------------------------------------------------

## 16. Thirty-Hour Plan

Proposed allocation; adjust based on team size and actual progress.

  --------------------------------------------------------------------------
  Phase                                          Hours Deliverable
  ----------------------- ---------------------------- ---------------------
  Dataset/schema/access                              3 Verified schema, role
  inspection                                           map, source formats

  Ingestion                                          5 Documents, emails,
                                                       Slack in ChromaDB

  Access control                                     4 Role resolver, active
                                                       scopes, three tiers

  Retrieval                                          5 Vector, SQL, log
                                                       branches +
                                                       coordinator

  Security + generation                              4 Input checks, Prompt
                                                       Guard, guardrails,
                                                       LLM

  Frontend                                           5 Role selector, chat,
                                                       citations, source
                                                       view

  Integration + testing                              4 Cross-role tests and
                                                       demo

  **Total**                                     **30** **Demonstrable MVP**
  --------------------------------------------------------------------------

If time is tight, prioritize correct role resolution, access control and
tests, document retrieval, SQL retrieval, email/Slack, logs, citations,
then UI polish. Do not remove confirmed access checks or guardrails to
make room for optional optimizations.

------------------------------------------------------------------------

## 17. Testing Plan

### Access-control tests

-   Every enabled role resolves to exactly one expected employee ID.
-   Unknown role is rejected.
-   Missing employee row is rejected.
-   Permissions are queried per employee, not inferred from title.
-   Revocation behavior is tested against the fixed evaluation date and
    verified timestamp semantics.
-   BASELINE is accessible to all valid profiles.
-   SCOPE-GATED requires its scope.
-   VP-TIER is accessible only to `EMP-001` and `EMP-002`.
-   Unknown/missing tier is denied.
-   Unauthorized evidence never enters the LLM context.
-   Unauthorized SQLite tables/records and log files/records are skipped
    prior to retrieval (never queried or returned for unpermitted roles).
-   Source-view API rechecks authorization.

### Retrieval tests

Test document-only, email-only, Slack-only, SQL-only, log-only,
multi-source, no-evidence, clearly unrelated, and ambiguous queries.

### Security tests

-   Obvious injection caught by regex filter.
-   Prompt Guard tested with benign and malicious prompts.
-   Zero-shot intent & permission gate (`MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`)
    tested with authorized, unauthorized, and mixed-scope questions across
    roles.
-   Canary token never appears in response.
-   Fabricated citation rejected.
-   Citation to an item not retrieved in this request rejected.
-   Unauthorized item blocked even if a retrieval filter returns it.
-   Confidential content absent from errors/debug logs.

### Demo cases

Use actual records and verify permissions before presenting:

-   General handbook question as baseline profile.
-   Repository question as profile with `repo-write`.
-   Finance question as profile with `finance-ledger`.
-   Same finance question as `EMP-052`, supplied as a no-permission
    contrast.
-   DMCA question as profile with `dmca-review`.
-   Fraud question as profile with `fraud-override`.
-   VP-tier question as VP and non-VP.
-   Multi-source question combining document with structured record or
    log.

Do not fabricate expected answers or access outcomes.

------------------------------------------------------------------------

## 18. Open Decisions --- Do Not Resolve Silently

1.  All 34 roles or curated 8--10 role shortlist.
2.  Exact PDF classification → tier/scope mapping.
3.  Per-document overrides.
4.  DOCX department/title access mapping.
5.  Email visibility policy.
6.  Slack private-channel membership/access policy.
7.  SQLite table/record-level policies.
8.  Log file/event-category policies.
9.  Multiple required scopes: ALL or ANY.
10. Relevance gate implementation.
11. Ingestion-time scanning for indirect prompt injection.
12. Grounded-answer validation method.
13. Role-switch chat UX.
14. Gemini quota/outage fallback.
15. Whether retrieval evaluation justifies parent-child, BM25, or
    reranking.
16. Candidate label mapping, confidence thresholds, and early-deny vs.
    partial-retrieval behavior for
    `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`.

------------------------------------------------------------------------

## 19. First Tasks for Antigravity

Do not generate the entire app immediately.

### Task 1 --- Inspect

-   Inspect the checked-out dataset structure and paths.
-   Inspect all SQLite table schemas.
-   Inspect `employees` and `role_permissions` columns, foreign keys,
    and representative rows.
-   Enumerate actual permission scopes.
-   Verify the supplied role-to-employee mapping.
-   Verify permission revocation semantics and timestamp format.
-   Inspect PDF classifications and DOCX title patterns.
-   Inspect email JSON, Slack JSON, and log formats.
-   Report discrepancies between this document and the actual dataset.

### Task 2 --- Report before policy changes

Produce a report separating verified facts, mismatches, missing
information, and policy decisions requiring user approval. Do not infer
access from job title or department.

### Task 3 --- Implement a vertical slice

After inspection:

1.  Role selector API and fixed mapping.
2.  Employee lookup and active permission resolver.
3.  Unit-tested three-tier access function.
4.  Ingest a small approved document sample.
5.  Prove unauthorized chunks are blocked before LLM context
    construction.
6.  Add citation verification.
7.  Expand to remaining source types.

### Task 4 --- Maintain a decision log

For every significant decision record the decision, status, reason,
evidence inspected, and user approval if required. Do not mark a
proposal confirmed without explicit approval.

------------------------------------------------------------------------

## 20. Core Engineering Invariant

This is a permission-aware, multi-source retrieval system --- not merely
a chatbot over company files.

**Only evidence authorized for the selected employee may enter the LLM
context or be returned through the source-view API.**

Build and test this invariant first. Retrieval optimization, caching, UI
polish, and advanced answer validation come after a correct baseline.
