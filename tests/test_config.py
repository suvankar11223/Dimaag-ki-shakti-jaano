from pathlib import Path

import pytest

from app.config import PROJECT_ROOT, Settings, get_settings


def test_settings_rejects_wildcard_cors() -> None:
    with pytest.raises(ValueError, match="Wildcard"):
        Settings(allowed_origins=["*"])


def test_settings_parses_comma_separated_origins() -> None:
    cfg = Settings(allowed_origins="https://app.example.com/, https://staging.example.com")  # type: ignore[arg-type]
    assert cfg.allowed_origins == [
        "https://app.example.com",
        "https://staging.example.com",
    ]


def test_settings_resolves_relative_model_path() -> None:
    cfg = Settings(model_path=Path("Mental_Health_Model.pkl"))
    assert cfg.model_path == (PROJECT_ROOT / "Mental_Health_Model.pkl").resolve()


def test_get_settings_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("EXPOSE_DOCS", "false")
    cfg = get_settings()
    assert cfg.environment == "staging"
    assert cfg.log_level == "DEBUG"
    assert cfg.expose_docs is False
    get_settings.cache_clear()


def test_get_settings_falls_back_to_vercel_env(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert get_settings().environment == "staging"

    get_settings.cache_clear()
    monkeypatch.setenv("VERCEL_ENV", "production")
    assert get_settings().environment == "production"
    get_settings.cache_clear()
