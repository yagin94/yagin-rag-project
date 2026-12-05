from __future__ import annotations

import pytest

from rag.core.exceptions import (
    ConfigurationError,
    FileTooLargeError,
    NotFoundError,
    RagError,
    ValidationError,
    VectorStoreError,
)


def test_base_error_defaults() -> None:
    error = RagError()

    assert error.code == "INTERNAL_ERROR"
    assert error.status_code == 500
    assert str(error) == RagError.default_message


def test_to_dict_includes_request_id_and_details() -> None:
    error = NotFoundError("Không thấy tài liệu", details={"document_id": "doc_1"})

    payload = error.to_dict(request_id="req_1")

    assert payload == {
        "detail": "Không thấy tài liệu",
        "code": "NOT_FOUND",
        "request_id": "req_1",
        "details": {"document_id": "doc_1"},
    }


def test_to_dict_does_not_expose_cause() -> None:
    cause = RuntimeError("database password=secret")
    error = ConfigurationError("Cấu hình lỗi", cause=cause)

    payload = error.to_dict()

    assert "secret" not in str(payload)
    assert error.cause is cause


@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    [
        (ValidationError(), 422, "VALIDATION_ERROR"),
        (FileTooLargeError(), 413, "FILE_TOO_LARGE"),
        (VectorStoreError(), 503, "VECTOR_STORE_ERROR"),
    ],
)
def test_subclass_http_mapping(error: RagError, status_code: int, code: str) -> None:
    assert error.status_code == status_code
    assert error.code == code
    assert error.to_dict()["code"] == code


def test_repr_is_compact() -> None:
    assert repr(NotFoundError("missing")) == "NotFoundError(code='NOT_FOUND', message='missing')"
