"""Embedding generation and token-budget verification built on ModelManager."""

from __future__ import annotations

from typing import Any, Sequence

from langchain_core.documents import Document

from app.services.model_manager import ModelManager


class EmbeddingManager:
    """Generates normalized embeddings and checks chunk token budgets."""

    def __init__(
        self,
        model_manager: ModelManager | None = None,
        model_name: str | None = None,
    ) -> None:
        self.model_manager = model_manager or ModelManager()
        self.model_name = model_name or self.model_manager.default_embedding_model

    @property
    def max_seq_length(self) -> int:
        """Return the active embedding model's verified max_seq_length."""
        return self.model_manager.get_max_seq_length(self.model_name)

    @property
    def embedding_dimension(self) -> int:
        """Return the active embedding vector dimension."""
        model = self.model_manager.get_embedding_model(self.model_name)
        get_dim = getattr(model, "get_embedding_dimension", None) or getattr(
            model, "get_sentence_embedding_dimension"
        )
        dim = get_dim()
        if not isinstance(dim, int) or dim <= 0:
            raise ValueError(f"Invalid embedding dimension {dim} for {self.model_name}")
        return dim

    def embed_texts(
        self,
        texts: Sequence[str],
        *,
        batch_size: int = 32,
        normalize: bool = True,
    ) -> list[list[float]]:
        """Encode a sequence of raw strings into float vectors."""
        if not texts:
            return []
        model = self.model_manager.get_embedding_model(self.model_name)
        vectors = model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=normalize,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def embed_documents(
        self,
        documents: Sequence[Document],
        *,
        batch_size: int = 32,
        normalize: bool = True,
    ) -> list[list[float]]:
        """Encode LangChain Document page_content values into float vectors."""
        return self.embed_texts(
            [doc.page_content for doc in documents],
            batch_size=batch_size,
            normalize=normalize,
        )

    def embed_query(self, query: str, *, normalize: bool = True) -> list[float]:
        """Encode a single query string into a float vector."""
        if not query.strip():
            raise ValueError("Cannot embed an empty query.")
        return self.embed_texts([query], batch_size=1, normalize=normalize)[0]

    def validate_token_lengths(self, documents: Sequence[Document]) -> dict[str, Any]:
        """Measure token lengths across chunks against the model's max_seq_length."""
        limit = self.max_seq_length
        token_counts: list[int] = []
        violations: list[dict[str, Any]] = []

        for doc in documents:
            tokens = self.model_manager.count_tokens(doc.page_content, self.model_name)
            token_counts.append(tokens)
            if tokens > limit:
                violations.append(
                    {
                        "chunk_id": doc.metadata.get("chunk_id"),
                        "source_type": doc.metadata.get("source_type"),
                        "source_id": doc.metadata.get("source_id"),
                        "tokens": tokens,
                        "limit": limit,
                    }
                )

        total = len(token_counts)
        return {
            "model_name": self.model_name,
            "max_seq_length": limit,
            "total_chunks": total,
            "min_tokens": min(token_counts) if total else 0,
            "max_tokens": max(token_counts) if total else 0,
            "avg_tokens": round(sum(token_counts) / total, 2) if total else 0.0,
            "over_limit_count": len(violations),
            "violations": violations,
        }
