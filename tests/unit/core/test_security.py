from __future__ import annotations

from pathlib import Path

import pytest

from rag.core.exceptions import ValidationError
from rag.core.security import (
    ensure_within_directory,
    generate_request_id,
    hash_token,
    mask_secret,
    sanitize_filename,
    validate_outbound_url,
    verify_token_hash,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd", "passwd"),
        ("..\\..\\windows\\system32\\cmd.exe", "cmd.exe"),
        ("báo cáo tài chính.pdf", "báo cáo tài chính.pdf"),
        ("file\x00name.txt", "filename.txt"),
        ("CON.txt", "_CON.txt"),
        ("...", "file"),
        ("", "file"),
    ],
)
def test_sanitize_filename(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_sanitize_filename_truncates_safely() -> None:
    result = sanitize_filename("a" * 300 + ".pdf", max_length=40)

    assert len(result) <= 40
    assert result.endswith(".pdf")


def test_sanitize_filename_rejects_bad_max_length() -> None:
    with pytest.raises(ValueError, match="max_length"):
        sanitize_filename("a.txt", max_length=0)


def test_ensure_within_directory_allows_nested_path(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b.txt"
    nested.parent.mkdir()

    assert ensure_within_directory("a/b.txt", tmp_path) == nested.resolve()


def test_ensure_within_directory_blocks_traversal(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        ensure_within_directory("../outside.txt", tmp_path / "root")


def test_ensure_within_directory_blocks_absolute_outside(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        ensure_within_directory("/etc/passwd", tmp_path)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/doc",
        "http://example.com:8080/path?q=1",
        "https://sub.example.org",
    ],
)
def test_validate_outbound_url_allows_public(url: str) -> None:
    assert validate_outbound_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8000",
        "http://10.0.0.5",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "http://metadata.google.internal/",
        "http://service.internal/",
        "http://printer.local/",
    ],
)
def test_validate_outbound_url_blocks_private_hosts(url: str) -> None:
    with pytest.raises(ValidationError):
        validate_outbound_url(url)


def test_validate_outbound_url_allow_private_flag() -> None:
    assert validate_outbound_url("http://localhost:8080", allow_private=True)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "file:///etc/passwd",
        "not-a-url",
        "http://user:pass@example.com",
        "http://example.com:99999",
    ],
)
def test_validate_outbound_url_rejects_invalid(url: str) -> None:
    with pytest.raises(ValidationError):
        validate_outbound_url(url)


def test_hash_and_verify_token() -> None:
    token = "secret-token"
    digest = hash_token(token)

    assert len(digest) == 64
    assert verify_token_hash(token, digest) is True
    assert verify_token_hash(token, digest.upper()) is True
    assert verify_token_hash("wrong", digest) is False
    assert verify_token_hash("", digest) is False
    assert verify_token_hash(token, "") is False


def test_hash_token_rejects_empty() -> None:
    with pytest.raises(ValidationError):
        hash_token("")


@pytest.mark.parametrize(
    ("value", "visible", "expected"),
    [
        ("supersecret", 4, "supe***cret"),
        ("abc", 2, "***"),
        ("", 4, ""),
        ("abcdefgh", 0, "********"),
    ],
)
def test_mask_secret(value: str, visible: int, expected: str) -> None:
    assert mask_secret(value, visible=visible) == expected


def test_generate_request_id() -> None:
    first = generate_request_id()
    second = generate_request_id("job")

    assert first.startswith("req_")
    assert second.startswith("job_")
    assert first != second
