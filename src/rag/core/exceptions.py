"""Hệ thống exception của dự án.

Mọi lỗi nghiệp vụ phải kế thừa :class:`RagError` để tầng API/CLI map được
thành HTTP status và error code thống nhất. Không serialize ``cause`` ra
response để tránh lộ thông tin nội bộ.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar


class RagError(Exception):
    """Base exception cho toàn bộ hệ thống."""

    code: ClassVar[str] = "INTERNAL_ERROR"
    status_code: ClassVar[int] = 500
    default_message: ClassVar[str] = "Đã xảy ra lỗi không mong đợi."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Mapping[str, Any] | None = None,
        cause: BaseException | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details: dict[str, Any] | None = dict(details) if details else None
        self.cause = cause
        super().__init__(self.message)

    def to_dict(self, *, request_id: str | None = None) -> dict[str, Any]:
        """Chuyển lỗi thành payload an toàn để trả về client."""
        payload: dict[str, Any] = {"detail": self.message, "code": self.code}
        if request_id:
            payload["request_id"] = request_id
        if self.details:
            payload["details"] = self.details
        return payload

    def __repr__(self) -> str:
        return f"{type(self).__name__}(code={self.code!r}, message={self.message!r})"


class ConfigurationError(RagError):
    code = "CONFIGURATION_ERROR"
    status_code = 500
    default_message = "Cấu hình hệ thống không hợp lệ."


class ValidationError(RagError):
    code = "VALIDATION_ERROR"
    status_code = 422
    default_message = "Dữ liệu đầu vào không hợp lệ."


class NotFoundError(RagError):
    code = "NOT_FOUND"
    status_code = 404
    default_message = "Không tìm thấy tài nguyên."


class ConflictError(RagError):
    code = "CONFLICT"
    status_code = 409
    default_message = "Tài nguyên đang ở trạng thái xung đột."


class UnauthorizedError(RagError):
    code = "UNAUTHORIZED"
    status_code = 401
    default_message = "Chưa xác thực."


class ForbiddenError(RagError):
    code = "FORBIDDEN"
    status_code = 403
    default_message = "Không có quyền truy cập tài nguyên này."


class RateLimitError(RagError):
    code = "RATE_LIMITED"
    status_code = 429
    default_message = "Đã vượt quá giới hạn yêu cầu."


class DependencyUnavailableError(RagError):
    code = "DEPENDENCY_UNAVAILABLE"
    status_code = 503
    default_message = "Dịch vụ phụ thuộc tạm thời không khả dụng."


class IngestionError(RagError):
    code = "INGESTION_ERROR"
    status_code = 500
    default_message = "Nạp tài liệu thất bại."


class UnsupportedFormatError(IngestionError):
    code = "UNSUPPORTED_FORMAT"
    status_code = 415
    default_message = "Định dạng tài liệu không được hỗ trợ."


class FileTooLargeError(IngestionError):
    code = "FILE_TOO_LARGE"
    status_code = 413
    default_message = "Tài liệu vượt quá kích thước cho phép."


class ParseError(IngestionError):
    code = "PARSE_ERROR"
    status_code = 422
    default_message = "Không thể phân tích nội dung tài liệu."


class RetrievalError(RagError):
    code = "RETRIEVAL_ERROR"
    status_code = 500
    default_message = "Truy xuất tài liệu thất bại."


class EmbeddingError(RagError):
    code = "EMBEDDING_ERROR"
    status_code = 500
    default_message = "Tạo embedding thất bại."


class VectorStoreError(RagError):
    code = "VECTOR_STORE_ERROR"
    status_code = 503
    default_message = "Vector store không khả dụng."


class LLMError(RagError):
    code = "LLM_ERROR"
    status_code = 502
    default_message = "Mô hình ngôn ngữ trả về lỗi."


class GenerationError(RagError):
    code = "GENERATION_ERROR"
    status_code = 500
    default_message = "Sinh câu trả lời thất bại."


class CitationError(RagError):
    code = "CITATION_ERROR"
    status_code = 500
    default_message = "Không thể ánh xạ trích dẫn."


class PromptError(RagError):
    code = "PROMPT_ERROR"
    status_code = 500
    default_message = "Prompt không hợp lệ hoặc thiếu biến."


class StorageError(RagError):
    code = "STORAGE_ERROR"
    status_code = 500
    default_message = "Lưu trữ dữ liệu thất bại."


__all__ = [
    "CitationError",
    "ConfigurationError",
    "ConflictError",
    "DependencyUnavailableError",
    "EmbeddingError",
    "FileTooLargeError",
    "ForbiddenError",
    "GenerationError",
    "IngestionError",
    "LLMError",
    "NotFoundError",
    "ParseError",
    "PromptError",
    "RagError",
    "RateLimitError",
    "RetrievalError",
    "StorageError",
    "UnauthorizedError",
    "UnsupportedFormatError",
    "ValidationError",
    "VectorStoreError",
]
