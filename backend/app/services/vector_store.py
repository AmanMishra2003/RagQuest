"""Persistent ChromaDB vector store manager for normalized Document chunks."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

import chromadb
from chromadb.api.models.Collection import Collection
from langchain_core.documents import Document

from app.config import settings
from app.ingestion.schema import validate_chroma_metadata
from app.services.embedding_manager import EmbeddingManager


class VectorStoreManager:
    """Manages persistent ChromaDB collection storage, upserts, and vector queries."""

    def __init__(
        self,
        *,
        persist_directory: Path | str | None = None,
        collection_name: str | None = None,
        embedding_manager: EmbeddingManager | None = None,
    ) -> None:
        self.persist_directory = Path(persist_directory or settings.chroma_path)
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name or settings.chroma_collection_name
        self.embedding_manager = embedding_manager or EmbeddingManager()
        self.client = chromadb.PersistentClient(path=str(self.persist_directory))

    def get_collection(self) -> Collection:
        """Return or create the single unified ChromaDB collection (cosine space)."""
        return self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        """Return total number of stored chunks in the collection."""
        return self.get_collection().count()

    def reset_collection(self) -> Collection:
        """Delete and recreate the collection for a clean re-ingestion."""
        existing = {col.name for col in self.client.list_collections()}
        if self.collection_name in existing:
            self.client.delete_collection(name=self.collection_name)
        return self.get_collection()

    def upsert_documents(
        self,
        documents: Sequence[Document],
        *,
        embeddings: Sequence[Sequence[float]] | None = None,
        batch_size: int = 128,
    ) -> int:
        """Embed (or accept precomputed embeddings) and upsert chunks into ChromaDB."""
        if not documents:
            return 0
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        if embeddings is not None and len(embeddings) != len(documents):
            raise ValueError(
                f"embeddings length ({len(embeddings)}) must match documents length ({len(documents)})"
            )

        collection = self.get_collection()
        total = 0

        for start in range(0, len(documents), batch_size):
            end = start + batch_size
            batch = list(documents[start:end])
            ids: list[str] = []
            texts: list[str] = []
            metadatas: list[dict[str, str | int | float | bool]] = []

            for doc in batch:
                validate_chroma_metadata(doc.metadata)
                chunk_id = doc.metadata.get("chunk_id")
                if not isinstance(chunk_id, str) or not chunk_id.strip():
                    raise ValueError("Every Document must carry a non-empty string metadata['chunk_id']")
                ids.append(chunk_id)
                texts.append(doc.page_content)
                metadatas.append(dict(doc.metadata))

            batch_embeddings = (
                [list(vec) for vec in embeddings[start:end]]
                if embeddings is not None
                else self.embedding_manager.embed_texts(texts)
            )
            collection.upsert(
                ids=ids,
                embeddings=batch_embeddings,
                documents=texts,
                metadatas=metadatas,
            )
            total += len(batch)

        return total

    def query(
        self,
        query_text: str,
        *,
        n_results: int = 10,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Run semantic similarity search and return normalized hit records."""
        if n_results <= 0:
            raise ValueError("n_results must be positive")

        collection = self.get_collection()
        total_stored = collection.count()
        if total_stored == 0:
            return []

        query_embedding = self.embedding_manager.embed_query(query_text)
        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": min(n_results, total_stored),
            "include": ["documents", "metadatas", "distances"],
        }
        if where is not None:
            kwargs["where"] = where

        raw = collection.query(**kwargs)
        ids = (raw.get("ids") or [[]])[0]
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        dists = (raw.get("distances") or [[]])[0]

        results: list[dict[str, Any]] = []
        for chunk_id, content, meta, dist in zip(ids, docs, metas, dists):
            distance = float(dist)
            results.append(
                {
                    "chunk_id": chunk_id,
                    "content": content,
                    "metadata": meta,
                    "distance": distance,
                    "score": round(1.0 - distance, 6),
                }
            )
        return results
