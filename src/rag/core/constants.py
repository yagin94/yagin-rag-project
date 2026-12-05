"""Hằng số dùng chung, không phụ thuộc module nghiệp vụ."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

# src/rag/core/constants.py -> parents[3] = repo root
PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR: Final[Path] = PROJECT_ROOT / "configs"
DEFAULT_PROMPTS_DIR: Final[Path] = DEFAULT_CONFIG_DIR / "prompts"

CONFIG_DIR_ENV: Final[str] = "RAG_CONFIG_DIR"
ENVIRONMENT_ENV: Final[str] = "RAG_ENV"
DEFAULT_ENVIRONMENT: Final[str] = "dev"
SUPPORTED_ENVIRONMENTS: Final[frozenset[str]] = frozenset({"dev", "staging", "prod"})

DEFAULT_CONFIG_FILENAME: Final[str] = "config.yaml"
ENV_CONFIG_TEMPLATE: Final[str] = "config.{environment}.yaml"

ENV_PREFIX: Final[str] = "RAG__"
ENV_NESTED_DELIMITER: Final[str] = "__"

REQUEST_ID_HEADER: Final[str] = "X-Request-ID"
TRACE_ID_HEADER: Final[str] = "X-Trace-ID"
API_KEY_HEADER: Final[str] = "X-API-Key"

LOG_REDACT_KEYS: Final[tuple[str, ...]] = (
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "password",
    "secret",
    "token",
)
REDACTED_VALUE: Final[str] = "***"


def get_config_dir() -> Path:
    """Trả về thư mục config, cho phép override qua ``RAG_CONFIG_DIR``."""
    raw = os.getenv(CONFIG_DIR_ENV)
    if not raw:
        return DEFAULT_CONFIG_DIR
    return Path(raw).expanduser().resolve()


def get_environment_name() -> str:
    """Trả về tên môi trường hiện tại (chưa validate)."""
    return os.getenv(ENVIRONMENT_ENV, DEFAULT_ENVIRONMENT).strip().lower()


def get_prompts_dir() -> Path:
    """Trả về thư mục prompt (mặc định nằm trong thư mục config)."""
    return get_config_dir() / "prompts"
