"""Model nghiệp vụ cốt lõi của hệ thống RAG.

Quy ước:

- Tất cả model là immutable (``frozen=True``) và từ chối field lạ.
- Nội dung nhạy cảm/lớn (text, bytes, query, quote) đặt ``repr=False`` để
  không vô tình lọt vào log.
- Model ở đây không import thư viện hạ tầng (SQLAlchemy, Qdrant, OpenAI...).
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Identifier = Annotated[str, Field(min_length=1, max_length=128)]
Sha256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def utc_now() -> datetime:
    return datetime.now(UTC)


class DomainModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


class DocumentStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    DELETED = "deleted"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RetrievalMode(StrEnum):
    DENSE = "dense"
    SPARSE = "sparse"
    HYBRID = "hybrid"


class RetrieverType(StrEnum):
    DENSE = "dense"
    SPARSE = "sparse"
    FUSION = "fusion"
    RERANK = "rerank"


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class FinishReason(StrEnum):
    STOP = "stop"
    LENGTH = "length"
    CONTENT_FILTER = "content_filter"
    ERROR = "error"


class RawDocument(DomainModel):
    """Tài liệu thô vừa load, trước khi parse."""

    source: str = Field(min_length=1)
    mime_type: str = Field(min_length=1)
    data: bytes = Field(repr=False)
    filename: str | None = None
    fetched_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def size_bytes(self) -> int:
        return len(self.data)


class Section(DomainModel):
    """Heading/section với offset ký tự trong text đã parse."""

    title: str = Field(min_length=1)
    level: int = Field(default=1, ge=0)
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)

    @model_validator(mode="after")
    def _validate_range(self) -> Section:
        if self.char_end < self.char_start:
            raise ValueError("char_end phải lớn hơn hoặc bằng char_start")
        return self


class Table(DomainModel):
    markdown: str = Field(min_length=1, repr=False)
    page: int | None = Field(default=None, ge=1)
    caption: str | None = None


class ParsedDocument(DomainModel):
    """Tài liệu đã parse, sẵn sàng để chunk."""

    document_id: Identifier
    tenant_id: Identifier
    source: str = Field(min_length=1)
    title: str | None = None
    text: str = Field(min_length=1, repr=False)
    language: str | None = None
    sections: list[Section] = Field(default_factory=list)
    tables: list[Table] = Field(default_factory=list)
    page_count: int = Field(default=0, ge=0)
    content_hash: Sha256
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _validate_sections(self) -> ParsedDocument:
        text_length = len(self.text)
        for section in self.sections:
            if section.char_end > text_length:
                raise ValueError("Section vượt quá độ dài văn bản")
        return self


class Chunk(DomainModel):
    """Đơn vị nội dung được embed và index."""

    chunk_id: Identifier
    document_id: Identifier
    tenant_id: Identifier
    chunk_index: int = Field(ge=0)
    content: str = Field(min_length=1, repr=False)
    content_hash: Sha256
    source: str = Field(min_length=1)
    page: int | None = Field(default=None, ge=1)
    section: str | None = None
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)
    token_count: int = Field(ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_range(self) -> Chunk:
        if self.char_end < self.char_start:
            raise ValueError("char_end phải lớn hơn hoặc bằng char_start")
        return self


class RetrievedChunk(DomainModel):
    chunk: Chunk
    score: float = Field(ge=0.0)
    retriever: RetrieverType
    rank: int = Field(ge=1)
    raw_score: float | None = None


class Citation(DomainModel):
    """Ánh xạ ``[index]`` trong câu trả lời tới chunk nguồn."""

    index: int = Field(ge=1)
    chunk_id: Identifier
    document_id: Identifier
    source: str = Field(min_length=1)
    page: int | None = Field(default=None, ge=1)
    section: str | None = None
    quote: str | None = Field(default=None, repr=False)


class TokenUsage(DomainModel):
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class Message(DomainModel):
    role: MessageRole
    content: str = Field(min_length=1, repr=False)


class LLMResponse(DomainModel):
    text: str = Field(min_length=1, repr=False)
    model: str = Field(min_length=1)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    finish_reason: FinishReason = FinishReason.STOP
    latency_ms: float = Field(default=0.0, ge=0.0)


class Answer(DomainModel):
    text: str = Field(min_length=1, repr=False)
    citations: list[Citation] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    low_confidence: bool = False
    model: str | None = None
    finish_reason: FinishReason | None = None

    @model_validator(mode="after")
    def _validate_citation_indexes(self) -> Answer:
        indexes = [citation.index for citation in self.citations]
        if len(indexes) != len(set(indexes)):
            raise ValueError("Citation index bị trùng")
        return self


class SearchFilter(DomainModel):
    """Filter metadata; ``tenant_id`` là bắt buộc để tránh rò rỉ dữ liệu."""

    tenant_id: Identifier
    document_ids: list[Identifier] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    language: str | None = None
    source_prefix: str | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None

    @field_validator("document_ids", "tags")
    @classmethod
    def _dedupe(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _validate_dates(self) -> SearchFilter:
        if (
            self.created_after is not None
            and self.created_before is not None
            and self.created_before < self.created_after
        ):
            raise ValueError("created_before phải sau created_after")
        return self


class Query(DomainModel):
    text: str = Field(min_length=1, max_length=10_000, repr=False)
    filters: SearchFilter | None = None
    top_k: int | None = Field(default=None, ge=1)
    top_n: int | None = Field(default=None, ge=1)
    language: Literal["auto", "vi", "en"] | None = None
    stream: bool = False

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Query không được rỗng")
        return stripped

    @model_validator(mode="after")
    def _validate_top_n(self) -> Query:
        if self.top_k is not None and self.top_n is not None and self.top_n > self.top_k:
            raise ValueError("top_n không được lớn hơn top_k")
        return self


class PromptTemplate(DomainModel):
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    template: str = Field(min_length=1, repr=False)
    variables: list[str] = Field(default_factory=list)
    description: str | None = None

    @field_validator("variables")
    @classmethod
    def _validate_variables(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("variables bị trùng")
        return value

    @model_validator(mode="after")
    def _validate_placeholders(self) -> PromptTemplate:
        for variable in self.variables:
            if "{" + variable + "}" not in self.template:
                raise ValueError(f"Template thiếu placeholder {{{variable}}}")
        return self


class Document(DomainModel):
    """Metadata tài liệu lưu trong PostgreSQL."""

    document_id: Identifier
    tenant_id: Identifier
    source: str = Field(min_length=1)
    title: str | None = None
    mime_type: str | None = None
    content_hash: Sha256
    status: DocumentStatus = DocumentStatus.PENDING
    chunk_count: int = Field(default=0, ge=0)
    page_count: int = Field(default=0, ge=0)
    size_bytes: int = Field(default=0, ge=0)
    language: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _validate_timestamps(self) -> Document:
        if self.updated_at < self.created_at:
            raise ValueError("updated_at phải sau created_at")
        return self


class IngestionError(DomainModel):
    source: str = Field(min_length=1)
    stage: str = Field(min_length=1)
    message: str = Field(min_length=1)
    code: str = "INGESTION_ERROR"


class IngestionReport(DomainModel):
    job_id: Identifier
    tenant_id: Identifier
    total: int = Field(ge=0)
    succeeded: int = Field(ge=0)
    skipped: int = Field(ge=0)
    failed: int = Field(ge=0)
    errors: list[IngestionError] = Field(default_factory=list)
    duration_ms: int = Field(default=0, ge=0)
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @model_validator(mode="after")
    def _validate_totals(self) -> IngestionReport:
        if self.total != self.succeeded + self.skipped + self.failed:
            raise ValueError("total phải bằng succeeded + skipped + failed")
        if (
            self.started_at is not None
            and self.finished_at is not None
            and self.finished_at < self.started_at
        ):
            raise ValueError("finished_at phải sau started_at")
        return self

    @property
    def success_rate(self) -> float:
        if self.total == 0:
            return 0.0
        return (self.succeeded + self.skipped) / self.total


class IngestionJob(DomainModel):
    job_id: Identifier
    tenant_id: Identifier
    document_id: Identifier | None = None
    status: JobStatus = JobStatus.QUEUED
    report: IngestionReport | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _validate_timestamps(self) -> IngestionJob:
        if self.updated_at < self.created_at:
            raise ValueError("updated_at phải sau created_at")
        return self


__all__ = [
    "Answer",
    "Chunk",
    "Citation",
    "Document",
    "DocumentStatus",
    "FinishReason",
    "IngestionError",
    "IngestionJob",
    "IngestionReport",
    "JobStatus",
    "LLMResponse",
    "Message",
    "MessageRole",
    "ParsedDocument",
    "PromptTemplate",
    "Query",
    "RawDocument",
    "RetrievalMode",
    "RetrievedChunk",
    "RetrieverType",
    "SearchFilter",
    "Section",
    "Table",
    "TokenUsage",
]
