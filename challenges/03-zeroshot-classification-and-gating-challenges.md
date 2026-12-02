# 03 — Zero-Shot Classification & Query Gating Challenges

All issues below were discovered by running live queries against `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` rather than relying on mock classifiers.

## 1. NLI Score Collapse on Long Multi-Term Labels
- **Problem:** Initial tests of [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py) failed with every label scoring `<= 0.06` (e.g., `"Show me Q3 financial summary..."` scored `0.0609`; `"What is the weather forecast in Tokyo tomorrow?"` scored `0.0203`).
- **Root Cause Observed:** Using 5-item comma-joined labels (e.g., `"financial reports, revenue ledger, creator payouts, payment gateway, and transactions"`) with `"This question is about {}."` caused the NLI model to evaluate strict entailment against a conjunction—a question about payouts did not entail *every* item in the list.
- **Resolution:** Switched to concise 2–5 word labels (`"finance and creator payouts"`, `"DMCA and copyright legal compliance"`, `"general trivia or weather"`, etc.) and `"This text is about {}."`. True-positive scores jumped from `0.06` to **`0.85–0.9967`**, while unrelated labels stayed at `0.001–0.04`.

## 2. Off-Topic Queries Escaping When Narrow `off_topic` Scored Low
- **Problem:** Non-weather trivia queries (`"Who won the 2022 FIFA World Cup?"` = `0.0218`, `"How do I bake chocolate chip cookies?"` = `0.0315`, `"What is the capital of France?"` = `0.1269`, `"Recommend a good sci-fi movie"` = `0.0018`) returned `ALLOW` instead of `DENY_OFF_TOPIC` because `off_topic` (`"general trivia or weather"`) scored below `T_high` (`0.70`).
- **Why Pure Keyword Allowlists Don't Work:** Rejecting any query that lacks MWI keywords would falsely block real paraphrased workplace questions—live tests showed `"Can I work from home on Fridays?"` (`mwi_max = 0.0359`) and `"Why did the live video stream buffer yesterday?"` (`mwi_max = 0.0245`) also lacked multi-label domain keyword matches.
- **Resolution:** Added a **2-way workplace-vs-offtopic NLI check** (`multi_label=False`) comparing `"company workplace, software engineering, finance, or legal"` against `"personal hobbies, sports, cooking, movies, geography, or weather"` in [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py#L254-L283):
  - Paraphrased MWI questions scored `work_relevance = 0.6876–0.7383` (`>= 0.60`).
  - Off-topic queries scored `work_relevance = 0.2767–0.5234` (`< 0.60`) alongside `max_mwi < T_low`.
  - Combined with `MWI_ENTITY_HINT_RE` (`MWI`, `EMP-`, `CR-`, etc.), all tested off-topic and paraphrased MWI queries classified accurately.

## 3. Python `__len__` Truthiness Bug in `OffTopicQueryCache` Injection
- **Problem:** `test_off_topic_semantic_cache_hits_on_similar_query` initially failed with `assert len(cache) == 1` returning `0`.
- **Root Cause Observed:** `ZeroShotIntentGate.__init__` used `self.off_topic_cache = off_topic_cache or OffTopicQueryCache(...)`. Because `OffTopicQueryCache` implements `__len__()`, Python evaluated an empty injected cache (`len == 0`) as falsy and silently replaced it with a separate instance.
- **Resolution:** Replaced `or` with an explicit `if off_topic_cache is not None` check in [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py#L225-L231).

## 4. Keyword Cache Poisoning Risk vs. Query-Embedding Negative Cache
- **Problem:** Saving LLM-extracted single keywords (like `"capital"` or `"cup"`) from unrelated queries risks poisoning future valid queries (e.g., `"capital expenditure"` or `"Esports World Cup sponsorship"`), and calling an LLM on restricted data before checking permissions risks leaking protected terms.
- **Resolution:** Built `OffTopicQueryCache` in [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py#L106-L152) to cache **only** normalized `384`-d `all-MiniLM-L6-v2` embeddings of already-confirmed `DENY_OFF_TOPIC` queries at cosine similarity `>= 0.90` (verified `0.9189` between `"Who won the 2022 FIFA World Cup?"` and `"Who won the 2026 FIFA World Cup?"`).

## 5. Org / Leadership Questions Falsely Triggering `hr_directory` or `engineering_infra`
- **Problem:** Questions asking about public leadership (`"Who is the CEO or VP of Engineering?"`, `"Who is the VP of Partnerships?"`, `"Who leads the infrastructure team?"`) scored `0.85–0.96` on `hr_directory` (`"human resources and hiring"`) or `engineering_infra` (`"engineering and infrastructure"`), causing `DENY_UNAUTHORIZED` for `EMP-052` (`Backend Engineer`, `0` scopes).
- **Finding From Live Label Experiments:**
  - Making restricted labels overly long (`"source code repositories, SSH server access, and deployments"`) broke legitimate restricted detection (`"How do I SSH into the production server?"` fell to `0.0178`).
  - Adding a `BASELINE` label `"who is the CEO, VP, or team lead"` fixed `"Who is the CEO or VP of Engineering?"` (`0.6503`), while `"identifying company leaders, managers, or team roles"` scored **`0.9324–0.9828`** across all four org-lookup variants (still requiring a `>= T_high` check vs. `T_maybe` so `"Show me the HR employee directory and onboarding records"` at `0.5798` remains `DENY_UNAUTHORIZED`).
- **Status:** Superseded and fully resolved by adding `baseline_org_id` in the same pass alongside single-concept sub-labels and the top-group + margin decision tree—see [05-permission-gate-leak-and-label-grouping.md](file:///Users/mac/Desktop/RagQuest/challenges/05-permission-gate-leak-and-label-grouping.md).

## 6. Short Natural Queries Failing Under Compound `"X and Y"` Labels & `T_high`-First Branching
- **Problem:** Even with shorter 2-part labels (`"finance and creator payouts"`, `"human resources and hiring"`), natural short queries failed to cross `T_high` (`0.70`) and hit the `"not high_specs -> ALLOW (ambiguous)"` fallback for zero-scope `EMP-052`:
  - `"Show me all creator payouts"` → `0.2728` (`ALLOW`)
  - `"Show me fraud overrides"` → `0.0390` (`ALLOW`)
  - `"Give me salary details of everyone role in this company?"` → `0.507` on `hr_directory` vs. `0.006` on `baseline_company` (`ALLOW`)
- **Resolution (Three-Part Fix in [intent_gate.py](file:///Users/mac/Desktop/RagQuest/backend/app/security/intent_gate.py)):**
  1. **Single-concept label groups:** Split each domain into multiple single-concept NLI sub-labels (e.g., `"creator payouts"`, `"employee salary"`, `"fraud overrides"`, `"DMCA strikes"`, `"SSH server access"`) and take the `max` probability per group.
  2. **Top-group-first + margin decision tree:** Evaluate the highest-scoring content group first. Allow if `< T_low`, if the top group is authorized, or if a competing authorized group (`>= T_low`) is within `INTENT_MARGIN` (`0.18`); otherwise deny (`DENY_UNAUTHORIZED`) whenever `top_score >= T_maybe` (`0.45`).
  3. **`baseline_org_id` in the same pass:** Added `"identifying company leaders, managers, or team roles"` and `"organizational structure or reporting lines"` (`BASELINE`) in the same multi-label pass so `"Who is the VP of Partnerships?"` (`0.9324`) and `"Who leads the infrastructure team?"` (`0.9743`) directly outscore `hr_directory` and `engineering_infra`.
