"""Centralized configuration for MWI backend ingestion and retrieval."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


@dataclass(frozen=True)
class Settings:
    """Application settings resolved from environment variables and defaults."""

    backend_dir: Path = BACKEND_DIR
    project_root: Path = PROJECT_ROOT
    dataset_dir: Path = Path(
        os.getenv("MWI_DATASET_DIR", str(BACKEND_DIR / "mwi_dataset-main"))
    )
    db_path: Path = Path(
        os.getenv(
            "MWI_DB_PATH",
            str(BACKEND_DIR / "mwi_dataset-main" / "database" / "mwi_enterprise.db"),
        )
    )
    chroma_path: Path = Path(
        os.getenv("CHROMA_PATH", str(PROJECT_ROOT / "storage" / "chroma_db"))
    )
    chroma_collection_name: str = os.getenv(
        "CHROMA_COLLECTION_NAME", "mwi_knowledge_base"
    )
    evaluation_date: str = os.getenv("EVALUATION_DATE", "2026-11-25")

    # Embedding & chunking defaults
    embedding_model_name: str = os.getenv(
        "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
    )
    intent_model_name: str = os.getenv(
        "INTENT_MODEL_NAME", "MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33"
    )
    intent_t_low: float = float(os.getenv("INTENT_T_LOW", "0.35"))
    intent_t_maybe: float = float(os.getenv("INTENT_T_MAYBE", "0.45"))
    intent_t_high: float = float(os.getenv("INTENT_T_HIGH", "0.70"))
    intent_margin: float = float(os.getenv("INTENT_MARGIN", "0.18"))
    chunk_size_chars: int = 750
    chunk_overlap_chars: int = 120
    email_whole_threshold_chars: int = 900
    slack_window_max_chars: int = 800

    # Standardized hyphenated access tiers (fail-closed default: UNASSIGNED)
    valid_access_tiers: tuple[str, ...] = ("BASELINE", "SCOPE-GATED", "VP-TIER")
    unassigned_access_tier: str = "UNASSIGNED"

    @property
    def documents_dir(self) -> Path:
        return self.dataset_dir / "documents"

    @property
    def emails_dir(self) -> Path:
        return self.dataset_dir / "emails"

    @property
    def emails_json_path(self) -> Path:
        return self.emails_dir / "emails.json"

    @property
    def email_attachments_dir(self) -> Path:
        return self.emails_dir / "attachments"

    @property
    def slack_dir(self) -> Path:
        return self.dataset_dir / "slack"

    @property
    def logs_dir(self) -> Path:
        return self.dataset_dir / "logs"


settings = Settings()
