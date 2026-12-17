"""
HospitalOps AI — Application configuration.

Uses Pydantic BaseSettings to load configuration from environment variables.
The application will fail to start if required variables are missing or invalid.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Absolute path of the backend/ directory. Relative storage paths are resolved
# against it so the API behaves the same whether it is started from the repo
# root, from backend/, or inside the Docker image (/app).
BACKEND_DIR = Path(__file__).resolve().parents[2]


def _resolve_backend_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    parts = path.parts
    if parts and parts[0] == "backend":
        path = Path(*parts[1:]) if len(parts) > 1 else Path(".")
    return str(BACKEND_DIR / path)


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    All required variables must be present at startup.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────────────────────
    app_env: Literal["development", "staging", "production"] = "development"
    app_name: str = "HospitalOps AI"
    api_prefix: str = "/api/v1"
    backend_port: int = 8000

    # ── MongoDB ───────────────────────────────────────────────────────────────
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "hospitalops"

    # ── Redis ─────────────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379"

    # ── CORS ──────────────────────────────────────────────────────────────────
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # ── Authentication ────────────────────────────────────────────────────────
    jwt_secret_key: str = "dev-secret-key-do-not-use-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    auth_cookie_secure: bool = False  # False for local dev without HTTPS
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    login_rate_limit: int = 5
    login_rate_window_seconds: int = 300

    # ── Logging ───────────────────────────────────────────────────────────────
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # ── Local Private Datasets ────────────────────────────────────────────────
    mimic_iv_data_dir: str = "../HospitalOps-Private-Data/Mimic IV"

    # ── Demo data ─────────────────────────────────────────────────────────────
    # Demo accounts have public passwords: keep them for a portfolio demo, turn off for real use.
    seed_demo_users: bool = True
    # Cloud Run disks are wiped on restart: re-load the synthetic SOPs when the vector store is empty.
    seed_knowledge_on_startup: bool = False
    # Hosted demo: generate the synthetic hospital once if the database is empty.
    seed_operational_data_on_startup: bool = False

    # ── Monitoring & alerts ───────────────────────────────────────────────────
    # 0 turns the background monitor off; investigations can still be run on demand.
    monitoring_interval_minutes: float = 0
    # Optional Slack/Teams-compatible incoming webhook for new alerts.
    alert_webhook_url: str | None = None

    # ── MLflow Tracking ───────────────────────────────────────────────────────
    mlflow_tracking_enabled: bool = False
    mlflow_tracking_uri: str = "sqlite:///backend/ml/mlflow.db"
    mlflow_experiment_name: str = "hospitalops-forecasting"

    # ── Knowledge Ingestion & Vector Store ────────────────────────────────────
    knowledge_storage_dir: str = "backend/data/knowledge/documents"
    chromadb_dir: str = "backend/data/knowledge/chroma"
    embedding_provider: Literal["local_deterministic", "sentence_transformers"] = (
        "local_deterministic"
    )
    embedding_model_name: str = "all-MiniLM-L6-v2"
    max_upload_size_bytes: int = 25 * 1024 * 1024  # 25 MB

    # ── RAG Answer Generation (Chunk 4.4) ────────────────────────────────────
    rag_generation_enabled: bool = True
    rag_llm_provider: Literal["null", "openai_compatible", "mock"] = "mock"
    rag_llm_model: str = "gpt-4o-mini"
    rag_llm_base_url: str | None = None
    rag_llm_api_key: str | None = None
    rag_llm_timeout_seconds: float = 30.0
    rag_llm_max_output_tokens: int = 1500
    rag_llm_temperature: float = 0.0
    rag_external_provider_enabled: bool = False

    # ── LLM provider presets (agents + RAG) ──────────────────────────────────
    # LLM_PROVIDER overrides RAG_LLM_PROVIDER when set:
    #   mock    deterministic planner, no network (default, used in tests/CI)
    #   groq    Groq cloud (free tier), needs GROQ_API_KEY
    #   ollama  local Ollama server, no key
    #   openai_compatible  any other endpoint via RAG_LLM_BASE_URL / RAG_LLM_MODEL
    # LLM_FALLBACK=ollama makes Groq fall back to local Ollama on errors / rate limits.
    llm_provider: Literal["mock", "groq", "ollama", "openai_compatible", "null"] | None = None
    llm_fallback: Literal["ollama", "none"] = "none"
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "llama3.1:8b"

    # ── Computed properties ───────────────────────────────────────────────────
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.is_production and self.jwt_secret_key == "dev-secret-key-do-not-use-in-production":
            raise ValueError("JWT_SECRET_KEY must be set to a real secret when APP_ENV=production.")
        return self

    @field_validator("knowledge_storage_dir", "chromadb_dir")
    @classmethod
    def resolve_storage_dir(cls, v: str) -> str:
        return _resolve_backend_path(v)

    @field_validator("mongodb_uri")
    @classmethod
    def validate_mongodb_uri(cls, v: str) -> str:
        if not v or not (v.startswith("mongodb://") or v.startswith("mongodb+srv://")):
            raise ValueError(
                "MONGODB_URI must be a valid MongoDB connection string "
                "(starting with mongodb:// or mongodb+srv://)"
            )
        return v

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, v: str) -> str:
        if not v or not v.startswith(("redis://", "rediss://")):
            raise ValueError(
                "REDIS_URL must be a valid Redis connection string (starting with redis:// or rediss://)"
            )
        return v


@lru_cache
def get_settings() -> Settings:
    """
    Return cached application settings.
    Cached to avoid re-reading from environment on every call.
    """
    return Settings()
