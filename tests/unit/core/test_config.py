from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from rag.core.config import (
    ConfigurationError,
    Settings,
    deep_merge,
    get_settings,
    load_yaml_config,
)

_ENV_KEYS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "COHERE_API_KEY",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "JWT_SECRET",
)


@pytest.fixture
def clean_config_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Xoá config env của host để test deterministic."""
    for key in list(os.environ):
        if key.startswith("RAG__"):
            monkeypatch.delenv(key, raising=False)
    for key in (*_ENV_KEYS, "RAG_ENV", "RAG_CONFIG_DIR"):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_loads_yaml_and_dev_overlay(clean_config_env: None) -> None:
    settings = get_settings()

    assert settings.app.name == "yagin-rag"
    assert settings.app.env == "dev"
    assert settings.app.debug is True
    assert settings.logging.level == "DEBUG"
    assert settings.llm.model == "gpt-4o-mini"
    assert settings.chunking.chunk_size == 800
    assert settings.retrieval.top_n == 5
    assert settings.vectorstore.collection == "yagin_documents"
    assert settings.redis.url.startswith("redis://")


def test_env_overrides_yaml(clean_config_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG__LLM__MODEL", "gpt-test-override")
    monkeypatch.setenv("RAG__RETRIEVAL__TOP_K", "7")
    monkeypatch.setenv("RAG__APP__DEBUG", "false")

    settings = get_settings()

    assert settings.llm.model == "gpt-test-override"
    assert settings.retrieval.top_k == 7
    assert settings.app.debug is False


def test_prod_overlay(clean_config_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_ENV", "prod")

    settings = get_settings()

    assert settings.app.env == "prod"
    assert settings.app.debug is False
    assert settings.logging.format == "json"
    assert settings.reranking.enabled is True
    assert settings.security.require_auth is True


def test_secret_from_env_is_masked(clean_config_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "sk-super-secret-value"
    monkeypatch.setenv("OPENAI_API_KEY", secret)

    settings = get_settings()

    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == secret
    assert secret not in repr(settings)
    assert secret not in str(settings.safe_dump())


def test_safe_dump_masks_database_password(clean_config_env: None) -> None:
    settings = get_settings()

    dumped = settings.safe_dump()

    assert "rag:***@" in dumped["database"]["url"]
    assert "rag:rag@" not in dumped["database"]["url"]


def test_invalid_environment_raises(
    clean_config_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RAG_ENV", "qa")

    with pytest.raises(ConfigurationError) as exc_info:
        get_settings()

    assert "qa" in str(exc_info.value)
    assert exc_info.value.details == {"supported": ["dev", "prod", "staging"]}


def test_invalid_config_value_raises_without_leaking_input(
    clean_config_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RAG__CHUNKING__CHUNK_OVERLAP", "999")

    with pytest.raises(ConfigurationError) as exc_info:
        get_settings()

    errors = exc_info.value.details["errors"]
    assert any(error["loc"] == ["chunking"] for error in errors)
    assert "999" not in str(exc_info.value.details)


def test_custom_config_dir(
    clean_config_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "config.yaml").write_text(
        "app:\n  name: custom-app\nlogging:\n  level: warning\n",
        encoding="utf-8",
    )
    (tmp_path / "config.dev.yaml").write_text(
        "logging:\n  level: ERROR\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("RAG_CONFIG_DIR", str(tmp_path))

    settings = get_settings()

    assert settings.app.name == "custom-app"
    assert settings.logging.level == "ERROR"
    assert settings.config_dir == tmp_path


def test_missing_config_file_raises(
    clean_config_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("RAG_CONFIG_DIR", str(tmp_path))

    with pytest.raises(ConfigurationError) as exc_info:
        get_settings()

    assert "Không tìm thấy file cấu hình" in str(exc_info.value)


def test_invalid_yaml_raises(
    clean_config_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "config.yaml").write_text("app: [unclosed\n", encoding="utf-8")
    monkeypatch.setenv("RAG_CONFIG_DIR", str(tmp_path))

    with pytest.raises(ConfigurationError) as exc_info:
        get_settings()

    assert "YAML" in str(exc_info.value)


def test_deep_merge() -> None:
    base = {"a": {"b": 1, "c": 2}, "d": 3}
    override = {"a": {"b": 9}, "e": 4}

    merged = deep_merge(base, override)

    assert merged == {"a": {"b": 9, "c": 2}, "d": 3, "e": 4}
    assert base["a"]["b"] == 1


def test_load_yaml_config_returns_plain_mapping(clean_config_env: None) -> None:
    config = load_yaml_config()

    assert isinstance(config, dict)
    assert config["app"]["name"] == "yagin-rag"


def test_direct_settings_validation_rejects_bad_chunking(clean_config_env: None) -> None:
    with pytest.raises(ValueError, match="chunk_overlap"):
        Settings(chunking={"chunk_size": 100, "chunk_overlap": 100})
