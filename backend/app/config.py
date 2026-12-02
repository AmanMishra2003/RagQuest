"""Centralized configuration for MWI backend ingestion and retrieval."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


def _load_dotenv_files() -> None:
    """Populate os.environ from project/backend .env files without overriding external env vars."""
    external_env_keys = {k for k, v in os.environ.items() if v.strip()}
    for env_path in (PROJECT_ROOT / ".env", BACKEND_DIR / ".env"):
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            clean_key = key.strip()
            clean_val = val.strip().strip('"').strip("'")
            if clean_key and clean_val and clean_key not in external_env_keys:
                os.environ[clean_key] = clean_val


_load_dotenv_files()


DEFAULT_LLM_MODELS: tuple[str, ...] = (
    "nvidia/nemotron-3.5-lightning-30b-a3b",
)


def _is_placeholder(value: str) -> bool:
    upper = value.strip().upper()
    return not upper or (upper.startswith("YOUR_") and upper.endswith("_HERE"))


def _resolve_llm_api_key() -> str:
    for env_name in (
        "NVIDIA_API_KEY",
        "NEMOTRON_API_KEY",
        "OPENROUTER_API_KEY",
        "LLM_API_KEY",
        "OPENAI_API_KEY",
    ):
        val = os.getenv(env_name, "").strip()
        if val and not _is_placeholder(val):
            return val
    return ""


def _resolve_llm_base_url(api_key: str) -> str:
    explicit = (os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL") or "").strip()
    if explicit and not _is_placeholder(explicit):
        return explicit.rstrip("/")
    if os.getenv("OPENROUTER_API_KEY", "").strip() or api_key.startswith("sk-or-"):
        return "https://openrouter.ai/api/v1"
    return "https://integrate.api.nvidia.com/v1"


def _resolve_llm_models() -> tuple[str, ...]:
    raw_list = (os.getenv("LLM_MODELS") or os.getenv("NVIDIA_MODELS") or "").strip()
    if raw_list and not _is_placeholder(raw_list):
        parsed = tuple(
            m.strip()
            for m in raw_list.split(",")
            if m.strip() and not _is_placeholder(m)
        )
        if parsed:
            return parsed
    single = (
        os.getenv("LLM_MODEL")
        or os.getenv("NVIDIA_MODEL")
        or os.getenv("NEMOTRON_MODEL")
        or ""
    ).strip()
    if single and not _is_placeholder(single):
        return tuple(dict.fromkeys((single, *DEFAULT_LLM_MODELS)))
    return DEFAULT_LLM_MODELS


_LLM_API_KEY = _resolve_llm_api_key()
_LLM_BASE_URL = _resolve_llm_base_url(_LLM_API_KEY)
_LLM_MODELS = _resolve_llm_models()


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
    reranker_model_name: str = os.getenv(
        "RERANKER_MODEL_NAME", "cross-encoder/ms-marco-MiniLM-L-6-v2"
    )
    semantic_candidate_k: int = int(os.getenv("SEMANTIC_CANDIDATE_K", "20"))
    semantic_final_k: int = int(os.getenv("SEMANTIC_FINAL_K", "3"))
    email_final_k: int = int(os.getenv("EMAIL_FINAL_K", "3"))
    sql_final_k: int = int(os.getenv("SQL_FINAL_K", "3"))
    log_final_k: int = int(os.getenv("LOG_FINAL_K", "3"))
    exact_final_k: int = int(os.getenv("EXACT_FINAL_K", "3"))
    llm_api_key: str = _LLM_API_KEY
    llm_base_url: str = _LLM_BASE_URL
    llm_model: str = _LLM_MODELS[0]
    llm_models: tuple[str, ...] = _LLM_MODELS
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
