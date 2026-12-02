"""Parallel retrieval coordinator merging Vector, SQLite, and Log evidence safely."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.access import (
    EmployeeAccessContext,
    can_access_email,
    can_access_log,
    can_access_slack,
    can_access_sql_table,
    can_read,
)
from app.config import settings
from app.retrieval.log_retriever import LogRetriever
from app.retrieval.models import RetrievalResult, RetrievedItem
from app.retrieval.query_analyzer import AnalyzedQuery, QueryAnalyzer
from app.retrieval.sql_retriever import SqlRetriever
from app.retrieval.vector_retriever import VectorRetriever


def verify_item_authorized(item: RetrievedItem, context: EmployeeAccessContext) -> bool:
    """Central post-retrieval authorization assertion across all source types."""
    if item.source_type == "document":
        return can_read(item, context)
    if item.source_type == "email":
        return can_access_email(item, context)
    if item.source_type == "slack":
        return can_access_slack(item, context)
    if item.source_type == "sql":
        table_name = str(item.metadata.get("table_name", ""))
        return can_access_sql_table(table_name, context) and can_read(item, context)
    if item.source_type == "log":
        return can_access_log(item, context)
    return False


class RetrievalCoordinator:
    """Runs Vector, SQLite, and Logs branches concurrently and enforces central access checks."""

    def __init__(
        self,
        *,
        query_analyzer: QueryAnalyzer | None = None,
        vector_retriever: VectorRetriever | None = None,
        sql_retriever: SqlRetriever | None = None,
        log_retriever: LogRetriever | None = None,
    ) -> None:
        self.query_analyzer = query_analyzer or QueryAnalyzer()
        self.vector_retriever = vector_retriever or VectorRetriever()
        self.sql_retriever = sql_retriever or SqlRetriever()
        self.log_retriever = log_retriever or LogRetriever()

    def retrieve(
        self,
        question: str,
        context: EmployeeAccessContext,
        *,
        semantic_candidate_k: int = settings.semantic_candidate_k,
        semantic_final_k: int = settings.semantic_final_k,
        email_limit: int = settings.email_final_k,
        vector_limit: int | None = None,
        sql_limit: int = settings.sql_final_k,
        log_limit: int = settings.log_final_k,
        max_total_items: int = 15,
    ) -> tuple[AnalyzedQuery, RetrievalResult]:
        """Analyze question, run all 3 retrieval branches in parallel, merge, and re-verify."""
        analyzed = self.query_analyzer.analyze(question)

        branch_items: dict[str, list[RetrievedItem]] = {"vector": [], "sql": [], "logs": []}
        errors: dict[str, str] = {}

        with ThreadPoolExecutor(max_workers=2) as pool:
            sql_future = pool.submit(
                self.sql_retriever.retrieve, analyzed, context, limit=sql_limit
            )
            log_future = pool.submit(
                self.log_retriever.retrieve, analyzed, context, limit=log_limit
            )
            # Execute PyTorch/Chroma vector search + reranking on the caller thread
            # concurrently with SQLite and Log threads to avoid small macOS worker stacks.
            try:
                vector_hits = self.vector_retriever.retrieve(
                    analyzed,
                    context,
                    semantic_candidate_k=semantic_candidate_k,
                    semantic_final_k=semantic_final_k,
                    limit=vector_limit,
                )
                email_hits = (
                    self.vector_retriever.retrieve_emails(
                        analyzed,
                        context,
                        candidate_k=semantic_candidate_k,
                        email_limit=email_limit,
                    )
                    if email_limit > 0
                    else []
                )
                seen_vec_ids = {item.item_id for item in vector_hits}
                non_exact_email_count = sum(
                    1
                    for item in vector_hits
                    if item.source_type == "email"
                    and not str(item.metadata.get("retrieval_mode", "")).startswith("exact_id")
                )
                added_emails: list[RetrievedItem] = []
                for item in email_hits:
                    if item.item_id in seen_vec_ids:
                        continue
                    if non_exact_email_count >= email_limit:
                        break
                    seen_vec_ids.add(item.item_id)
                    added_emails.append(item)
                    non_exact_email_count += 1
                branch_items["vector"] = [*vector_hits, *added_emails]
            except Exception as exc:  # pragma: no cover - defensive branch isolation
                errors["vector"] = str(exc)

            for branch, future in (("sql", sql_future), ("logs", log_future)):
                try:
                    branch_items[branch] = future.result()
                except Exception as exc:  # pragma: no cover - defensive branch isolation
                    errors[branch] = str(exc)

        merged: list[RetrievedItem] = []
        seen_ids: set[str] = set()

        # Prioritize exact-ID vector hits so they are never evicted by score caps
        combined = [
            *branch_items["sql"],
            *branch_items["logs"],
            *branch_items["vector"],
        ]
        combined.sort(
            key=lambda item: (
                1 if str(item.metadata.get("retrieval_mode", "")).startswith("exact_id") else 0,
                item.score,
            ),
            reverse=True,
        )

        exact_count = sum(
            1
            for item in branch_items["vector"]
            if str(item.metadata.get("retrieval_mode", "")).startswith("exact_id")
        )
        effective_max = max(max_total_items, exact_count + semantic_final_k + email_limit)

        branch_counts = {"vector": 0, "sql": 0, "logs": 0}
        for item in combined:
            if item.item_id in seen_ids:
                continue
            # Central second-line authorization assertion (never trust upstream branch alone)
            if not verify_item_authorized(item, context):
                continue
            seen_ids.add(item.item_id)
            merged.append(item)
            branch_counts[item.branch] = branch_counts.get(item.branch, 0) + 1
            if len(merged) >= effective_max:
                break

        return analyzed, RetrievalResult(
            items=tuple(merged),
            branch_counts=branch_counts,
            errors=errors,
        )
