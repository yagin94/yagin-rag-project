from __future__ import annotations

import json

import pytest

from rag.core.logging import (
    RedactSensitiveProcessor,
    bind_request_context,
    clear_request_context,
    configure_logging,
    get_logger,
    get_request_context,
)


def test_redact_sensitive_processor_masks_nested_keys() -> None:
    processor = RedactSensitiveProcessor(extra_keys=["custom_secret"])
    event = {
        "api_key": "plain",
        "password": "plain",
        "custom_secret": "plain",
        "token_count": 42,
        "nested": {
            "Authorization": "Bearer abc",
            "access_token": "plain",
            "ok": "visible",
        },
        "items": [{"client_secret": "plain"}, {"value": 1}],
    }

    result = processor(None, "info", event)

    assert result["api_key"] == "***"
    assert result["password"] == "***"
    assert result["custom_secret"] == "***"
    assert result["token_count"] == 42
    assert result["nested"]["Authorization"] == "***"
    assert result["nested"]["access_token"] == "***"
    assert result["nested"]["ok"] == "visible"
    assert result["items"][0]["client_secret"] == "***"
    assert result["items"][1]["value"] == 1


def test_json_logging_outputs_context_and_redacts(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="INFO", json_logs=True, force=True)
    logger = get_logger("test.logger")

    bind_request_context("req_123", "trace_456", user_id="u1")
    logger.info("hello", api_key="super-secret", token_count=7)
    clear_request_context()

    output = capsys.readouterr().out.strip()
    payload = json.loads(output)

    assert payload["event"] == "hello"
    assert payload["request_id"] == "req_123"
    assert payload["trace_id"] == "trace_456"
    assert payload["user_id"] == "u1"
    assert payload["api_key"] == "***"
    assert payload["token_count"] == 7
    assert payload["service"] == "yagin-rag"
    assert payload["environment"] == "dev"
    assert "super-secret" not in output


def test_level_filtering(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="WARNING", json_logs=True, force=True)
    logger = get_logger("test.level")

    logger.info("should-not-appear")
    assert capsys.readouterr().out == ""

    logger.warning("should-appear")
    assert "should-appear" in capsys.readouterr().out


def test_request_context_helpers() -> None:
    bind_request_context("req_1", trace_id="trace_1", tenant_id="acme")

    assert get_request_context() == {
        "request_id": "req_1",
        "trace_id": "trace_1",
        "tenant_id": "acme",
    }

    clear_request_context()

    assert get_request_context() == {}
