# 05 — Early Permission-Gate Leak, Label Grouping & Top-Group Margin Tree

## 1. The Challenge
During UI and backend testing with `Backend Engineer` (`EMP-052`, `0` active scopes), clearly restricted queries bypassed the early DeBERTa permission gate (`ZeroShotIntentGate`) and returned **`ALLOW`**:
- `"Give me salary details of everyone role in this company?"` → `hr_directory = 50.7%`, `baseline_company = 0.6%` → **`ALLOW`**
- `"Show me all creator payouts"` → `finance_payouts = 27.28%` → **`ALLOW`**
- `"Show me fraud overrides"` → `trust_safety_mod = 3.90%` → **`ALLOW`**

Although post-retrieval `can_access()` remains the deterministic hard boundary, the early gate was failing to pre-reject obvious unauthorized short queries.

---

## 2. Root Causes Identified

### A. Compound `"X and Y"` Labels Under-Score Short Natural Queries
DeBERTa (`MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33`) evaluates NLI entailment. When a domain used a compound label like `"human resources and hiring"` or `"finance and creator payouts"`, a short query mentioning only one side (e.g., *salary* without *hiring*, or *payouts* without *finance*) was penalized:
- `"Show me all creator payouts"` scored **`0.2728`** on `"finance and creator payouts"`, vs. **`0.9863`** on `"payouts"`.
- `"Give me salary details of everyone role in this company?"` scored **`0.507`** on `"human resources and hiring"`, vs. **`0.9607`** on `"salary"`.
- `"Show me fraud overrides"` scored **`0.0390`** on `"content moderation and fraud"`, vs. **`0.9944`** on `"fraud"`.

### B. `T_high`-Before-Top-Group Branching Ignored Uncontested Restricted Signals
The previous decision tree checked `if not high_specs: return ALLOW` (`>= 0.70`) *before* checking whether the highest-scoring domain was unauthorized or had any competing authorized signal. As a result, a **`50.7%`** `hr_directory` (`NO SCOPE`) match with only **`0.6%`** on `baseline_company` (`ALLOWED`) was treated as `"ambiguous"` and forwarded as `ALLOW`.

---

## 3. How We Solved It (Three Coordinated Fixes)

### Fix 1 — Single-Concept Sub-Labels Grouped by Domain (`max` Pooling)
Updated `IntentDomainSpec` and `DEFAULT_DOMAIN_SPECS` in [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py#L40-L169) so each domain group lists 2–5 focused single-concept NLI sub-labels, and the group's probability is `max(raw_label_scores[sub] for sub in spec.labels)`:
- `finance_payouts` → `max("creator payouts", "revenue or financial ledger", "financial reports or earnings", "payment gateway")`
- `hr_directory` → `max("employee salary", "employee directory records", "HR onboarding administration", "hiring or recruiting")`
- `trust_safety_mod` → `max("fraud overrides", "content moderation", "anti-fraud enforcement")`
- `engineering_infra` → `max("SSH server access", "deployment releases", "source code repository", "RTMP ingest architecture", "incident postmortem")` *(removed bare `"infrastructure"` so org lookups don't collide)*
- Same single-concept splitting applied across `baseline_company`, `baseline_org_id`, `dmca_legal`, `partnerships_crm`, `product_comms`, `vp_executive`, and `off_topic`.

### Fix 2 — Top-Group-First + Margin Decision Tree
Replaced the `T_high`-first branch in [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py#L345-L398) and added `intent_margin = 0.18` in [config.py](file:///Users/mac/Desktop/RagQuest/backend/app/config.py#L46):

1. Find `(top_group, top_score)` across all content groups (`tier != "OFF_TOPIC"`).
2. If `top_score < T_low (0.35)` → **`ALLOW`** (no strong signal either way; forward to retrieval).
3. If `top_group` is authorized for the employee → **`ALLOW`**.
4. Otherwise compute `best_authorized` among all authorized content groups:
   - If `best_authorized >= T_low (0.35)` **and** `(top_score - best_authorized) < margin (0.18)` → **`ALLOW`** (plausibly mixed-scope or competing legitimate domain; let per-item `can_access()` filter).
5. If `top_score >= T_maybe (0.45)` → **`DENY_UNAUTHORIZED`** (confident restricted signal with no competing authorized signal).
6. Else (`T_low <= top_score < T_maybe`) → **`ALLOW`** (low-confidence signal forwarded to deterministic filtering).

### Fix 3 — `baseline_org_id` Group in the Same Multi-Label Pass
Added `baseline_org_id` (`"identifying company leaders, managers, or team roles"`, `"organizational structure or reporting lines"`, mapped to `BASELINE`) inside the same `multi_label=True` pass so public org-lookup questions compete directly against `hr_directory` and `engineering_infra` for `top_group`.

---

## 4. Verified Before vs. After Results

| Query (`EMP-052`, 0 scopes unless noted) | Before | After (Live DeBERTa) | Decision |
| :--- | :--- | :--- | :--- |
| `"Give me salary details of everyone role in this company?"` | `hr_directory: 0.507` (`ALLOW`) | `hr_directory: 0.9694` (`baseline_org_id: 0.1425`) | **`DENY_UNAUTHORIZED`** |
| `"Show me all creator payouts"` | `finance_payouts: 0.2728` (`ALLOW`) | `finance_payouts: 0.9958` | **`DENY_UNAUTHORIZED`** |
| `"Show me fraud overrides"` | `trust_safety_mod: 0.0390` (`ALLOW`) | `trust_safety_mod: 0.9968` | **`DENY_UNAUTHORIZED`** |
| `"Who is the VP of Partnerships?"` | `hr_directory: 0.8512` (`DENY`) | `baseline_org_id: 0.9324 > hr_directory: 0.9002` | **`ALLOW`** |
| `"Who leads the infrastructure team?"` | `engineering_infra: 0.9627` (`DENY`) | `baseline_org_id: 0.9743 > hr_directory: 0.6177` | **`ALLOW`** |
| `"Can I work from home on Fridays?"` | `mwi_max: 0.0359` | `baseline_company: 0.9512` | **`ALLOW`** |
| `"How does a copyright DMCA strike impact creator payouts and revenue?"` (`EMP-050` Legal) | `ALLOW` | `dmca_legal: 0.9983`, `finance_payouts: 0.9964` | **`ALLOW`** |
| Off-topic (`World Cup`, `cookies`, `capital of France`, `sci-fi movie`) | Fixed via 2-way check | All remain `DENY_OFF_TOPIC` | **`DENY_OFF_TOPIC`** |
| Authorized queries across all 8 restricted roles (`EMP-040`, `EMP-050`, `EMP-016`, `EMP-015`, `EMP-035`, `EMP-011`, `EMP-039`, `EMP-002`) | Mixed | All score `>= 0.96` on their domain | **`ALLOW`** |

Verified end-to-end with `backend/.venv/bin/pytest backend/tests -v` (**48 passed**).
