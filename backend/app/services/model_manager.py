"""Centralized model loading, caching, and tokenizer utilities."""

from __future__ import annotations

import logging
import os
from threading import Lock
from typing import Any

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import torch
from sentence_transformers import CrossEncoder, SentenceTransformer
from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

from app.config import settings

logger = logging.getLogger(__name__)


class ModelManager:
    """Lazy-loads and caches local ML models and exposes tokenizer helpers."""

    def __init__(
        self,
        default_embedding_model: str = settings.embedding_model_name,
        default_intent_model: str = settings.intent_model_name,
        default_reranker_model: str = settings.reranker_model_name,
        device: str | None = None,
        local_files_only: bool = True,
    ) -> None:
        self.default_embedding_model = default_embedding_model
        self.default_intent_model = default_intent_model
        self.default_reranker_model = default_reranker_model
        self.device = device or "cpu"
        self.local_files_only = local_files_only
        self._embedding_models: dict[str, SentenceTransformer] = {}
        self._zero_shot_pipelines: dict[str, Any] = {}
        self._cross_encoders: dict[str, CrossEncoder] = {}
        self._lock = Lock()
        self._inference_lock = Lock()
        # Prevent PyTorch OpenMP/Accelerate thread-pool contention inside FastAPI/ThreadPoolExecutor on macOS
        if self.device == "cpu":
            torch.set_num_threads(1)

    def get_embedding_model(
        self,
        model_name: str | None = None,
        *,
        local_files_only: bool | None = None,
    ) -> SentenceTransformer:
        """Return a cached SentenceTransformer instance for the requested model."""
        resolved_name = model_name or self.default_embedding_model
        offline = self.local_files_only if local_files_only is None else local_files_only

        with self._lock:
            if resolved_name in self._embedding_models:
                return self._embedding_models[resolved_name]

            logger.info("Loading embedding model: %s (local_files_only=%s)", resolved_name, offline)
            try:
                model = SentenceTransformer(
                    resolved_name,
                    device=self.device,
                    local_files_only=offline,
                )
            except Exception:
                if not offline:
                    raise
                # Fallback to online download only if caller explicitly allows or local cache miss
                logger.warning(
                    "Local cache miss for %s; retrying with local_files_only=False",
                    resolved_name,
                )
                model = SentenceTransformer(
                    resolved_name,
                    device=self.device,
                    local_files_only=False,
                )

            self._embedding_models[resolved_name] = model
            return model

    def get_tokenizer(self, model_name: str | None = None) -> Any:
        """Return the underlying Hugging Face tokenizer for an embedding model."""
        model = self.get_embedding_model(model_name)
        return model.tokenizer

    def get_max_seq_length(self, model_name: str | None = None) -> int:
        """Read the verified max_seq_length reported by the loaded model."""
        model = self.get_embedding_model(model_name)
        max_len = getattr(model, "max_seq_length", None)
        if not isinstance(max_len, int) or max_len <= 0:
            raise ValueError(f"Model {model_name or self.default_embedding_model} reported invalid max_seq_length={max_len}")
        return max_len

    def count_tokens(self, text: str, model_name: str | None = None) -> int:
        """Count actual model tokens (including special tokens) for a text string."""
        if not text:
            return 0
        tokenizer = self.get_tokenizer(model_name)
        token_ids = tokenizer.encode(text, add_special_tokens=True)
        return len(token_ids)

    def get_zero_shot_classifier(
        self,
        model_name: str | None = None,
        *,
        local_files_only: bool | None = None,
    ) -> Any:
        """Return a cached Hugging Face zero-shot-classification pipeline."""
        resolved_name = model_name or self.default_intent_model
        offline = self.local_files_only if local_files_only is None else local_files_only

        with self._lock:
            if resolved_name in self._zero_shot_pipelines:
                return self._zero_shot_pipelines[resolved_name]

            logger.info("Loading zero-shot classifier: %s (local_files_only=%s)", resolved_name, offline)
            try:
                tokenizer = AutoTokenizer.from_pretrained(resolved_name, local_files_only=offline)
                model = AutoModelForSequenceClassification.from_pretrained(
                    resolved_name, local_files_only=offline
                )
            except Exception:
                if not offline:
                    raise
                logger.warning(
                    "Local cache miss for %s; retrying with local_files_only=False",
                    resolved_name,
                )
                tokenizer = AutoTokenizer.from_pretrained(resolved_name, local_files_only=False)
                model = AutoModelForSequenceClassification.from_pretrained(
                    resolved_name, local_files_only=False
                )

            clf = pipeline(
                "zero-shot-classification",
                model=model,
                tokenizer=tokenizer,
                device=-1 if self.device == "cpu" else self.device,
            )
            self._zero_shot_pipelines[resolved_name] = clf
            return clf

    def get_cross_encoder(
        self,
        model_name: str | None = None,
        *,
        local_files_only: bool | None = None,
    ) -> CrossEncoder:
        """Return a cached CrossEncoder reranker instance for the requested model."""
        resolved_name = model_name or self.default_reranker_model
        offline = self.local_files_only if local_files_only is None else local_files_only

        with self._lock:
            if resolved_name in self._cross_encoders:
                return self._cross_encoders[resolved_name]

            logger.info("Loading cross-encoder reranker: %s (local_files_only=%s)", resolved_name, offline)
            ce_kwargs = {"model_kwargs": {"dtype": torch.float64}} if self.device == "cpu" else {}
            try:
                reranker = CrossEncoder(
                    resolved_name,
                    device=self.device,
                    local_files_only=offline,
                    **ce_kwargs,
                )
            except Exception:
                if not offline:
                    raise
                logger.warning(
                    "Local cache miss for %s; retrying with local_files_only=False",
                    resolved_name,
                )
                reranker = CrossEncoder(
                    resolved_name,
                    device=self.device,
                    local_files_only=False,
                    **ce_kwargs,
                )

            self._cross_encoders[resolved_name] = reranker
            return reranker

    def predict_rerank_scores(
        self,
        pairs: list[tuple[str, str]],
        model_name: str | None = None,
    ) -> list[float]:
        """Thread-safely score (query, document) pairs with the cached CrossEncoder."""
        if not pairs:
            return []
        reranker = self.get_cross_encoder(model_name)
        with self._inference_lock:
            scores = reranker.predict(pairs, show_progress_bar=False)
        return [float(score) for score in scores]

    def clear_cache(self) -> None:
        """Release cached model instances from memory."""
        with self._lock:
            self._embedding_models.clear()
            self._zero_shot_pipelines.clear()
            self._cross_encoders.clear()
