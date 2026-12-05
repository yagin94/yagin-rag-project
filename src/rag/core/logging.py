"""Cấu hình structlog: JSON ở production, console ở dev, có redaction.

Không dùng ``print()`` trong ``src/``. Lấy logger qua :func:`get_logger`.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any, cast

import structlog
from structlog.typing import EventDict, FilteringBoundLogger, Processor

from rag.core.constants import LOG_REDACT_KEYS, REDACTED_VALUE

if TYPE_CHECKING:
    from rag.core.config import Settings

_CONFIGURED = False


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")


def _sensitive_keys(extra_keys: Iterable[str]) -> frozenset[str]:
    return frozenset(_normalize_key(key) for key in (*LOG_REDACT_KEYS, *extra_keys))


def _is_sensitive_key(key: str, sensitive: frozenset[str]) -> bool:
    normalized = _normalize_key(key)
    if normalized in sensitive:
        return True
    return any(normalized.endswith(f"_{candidate}") for candidate in sensitive)


def _redact_value(value: Any, sensitive: frozenset[str], depth: int) -> Any:
    if depth > 5:
        return REDACTED_VALUE
    if isinstance(value, Mapping):
        return {
            key: (
                REDACTED_VALUE
                if _is_sensitive_key(str(key), sensitive)
                else _redact_value(item, sensitive, depth + 1)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item, sensitive, depth + 1) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item, sensitive, depth + 1) for item in value)
    if isinstance(value, set):
        return {_redact_value(item, sensitive, depth + 1) for item in value}
    return value


class RedactSensitiveProcessor:
    """Mask các key nhạy cảm, kể cả trong dict/list lồng nhau."""

    def __init__(self, extra_keys: Iterable[str] = ()) -> None:
        self._sensitive = _sensitive_keys(extra_keys)

    def __call__(
        self,
        logger: Any,
        method_name: str,
        event_dict: EventDict,
    ) -> EventDict:
        redacted = _redact_value(dict(event_dict), self._sensitive, depth=0)
        return cast(EventDict, redacted)


class AppContextProcessor:
    """Gắn service/environment vào mọi log record."""

    def __init__(self, service_name: str, environment: str) -> None:
        self._service_name = service_name
        self._environment = environment

    def __call__(
        self,
        logger: Any,
        method_name: str,
        event_dict: EventDict,
    ) -> EventDict:
        event_dict.setdefault("service", self._service_name)
        event_dict.setdefault("environment", self._environment)
        return event_dict


def _json_serializer(obj: Any, **kwargs: Any) -> str:
    kwargs.setdefault("default", str)
    kwargs.setdefault("ensure_ascii", False)
    return json.dumps(obj, **kwargs)


def _resolve_level(level: str) -> int:
    resolved = logging.getLevelName(level.upper())
    if not isinstance(resolved, int):
        raise ValueError(f"Log level không hợp lệ: {level!r}")
    return resolved


def configure_logging(
    *,
    level: str = "INFO",
    json_logs: bool = False,
    redact_keys: Iterable[str] = (),
    service_name: str = "yagin-rag",
    environment: str = "dev",
    force: bool = False,
) -> None:
    """Cấu hình structlog + stdlib logging cho toàn process.

    Idempotent: gọi nhiều lần chỉ cấu hình một lần, trừ khi ``force=True``.
    """
    global _CONFIGURED
    if _CONFIGURED and not force:
        return

    log_level = _resolve_level(level)

    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        AppContextProcessor(service_name=service_name, environment=environment),
        RedactSensitiveProcessor(extra_keys=redact_keys),
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        cache_logger_on_first_use=True,
    )

    if json_logs:
        renderer: Processor = structlog.processors.JSONRenderer(serializer=_json_serializer)
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=sys.stdout.isatty())

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(log_level)

    # Để log của uvicorn/httpx/sqlalchemy đi qua cùng handler.
    for logger_name in (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "fastapi",
        "httpx",
        "httpcore",
        "sqlalchemy.engine",
    ):
        logger = logging.getLogger(logger_name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(log_level)

    logging.captureWarnings(True)
    _CONFIGURED = True


def configure_logging_from_settings(settings: Settings) -> None:
    """Cấu hình logging từ :class:`rag.core.config.Settings`."""
    configure_logging(
        level=settings.logging.level,
        json_logs=settings.logging.format == "json",
        redact_keys=settings.logging.redact_keys,
        service_name=settings.app.name,
        environment=settings.app.env,
    )


def get_logger(name: str | None = None) -> FilteringBoundLogger:
    """Trả về structlog logger đã cấu hình."""
    return cast(FilteringBoundLogger, structlog.get_logger(name))


def bind_request_context(
    request_id: str,
    trace_id: str | None = None,
    **context: Any,
) -> None:
    """Gắn context request vào mọi log trong scope hiện tại."""
    values: dict[str, Any] = {"request_id": request_id}
    if trace_id is not None:
        values["trace_id"] = trace_id
    values.update(context)
    structlog.contextvars.bind_contextvars(**values)


def clear_request_context() -> None:
    """Xoá context request (gọi ở cuối middleware/job)."""
    structlog.contextvars.clear_contextvars()


def get_request_context() -> dict[str, Any]:
    return dict(structlog.contextvars.get_contextvars())


__all__ = [
    "AppContextProcessor",
    "RedactSensitiveProcessor",
    "bind_request_context",
    "clear_request_context",
    "configure_logging",
    "configure_logging_from_settings",
    "get_logger",
    "get_request_context",
]
