"""Tiện ích bảo mật không phụ thuộc framework.

Bao gồm: hash/verify token, sanitize tên file, chặn path traversal và kiểm tra
URL outbound cơ bản (SSRF). Lưu ý: kiểm tra SSRF ở đây chỉ dựa trên host/IP
literal; tầng loader phải resolve DNS và kiểm tra lại IP thực tế trước khi gọi.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from rag.core.exceptions import ValidationError

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_FILENAME_CHARS = re.compile(r"[^\w.\- ]", re.UNICODE)
_ALLOWED_SCHEMES = frozenset({"http", "https"})
_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
    }
)
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def generate_request_id(prefix: str = "req") -> str:
    """Sinh ID ngắn, an toàn để đưa vào log/header."""
    return f"{prefix}_{uuid.uuid4().hex}"


def hash_token(token: str) -> str:
    """SHA-256 hex của token (dùng để lưu API key, không lưu plaintext)."""
    if not token:
        raise ValidationError("Token không được rỗng.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token_hash(token: str, expected_hash: str) -> bool:
    """So sánh token với hash theo cách chống timing attack."""
    if not token or not expected_hash:
        return False
    return hmac.compare_digest(hash_token(token).lower(), expected_hash.lower())


def mask_secret(value: str, *, visible: int = 4) -> str:
    """Mask secret để log/debug, giữ tối đa ``visible`` ký tự hai đầu."""
    if visible < 0:
        raise ValueError("visible phải >= 0")
    if not value:
        return ""
    if visible == 0:
        return "*" * len(value)
    if len(value) <= visible * 2:
        return "*" * len(value)
    return f"{value[:visible]}{'*' * (len(value) - visible * 2)}{value[-visible:]}"


def sanitize_filename(
    filename: str,
    *,
    max_length: int = 255,
    fallback: str = "file",
) -> str:
    """Chuẩn hoá tên file, loại bỏ path traversal và ký tự điều khiển."""
    if max_length < 1:
        raise ValueError("max_length phải >= 1")

    # Cả separator Windows và POSIX đều không được phép đi qua.
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    basename = unicodedata.normalize("NFC", basename)
    basename = _CONTROL_CHARS.sub("", basename)
    basename = _UNSAFE_FILENAME_CHARS.sub("_", basename).strip().strip(".")
    basename = re.sub(r"\s+", " ", basename)

    if not basename or basename in {".", ".."}:
        basename = fallback

    stem = Path(basename).stem
    if stem.upper() in _WINDOWS_RESERVED_NAMES:
        basename = f"_{basename}"

    if len(basename) > max_length:
        suffix = Path(basename).suffix[:20]
        keep = max(1, max_length - len(suffix))
        basename = f"{basename[:keep]}{suffix}"

    return basename


def ensure_within_directory(path: str | Path, root: str | Path) -> Path:
    """Resolve ``path`` và đảm bảo nó nằm trong ``root``."""
    root_path = Path(root).expanduser().resolve()
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = root_path / candidate
    resolved = candidate.resolve()

    try:
        resolved.relative_to(root_path)
    except ValueError as exc:
        raise ValidationError(
            "Đường dẫn nằm ngoài thư mục cho phép.",
            details={"path": str(path), "root": str(root_path)},
            cause=exc,
        ) from exc
    return resolved


def _is_blocked_host(host: str) -> bool:
    normalized = host.strip().strip("[]").lower().rstrip(".")
    if normalized in _BLOCKED_HOSTS:
        return True

    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        return (
            normalized.endswith(".local")
            or normalized.endswith(".internal")
            or normalized.endswith(".localhost")
        )

    return any(
        (
            address.is_private,
            address.is_loopback,
            address.is_link_local,
            address.is_reserved,
            address.is_multicast,
            address.is_unspecified,
        )
    )


def validate_outbound_url(
    url: str,
    *,
    allowed_schemes: frozenset[str] = _ALLOWED_SCHEMES,
    allow_private: bool = False,
) -> str:
    """Validate URL trước khi fetch để giảm rủi ro SSRF.

    Args:
        url: URL cần kiểm tra.
        allowed_schemes: Tập scheme được phép.
        allow_private: Cho phép host nội bộ (chỉ dùng cho môi trường tin cậy).

    Returns:
        URL gốc nếu hợp lệ.

    Raises:
        ValidationError: URL sai scheme, có credential, port sai hoặc host bị chặn.
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise ValidationError(
            "URL không hợp lệ.",
            details={"url": url},
            cause=exc,
        ) from exc

    scheme = parts.scheme.lower()
    if scheme not in allowed_schemes:
        raise ValidationError(
            "Scheme của URL không được phép.",
            details={"scheme": scheme, "allowed": sorted(allowed_schemes)},
        )

    host = parts.hostname
    if not host:
        raise ValidationError("URL thiếu host.", details={"url": url})
    if parts.username or parts.password:
        raise ValidationError(
            "URL không được chứa thông tin đăng nhập.",
            details={"host": host},
        )
    if port is not None and not 1 <= port <= 65535:
        raise ValidationError("Port của URL không hợp lệ.", details={"port": port})

    if not allow_private and _is_blocked_host(host):
        raise ValidationError(
            "URL trỏ tới địa chỉ nội bộ bị chặn.",
            details={"host": host},
        )

    return url


__all__ = [
    "ensure_within_directory",
    "generate_request_id",
    "hash_token",
    "mask_secret",
    "sanitize_filename",
    "validate_outbound_url",
    "verify_token_hash",
]
