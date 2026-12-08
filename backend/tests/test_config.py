import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_use_default_values(monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_name == "Enterprise AI Knowledge Assistant"
    assert settings.environment == "development"


def test_settings_read_environment_variables(monkeypatch):
    monkeypatch.setenv("APP_NAME", "Knowledge Assistant Test")
    monkeypatch.setenv("ENVIRONMENT", "testing")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Knowledge Assistant Test"
    assert settings.environment == "testing"


def test_settings_reject_invalid_environment(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
