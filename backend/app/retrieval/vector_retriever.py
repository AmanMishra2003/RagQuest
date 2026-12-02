"""Vector retrieval branch: authorized semantic reranking + separate exact-ID lookup."""

from __future__ import annotations

import math
from typing import Any

from app.access import EmployeeAccessContext, can_access_email, can_access_slack, can_read
from app.config import settings
from app.retrieval.models import RetrievedItem
from app.retrieval.query_analyzer import AnalyzedQuery
from app.services.model_manager import ModelManager
from app.services.vector_store import VectorStoreManager

VALID_VECTOR_SOURCE_TYPES = frozenset({"document", "email", "slack"})


def _is_valid_hit(hit: dict[str, Any]) -> bool:
    """Validate structural integrity of a ChromaDB hit before authorization/reranking."""
    chunk_id = hit.get("chunk_id")
    content = hit.get("content")
    meta = hit.get("metadata")
    if not isinstance(chunk_id, str) or not chunk_id.strip():
        return False
    if not isinstance(content, str) or not content.strip():
        return False
    if not isinstance(meta, dict):
        return False
    return meta.get("source_type") in VALID_VECTOR_SOURCE_TYPES


def _is_hit_authorized(hit: dict[str, Any], context: EmployeeAccessContext) -> bool:
    """Enforce source-specific read authorization on a validated ChromaDB hit."""
    if not _is_valid_hit(hit):
        return False
    meta = hit["metadata"]
    source_type = meta.get("source_type")
    if source_type == "email":
        return can_access_email(hit, context)
    if source_type == "slack":
        return can_access_slack(hit, context)
    if source_type == "document":
        return can_read(hit, context)
    return False


def _sigmoid(logit: float) -> float:
    clamped = max(-20.0, min(20.0, logit))
    return round(1.0 / (1.0 + math.exp(-clamped)), 6)


class VectorRetriever:
    """Retrieves top-K cross-encoder reranked semantic chunks + separate exact-ID hits."""

    def __init__(
        self,
        vector_store: VectorStoreManager | None = None,
        model_manager: ModelManager | None = None,
    ) -> None:
        self.vector_store = vector_store or VectorStoreManager()
        self.model_manager = model_manager or self.vector_store.embedding_manager.model_manager

    def retrieve(
        self,
        analyzed: AnalyzedQuery,
        context: EmployeeAccessContext,
        *,
        semantic_candidate_k: int = settings.semantic_candidate_k,
        semantic_final_k: int = settings.semantic_final_k,
        limit: int | None = None,
    ) -> list[RetrievedItem]:
        """Run semantic reranking (top K) separately from exact-ID lookups, then merge & dedupe."""
        if not analyzed.raw_question or semantic_candidate_k <= 0 or semantic_final_k <= 0:
            return []

        # 1. Semantic pipeline: fetch up to SEMANTIC_CANDIDATE_K (20) from ChromaDB
        raw_semantic = self.vector_store.query(
            analyzed.raw_question,
            n_results=semantic_candidate_k,
        )

        # 2. Apply authorization filtering, validation, and deduplication BEFORE reranking
        authorized_semantic: list[dict[str, Any]] = []
        seen_semantic_ids: set[str] = set()
        for hit in raw_semantic:
            if not _is_hit_authorized(hit, context):
                continue
            chunk_id = str(hit["chunk_id"])
            if chunk_id in seen_semantic_ids:
                continue
            seen_semantic_ids.add(chunk_id)
            authorized_semantic.append(hit)

        # 3-5. Rerank authorized semantic candidates, sort descending, retain top SEMANTIC_FINAL_K (5)
        top_semantic_items = self._rerank_semantic_candidates(
            analyzed.raw_question,
            authorized_semantic,
            final_k=semantic_final_k,
        )

        # 6. Keep exact-ID and targeted lookup results separate; do NOT rerank them
        raw_exact = self._collect_exact_matches(analyzed)
        exact_candidates: list[RetrievedItem] = []
        seen_exact_ids: set[str] = set()
        for hit in raw_exact:
            if not _is_hit_authorized(hit, context):
                continue
            chunk_id = str(hit["chunk_id"])
            if chunk_id in seen_exact_ids:
                continue
            seen_exact_ids.add(chunk_id)
            exact_candidates.append(
                self._to_retrieved_item(
                    hit,
                    score=float(hit.get("score", 0.92)),
                    cosine_similarity=None,
                    reranker_score=None,
                    retrieval_mode="exact_id",
                )
            )

        # Prefer distinct source_ids first when capping exact matches at exact_final_k
        exact_candidates.sort(key=lambda item: item.score, reverse=True)
        exact_items: list[RetrievedItem] = []
        seen_exact_sources: set[str] = set()
        deferred_exact: list[RetrievedItem] = []
        for item in exact_candidates:
            if item.source_id not in seen_exact_sources:
                seen_exact_sources.add(item.source_id)
                exact_items.append(item)
            else:
                deferred_exact.append(item)
        exact_cap = max(0, settings.exact_final_k)
        if exact_cap > 0:
            exact_items = [*exact_items, *deferred_exact][:exact_cap]
        else:
            exact_items = [*exact_items, *deferred_exact]

        # 7-8. Merge exact-ID results with top-5 semantic results and deduplicate by chunk_id
        merged_by_id: dict[str, RetrievedItem] = {}
        for item in exact_items:
            merged_by_id[item.item_id] = item
        for item in top_semantic_items:
            existing = merged_by_id.get(item.item_id)
            if existing is None:
                merged_by_id[item.item_id] = item
            else:
                # Preserve exact-ID survival priority while retaining semantic scores on metadata
                merged_meta = {
                    **existing.metadata,
                    "cosine_similarity": item.cosine_similarity,
                    "reranker_score": item.reranker_score,
                    "retrieval_mode": "exact_id+semantic_reranked",
                }
                merged_by_id[item.item_id] = RetrievedItem(
                    item_id=existing.item_id,
                    branch=existing.branch,
                    source_type=existing.source_type,
                    source_id=existing.source_id,
                    title=existing.title,
                    citation_tag=existing.citation_tag,
                    content=existing.content,
                    score=max(existing.score, item.score),
                    cosine_similarity=item.cosine_similarity,
                    reranker_score=item.reranker_score,
                    metadata=merged_meta,
                )

        merged = list(merged_by_id.values())
        merged.sort(
            key=lambda item: (
                1 if str(item.metadata.get("retrieval_mode", "")).startswith("exact_id") else 0,
                item.score,
            ),
            reverse=True,
        )

        # 9. Only apply an explicit overall limit if it will not discard exact-ID items
        if limit is not None and limit > 0:
            effective_limit = max(limit, len(exact_items))
            return merged[:effective_limit]
        return merged

    def retrieve_emails(
        self,
        analyzed: AnalyzedQuery,
        context: EmployeeAccessContext,
        *,
        candidate_k: int = settings.semantic_candidate_k,
        email_limit: int = settings.email_final_k,
    ) -> list[RetrievedItem]:
        """Retrieve top-N authorized email chunks via semantic search + cross-encoder reranking."""
        if not analyzed.raw_question or candidate_k <= 0 or email_limit <= 0:
            return []

        raw_emails = self.vector_store.query(
            analyzed.raw_question,
            n_results=candidate_k,
            where={"source_type": "email"},
        )
        authorized_emails: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for hit in raw_emails:
            if not _is_hit_authorized(hit, context):
                continue
            meta = hit.get("metadata") or {}
            if meta.get("source_type") != "email":
                continue
            chunk_id = str(hit["chunk_id"])
            if chunk_id in seen_ids:
                continue
            seen_ids.add(chunk_id)
            authorized_emails.append(hit)

        return self._rerank_semantic_candidates(
            analyzed.raw_question,
            authorized_emails,
            final_k=email_limit,
        )

    def _rerank_semantic_candidates(
        self,
        question: str,
        authorized_hits: list[dict[str, Any]],
        *,
        final_k: int,
    ) -> list[RetrievedItem]:
        if not authorized_hits:
            return []

        pairs = [(question, str(hit["content"])) for hit in authorized_hits]
        if hasattr(self.model_manager, "predict_rerank_scores"):
            raw_scores = self.model_manager.predict_rerank_scores(pairs)
        else:
            cross_encoder = self.model_manager.get_cross_encoder()
            raw_scores = [float(s) for s in cross_encoder.predict(pairs)]

        scored: list[tuple[float, dict[str, Any]]] = [
            (float(r_score), hit) for r_score, hit in zip(raw_scores, authorized_hits)
        ]
        scored.sort(key=lambda entry: entry[0], reverse=True)

        results: list[RetrievedItem] = []
        for rerank_logit, hit in scored[:final_k]:
            cosine_sim = round(float(hit.get("score", 0.0)), 6)
            rerank_val = round(rerank_logit, 6)
            results.append(
                self._to_retrieved_item(
                    hit,
                    score=_sigmoid(rerank_val),
                    cosine_similarity=cosine_sim,
                    reranker_score=rerank_val,
                    retrieval_mode="semantic_reranked",
                )
            )
        return results

    @staticmethod
    def _to_retrieved_item(
        hit: dict[str, Any],
        *,
        score: float,
        cosine_similarity: float | None,
        reranker_score: float | None,
        retrieval_mode: str,
    ) -> RetrievedItem:
        meta = dict(hit.get("metadata") or {})
        meta["retrieval_mode"] = retrieval_mode
        if cosine_similarity is not None:
            meta["cosine_similarity"] = cosine_similarity
        if reranker_score is not None:
            meta["reranker_score"] = reranker_score
        source_type = str(meta["source_type"])
        return RetrievedItem(
            item_id=f"vec:{hit['chunk_id']}",
            branch="vector",
            source_type=source_type,  # type: ignore[arg-type]
            source_id=str(meta.get("source_id", hit["chunk_id"])),
            title=str(meta.get("title", meta.get("source_id", "Document"))),
            citation_tag=str(meta.get("citation_tag", f"[DOC: {meta.get('source_id', 'unknown')}]")),
            content=str(hit["content"]),
            score=score,
            cosine_similarity=cosine_similarity,
            reranker_score=reranker_score,
            metadata=meta,
        )

    def _collect_exact_matches(
        self,
        analyzed: AnalyzedQuery,
    ) -> list[dict[str, Any]]:
        collection = self.vector_store.get_collection()
        if collection.count() == 0:
            return []

        exact_by_id: dict[str, dict[str, Any]] = {}

        # Direct metadata matches for EM-xxxx email IDs
        for email_id in analyzed.entity_ids.get("email_ids", ())[:3]:
            res = collection.get(
                where={"email_id": email_id},
                limit=2,
                include=["documents", "metadatas"],
            )
            self._merge_get_results(res, exact_by_id, boost_score=0.95)

        # Substring matches for exact IDs / technical anchors / camelCase handles
        exact_tokens = [
            *analyzed.entity_ids.get("slack_ids", ()),
            *analyzed.entity_ids.get("incident_ids", ()),
            *analyzed.entity_ids.get("creator_ids", ()),
            *analyzed.entity_ids.get("emp_ids", ()),
            *analyzed.entity_ids.get("override_ids", ()),
            *analyzed.entity_ids.get("project_ids", ()),
            *analyzed.entity_ids.get("agency_ids", ()),
            *analyzed.entity_ids.get("payout_ids", ()),
            *analyzed.technical_tokens[:3],
            *analyzed.name_candidates[:2],
        ]
        seen_tokens: set[str] = set()
        for token in exact_tokens:
            if not token or token in seen_tokens:
                continue
            seen_tokens.add(token)
            res = collection.get(
                where_document={"$contains": token},
                limit=2,
                include=["documents", "metadatas"],
            )
            self._merge_get_results(res, exact_by_id, boost_score=0.92)
            if len(seen_tokens) >= 4:
                break

        return list(exact_by_id.values())

    @staticmethod
    def _merge_get_results(
        raw: dict[str, Any],
        candidates_by_id: dict[str, dict[str, Any]],
        *,
        boost_score: float,
    ) -> None:
        ids = raw.get("ids") or []
        docs = raw.get("documents") or []
        metas = raw.get("metadatas") or []
        for chunk_id, content, meta in zip(ids, docs, metas):
            existing = candidates_by_id.get(chunk_id)
            if existing is not None:
                existing["score"] = max(float(existing.get("score", 0.0)), boost_score)
            else:
                candidates_by_id[chunk_id] = {
                    "chunk_id": chunk_id,
                    "content": content,
                    "metadata": meta,
                    "distance": 1.0 - boost_score,
                    "score": boost_score,
                }
