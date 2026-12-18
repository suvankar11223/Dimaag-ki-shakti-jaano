from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseModel):
    """Validated runtime configuration loaded from environment variables."""

    app_name: str = "Mental Health Pulse"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    model_path: Path = PROJECT_ROOT / "Mental_Health_Model.pkl"
    allowed_origins: list[str] = Field(default_factory=list)
    expose_docs: bool = True
    max_request_body_bytes: int = Field(default=16384, ge=1024, le=10485760)
    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(default=60, ge=1, le=10000)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

    @field_validator("model_path", mode="before")
    @classmethod
    def resolve_model_path(cls, value: object) -> Path:
        path = Path(str(value))
        if not path.is_absolute():
            return (PROJECT_ROOT / path).resolve()
        return path

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            origins = [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            origins = [str(item).strip().rstrip("/") for item in value if str(item).strip()]
        else:
            origins = []
        if "*" in origins:
            raise ValueError("Wildcard '*' is not permitted in ALLOWED_ORIGINS.")
        return origins


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean configuration value: {raw!r}")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate application settings from environment variables."""
    import os

    raw_env = os.getenv("ENVIRONMENT")
    if not raw_env:
        vercel_env = os.getenv("VERCEL_ENV", "").strip().lower()
        raw_env = "staging" if vercel_env == "preview" else (vercel_env or "development")

    return Settings(
        app_version=os.getenv("APP_VERSION", "1.0.0"),
        environment=raw_env.strip().lower(),  # type: ignore[arg-type]
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),  # type: ignore[arg-type]
        host=os.getenv("HOST", "127.0.0.1").strip() or "127.0.0.1",
        port=int(os.getenv("PORT", "8000")),
        model_path=Path(os.getenv("MODEL_PATH", str(PROJECT_ROOT / "Mental_Health_Model.pkl"))),
        allowed_origins=os.getenv("ALLOWED_ORIGINS", ""),  # type: ignore[arg-type]
        expose_docs=_parse_bool(os.getenv("EXPOSE_DOCS"), True),
        max_request_body_bytes=int(os.getenv("MAX_REQUEST_BODY_BYTES", "16384")),
        rate_limit_enabled=_parse_bool(os.getenv("RATE_LIMIT_ENABLED"), True),
        rate_limit_requests=int(os.getenv("RATE_LIMIT_REQUESTS", "60")),
        rate_limit_window_seconds=int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")),
    )
