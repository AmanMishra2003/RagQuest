"""Integration and security tests for QueryAnalyzer and Parallel Retrieval branches."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.access import resolve_employee_access
from app.config import settings
from app.retrieval import (
    LogRetriever,
    QueryAnalyzer,
    RetrievalCoordinator,
    SqlRetriever,
    VectorRetriever,
    verify_item_authorized,
)
from app.services import EmbeddingManager, ModelManager, VectorStoreManager


@pytest.fixture(scope="module")
def coordinator() -> RetrievalCoordinator:
    model_manager = ModelManager(local_files_only=True)
    embedding_manager = EmbeddingManager(model_manager=model_manager)
    vector_store = VectorStoreManager(embedding_manager=embedding_manager)
    return RetrievalCoordinator(
        query_analyzer=QueryAnalyzer(),
        vector_retriever=VectorRetriever(vector_store=vector_store),
        sql_retriever=SqlRetriever(),
        log_retriever=LogRetriever(),
    )


def test_query_analyzer_extracts_entities_tokens_and_targets() -> None:
    analyzer = QueryAnalyzer()
    analyzed = analyzer.analyze(
        "Why did VortexPlays (CR-512) and NovaTalent (AG-09) trigger PG_ERR_4092 on s3://mwi-staging-webrtc-sdk-01?"
    )
    assert analyzed.entity_ids["creator_ids"] == ("CR-512",)
    assert analyzed.entity_ids["agency_ids"] == ("AG-09",)
    assert "PG_ERR_4092" in analyzed.technical_tokens
    assert "s3://mwi-staging-webrtc-sdk-01" in analyzed.technical_tokens
    assert "VortexPlays" in analyzed.name_candidates
    assert "NovaTalent" in analyzed.name_candidates
    assert "creators" in analyzed.sql_intents
    assert "agencies" in analyzed.sql_intents
    assert "payment_gateway.csv" in analyzed.log_targets
    assert "cloud_acl_audit.json" in analyzed.log_targets


def test_cross_role_isolation_and_sql_column_redaction(
    coordinator: RetrievalCoordinator,
) -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")       # EMP-052 (0 scopes)
    finance_ctx = resolve_employee_access("Finance Operations Lead") # EMP-040
    vp_part_ctx = resolve_employee_access("VP of Partnerships")      # EMP-001
    vp_eng_ctx = resolve_employee_access("VP of Engineering")        # EMP-002
    sre_ctx = resolve_employee_access("On-Call SRE Lead")            # EMP-015

    # 1. Baseline handbook readable by Backend Engineer
    _, base_res = coordinator.retrieve(
        "What are Bengaluru HQ hybrid workplace core days in Employee Handbook?",
        backend_ctx,
    )
    assert base_res.total_count > 0
    assert any(item.source_id == "Employee_Handbook_2026.pdf" for item in base_res.items)

    # 2. Direct coordinator call on Finance query blocks EMP-052 from payouts/financials/logs
    _, denied_fin = coordinator.retrieve(
        "Show me PAY-8801 payout, Q3 financial summary, and PG_ERR_4092 payment gateway logs",
        backend_ctx,
    )
    assert not any(item.source_type == "sql" and "payouts" in item.source_id for item in denied_fin.items)
    assert not any(item.source_id == "Q3_2026_Financial_Summary.pdf" for item in denied_fin.items)
    assert not any(item.branch == "logs" for item in denied_fin.items)

    # 3. Finance Operations Lead & both VPs get Finance SQL + Doc + Log evidence
    for ctx in (finance_ctx, vp_eng_ctx, vp_part_ctx):
        _, fin_res = coordinator.retrieve(
            "Show me PAY-8801 payout, Q3 financial summary, and PG_ERR_4092 payment gateway logs",
            ctx,
        )
        assert fin_res.branch_counts["sql"] >= 1
        assert fin_res.branch_counts["vector"] >= 1
        assert any(item.citation_tag == "[SQL: payouts:PAY-8801]" for item in fin_res.items)
        assert all(verify_item_authorized(item, ctx) for item in fin_res.items)

    # 4. SQL column redaction: employees.workstation_ip hidden from EMP-052 and EMP-001, visible to SRE Lead
    for ctx in (backend_ctx, vp_part_ctx):
        _, emp_res = coordinator.retrieve("Show employee record for EMP-052", ctx)
        emp_sql = [item for item in emp_res.items if item.citation_tag == "[SQL: employees:EMP-052]"]
        assert emp_sql
        assert "workstation_ip=" not in emp_sql[0].content

    _, sre_emp_res = coordinator.retrieve("Show employee record for EMP-052", sre_ctx)
    sre_sql = [item for item in sre_emp_res.items if item.citation_tag == "[SQL: employees:EMP-052]"]
    assert sre_sql and "workstation_ip=10.42.3.65" in sre_sql[0].content


def test_slack_private_channel_and_email_authorization_in_retrieval(
    coordinator: RetrievalCoordinator,
) -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")
    vp_part_ctx = resolve_employee_access("VP of Partnerships")
    mod_ctx = resolve_employee_access("Content Moderator")
    legal_ctx = resolve_employee_access("Legal Counsel")

    # Private Slack #mod-ops (CH-05) accessible to Content Moderator, blocked for EMP-052 and EMP-001
    _, mod_res = coordinator.retrieve(
        "ban-appeal tickets FPS charity cup unbanned false flags",
        mod_ctx,
    )
    assert any(item.metadata.get("channel_id") == "CH-05" for item in mod_res.items)

    for ctx in (backend_ctx, vp_part_ctx):
        _, blocked_res = coordinator.retrieve(
            "ban-appeal tickets FPS charity cup unbanned false flags",
            ctx,
        )
        assert not any(item.metadata.get("channel_id") == "CH-05" for item in blocked_res.items)

    # Exact email lookup (EM-0018 DMCA notice) works for Legal Counsel
    _, dmca_res = coordinator.retrieve("Summarize DMCA notice EM-0018 for CR-512", legal_ctx)
    assert any(item.citation_tag == "[EMAIL: EM-0018]" for item in dmca_res.items)
    assert any(item.source_type == "sql" and "CR-512" in item.content for item in dmca_res.items)


def test_deterministic_logs_across_all_formats_and_secret_guard(
    coordinator: RetrievalCoordinator,
    tmp_path: Path,
) -> None:
    sre_ctx = resolve_employee_access("On-Call SRE Lead")       # EMP-015
    finance_ctx = resolve_employee_access("Finance Operations Lead")
    legal_ctx = resolve_employee_access("Legal Counsel")        # EMP-050 (read-only-audit)

    # auth_access.log: [AUTH] key=value line 1 AND syslog vpn-gw-01 line 3 (dated 2026-07-01)
    _, auth_kv = coordinator.retrieve("Check auth_access logs for EMP-027 GIT_SSH 2026-07-01", sre_ctx)
    assert any(
        item.citation_tag == "[LOG: auth_access.log:1]" and "method=GIT_SSH" in item.content
        for item in auth_kv.items
    )

    _, auth_syslog = coordinator.retrieve("Check auth_access logs for EMP-020 VPN SSO SAML 2026-07-01", sre_ctx)
    assert any(
        item.citation_tag == "[LOG: auth_access.log:3]" and "vpn-gw-01" in item.content
        for item in auth_syslog.items
    )

    # cloud_acl_audit.json (JSONL)
    _, acl_res = coordinator.retrieve(
        "Check cloud ACL logs for 198.51.100.77 on s3://mwi-staging-webrtc-sdk-01",
        sre_ctx,
    )
    acl_logs = [i for i in acl_res.items if i.metadata.get("log_file") == "cloud_acl_audit.json"]
    assert acl_logs and re.match(r"^\[LOG: cloud_acl_audit\.json:\d+\]$", acl_logs[0].citation_tag)

    # payment_gateway.csv (CSV)
    _, pgw_res = coordinator.retrieve("Check payment gateway logs for PG_ERR_4092", finance_ctx)
    assert any(item.metadata.get("log_file") == "payment_gateway.csv" for item in pgw_res.items)

    # moderation_audit.log (mixed [ERROR] pg-audit-guard)
    _, mod_log_res = coordinator.retrieve(
        "Check moderation audit logs for CR-715 SQL_EXEC DELETE pg-audit-guard",
        legal_ctx,
    )
    assert any(item.metadata.get("log_file") == "moderation_audit.log" for item in mod_log_res.items)

    # rtmp_ingest.log ([ERROR] OOM)
    _, rtmp_res = coordinator.retrieve(
        "Check rtmp ingest logs for ingest-bom-03 ERR_DROP_CONN OOM CR-409",
        sre_ctx,
    )
    assert any(item.metadata.get("log_file") == "rtmp_ingest.log" for item in rtmp_res.items)

    # Secret/credential lines are always filtered out
    fake_logs = tmp_path / "logs"
    fake_logs.mkdir()
    (fake_logs / "auth_access.log").write_text(
        "2026-07-01T00:00:00Z [AUTH] emp_id=EMP-015 password=supersecret status=SUCCESS\n"
        "2026-07-01T00:01:00Z [AUTH] emp_id=EMP-015 method=GIT_SSH status=SUCCESS\n",
        encoding="utf-8",
    )
    secret_retriever = LogRetriever(logs_dir=fake_logs)
    analyzed = QueryAnalyzer().analyze("Check auth_access logs for EMP-015")
    hits = secret_retriever.retrieve(analyzed, sre_ctx)
    assert len(hits) == 1
    assert hits[0].citation_tag == "[LOG: auth_access.log:2]"
    assert "supersecret" not in hits[0].content


def test_multisource_investigation_query_combines_all_branches(
    coordinator: RetrievalCoordinator,
) -> None:
    vp_eng_ctx = resolve_employee_access("VP of Engineering")
    _, res = coordinator.retrieve(
        "Investigate INC-2026-019 staging S3 bucket s3://mwi-staging-webrtc-sdk-01 exposure by 198.51.100.77",
        vp_eng_ctx,
    )
    assert res.branch_counts["vector"] >= 1
    assert 1 <= res.branch_counts["sql"] <= 3
    assert 1 <= res.branch_counts["logs"] <= 3
    semantic_email_items = [
        item
        for item in res.items
        if item.source_type == "email"
        and not str(item.metadata.get("retrieval_mode", "")).startswith("exact_id")
    ]
    assert 1 <= len(semantic_email_items) <= 3
    assert len(res.items) <= 15
    assert "Merged Retrieval Evidence" in res.format_merged_summary()

    # Broad multi-table / multi-log query is strictly capped at top 3 SQL and top 3 Logs
    _, broad_res = coordinator.retrieve(
        "Show payouts, transactions, creators, agencies, payment gateway, gifting events, and rtmp ingest logs for SUPER_CROWN",
        vp_eng_ctx,
    )
    assert broad_res.branch_counts["sql"] <= 3
    assert broad_res.branch_counts["logs"] <= 3


def test_semantic_reranker_pipeline_auth_before_rerank_and_top5_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert settings.semantic_candidate_k == 20
    assert settings.semantic_final_k == 3
    assert settings.email_final_k == 3
    assert settings.log_final_k == 3
    assert settings.sql_final_k == 3
    assert settings.exact_final_k == 3

    backend_ctx = resolve_employee_access("Backend Engineer")  # BASELINE only

    # 20 semantic candidates: 12 BASELINE (authorized) + 8 SCOPE-GATED (unauthorized)
    semantic_hits = []
    for i in range(20):
        is_baseline = i < 12
        semantic_hits.append(
            {
                "chunk_id": f"doc::chunk_{i}",
                "content": f"Semantic candidate content {i}",
                "metadata": {
                    "source_type": "document",
                    "source_id": f"doc_{i}.pdf",
                    "chunk_id": f"doc::chunk_{i}",
                    "citation_tag": f"[DOC: doc_{i}.pdf#p1]",
                    "access_tier": "BASELINE" if is_baseline else "SCOPE-GATED",
                    "required_scope": "" if is_baseline else "finance-ledger",
                },
                "distance": 0.1 + i * 0.01,
                "score": round(0.9 - i * 0.01, 6),
            }
        )

    # Exact-ID hits: 2 distinct chunks + 1 duplicate of doc::chunk_11
    exact_hits = [
        {
            "chunk_id": "exact::EM-0005",
            "content": "Exact email EM-0005 content",
            "metadata": {
                "source_type": "email",
                "source_id": "EM-0005",
                "email_id": "EM-0005",
                "chunk_id": "exact::EM-0005",
                "citation_tag": "[EMAIL: EM-0005]",
                "access_tier": "BASELINE",
            },
            "distance": 0.05,
            "score": 0.95,
        },
        {
            "chunk_id": "exact::EM-0006",
            "content": "Exact email EM-0006 content",
            "metadata": {
                "source_type": "email",
                "source_id": "EM-0006",
                "email_id": "EM-0006",
                "chunk_id": "exact::EM-0006",
                "citation_tag": "[EMAIL: EM-0006]",
                "access_tier": "BASELINE",
            },
            "distance": 0.05,
            "score": 0.95,
        },
        dict(semantic_hits[11]),  # duplicate of highest-reranked semantic item below
    ]

    queried_n: list[int] = []

    class StubVectorStore:
        class _Embed:
            model_manager = None

        embedding_manager = _Embed()

        def query(self, query_text: str, *, n_results: int = 10, where=None):
            queried_n.append(n_results)
            return list(semantic_hits[:n_results])

        def get_collection(self):
            class _Col:
                def count(self) -> int:
                    return 20

            return _Col()

    reranker_inputs: list[tuple[str, str]] = []

    class StubCrossEncoder:
        def predict(self, pairs):
            reranker_inputs.extend(pairs)
            # Reverse order so higher index among authorized BASELINE items wins reranking
            return [float(idx) for idx in range(len(pairs))]

    class StubModelManager:
        def get_cross_encoder(self):
            return StubCrossEncoder()

    retriever = VectorRetriever(
        vector_store=StubVectorStore(),  # type: ignore[arg-type]
        model_manager=StubModelManager(),  # type: ignore[arg-type]
    )
    monkeypatch.setattr(retriever, "_collect_exact_matches", lambda analyzed: list(exact_hits))

    analyzed = QueryAnalyzer().analyze("Check EM-0005 handbook policy")
    results = retriever.retrieve(analyzed, backend_ctx)

    # 1. ChromaDB requested 20 candidates
    assert queried_n == [20]
    # 2. Only the 12 authorized BASELINE items entered reranker (8 unauthorized excluded BEFORE rerank);
    #    exact-ID hits did NOT enter reranker
    assert len(reranker_inputs) == 12
    assert all("Exact email" not in doc_txt for _, doc_txt in reranker_inputs)

    # 3. Top 3 semantic candidates retained (indices 11, 10, 9 in descending rerank order) + 2 distinct exact-IDs
    #    (doc::chunk_11 deduplicated cleanly across exact & semantic -> 5 total items: 3 + 3 - 1)
    assert len(results) == 5
    exact_results = [r for r in results if r.source_id in {"EM-0005", "EM-0006"}]
    assert len(exact_results) == 2
    assert all(r.reranker_score is None for r in exact_results)

    semantic_only = [r for r in results if r.metadata.get("retrieval_mode") == "semantic_reranked"]
    assert len(semantic_only) == 2  # chunk_11 merged with exact, leaving chunks 10, 9
    assert [r.source_id for r in semantic_only] == ["doc_10.pdf", "doc_9.pdf"]

    # 4. Separate cosine_similarity and reranker_score preserved
    for item in semantic_only:
        assert item.cosine_similarity is not None
        assert item.reranker_score is not None
        assert item.metadata["cosine_similarity"] == item.cosine_similarity
        assert item.metadata["reranker_score"] == item.reranker_score

    # 5. Even if an explicit limit=3 is passed, exact-ID results are not discarded below exact count
    capped = retriever.retrieve(analyzed, backend_ctx, limit=3)
    assert all(eid in {r.source_id for r in capped} for eid in ("EM-0005", "EM-0006"))


def test_semantic_reranker_handles_fewer_than_5_and_live_cross_encoder() -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")  # only BASELINE items authorized
    model_manager = ModelManager(local_files_only=True)
    vector_store = VectorStoreManager(
        embedding_manager=EmbeddingManager(model_manager=model_manager)
    )
    retriever = VectorRetriever(vector_store=vector_store, model_manager=model_manager)

    # Fewer than 3 authorized candidates when requesting semantic_candidate_k=2
    analyzed = QueryAnalyzer().analyze("Bengaluru HQ hybrid workplace core days")
    small_res = retriever.retrieve(
        analyzed,
        backend_ctx,
        semantic_candidate_k=2,
        semantic_final_k=3,
    )
    assert 1 <= len(small_res) <= 2
    for item in small_res:
        assert item.cosine_similarity is not None
        assert item.reranker_score is not None

    # Full 20 -> top 3 live cross-encoder reranking
    full_res = retriever.retrieve(analyzed, backend_ctx)
    semantic_res = [
        item for item in full_res if "semantic_reranked" in str(item.metadata.get("retrieval_mode"))
    ]
    assert len(semantic_res) <= 3
    scores = [float(item.reranker_score) for item in semantic_res if item.reranker_score is not None]
    assert scores == sorted(scores, reverse=True)
    assert any(item.source_id == "Employee_Handbook_2026.pdf" for item in full_res)
