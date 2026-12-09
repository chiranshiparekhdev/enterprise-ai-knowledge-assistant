import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_use_default_values(monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)

    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://test:test@localhost:5432/test_db",
    )

    assert settings.app_name == "Enterprise AI Knowledge Assistant"
    assert settings.environment == "development"


def test_settings_read_environment_variables(monkeypatch):
    monkeypatch.setenv("APP_NAME", "Knowledge Assistant Test")
    monkeypatch.setenv("ENVIRONMENT", "testing")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost:5432/test_db",
    )

    settings = Settings(_env_file=None)

    assert settings.app_name == "Knowledge Assistant Test"
    assert settings.environment == "testing"


def test_settings_reject_invalid_environment(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost:5432/test_db",
    )

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
