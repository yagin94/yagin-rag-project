"""Ports (Protocol) cho mọi dependency hạ tầng.

Business logic trong ``services/`` chỉ phụ thuộc các Protocol này. Adapter
(Qdrant, OpenAI, PostgreSQL...) implement chúng và được inject từ factory.

Quy ước:

- I/O là ``async``; xử lý CPU thuần (chunking) có thể là ``def``.
- Mọi method nhận/trả domain model, không nhận SDK object.
- Filter tìm kiếm luôn kèm ``tenant_id`` để đảm bảo isolation.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any, Protocol, runtime_checkable

from rag.domain.models import (
    Chunk,
    Document,
    DocumentStatus,
    IngestionJob,
    LLMResponse,
    Message,
    ParsedDocument,
    PromptTemplate,
    Query,
    RawDocument,
    RetrievedChunk,
    SearchFilter,
)


@runtime_checkable
class DocumentLoader(Protocol):
    """Load file/URL thành :class:`RawDocument`."""

    @property
    def supported_extensions(self) -> frozenset[str]: ...

    async def load(
        self,
        source: str,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> RawDocument: ...


@runtime_checkable
class Parser(Protocol):
    """Parse ``RawDocument`` thành text + cấu trúc."""

    @property
    def name(self) -> str: ...

    async def parse(self, document: RawDocument) -> ParsedDocument: ...


@runtime_checkable
class Chunker(Protocol):
    """Chia ``ParsedDocument`` thành các chunk (CPU-bound, sync)."""

    @property
    def name(self) -> str: ...

    def chunk(self, document: ParsedDocument) -> list[Chunk]: ...


@runtime_checkable
class Embedder(Protocol):
    """Tạo vector embedding cho text và query."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


@runtime_checkable
class EmbeddingCache(Protocol):
    """Cache vector theo key (thường là content hash + model)."""

    async def get(self, key: str) -> list[float] | None: ...

    async def set(self, key: str, vector: Sequence[float]) -> None: ...


@runtime_checkable
class VectorStore(Protocol):
    """Lưu trữ và tìm kiếm vector dense."""

    @property
    def name(self) -> str: ...

    async def ensure_collection(self, dimension: int) -> None: ...

    async def upsert(
        self,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
    ) -> None: ...

    async def search(
        self,
        vector: Sequence[float],
        *,
        top_k: int,
        filters: SearchFilter,
    ) -> list[RetrievedChunk]: ...

    async def delete_by_document(self, document_id: str, *, tenant_id: str) -> int: ...

    async def count(self, *, tenant_id: str | None = None) -> int: ...

    async def health(self) -> bool: ...


@runtime_checkable
class SparseRetriever(Protocol):
    """Tìm kiếm sparse (BM25 hoặc sparse vector)."""

    @property
    def name(self) -> str: ...

    async def search(
        self,
        query: str,
        *,
        top_k: int,
        filters: SearchFilter,
    ) -> list[RetrievedChunk]: ...


@runtime_checkable
class Retriever(Protocol):
    """Retriever tổng hợp (dense, sparse hoặc hybrid)."""

    @property
    def name(self) -> str: ...

    async def retrieve(self, query: Query) -> list[RetrievedChunk]: ...


@runtime_checkable
class Reranker(Protocol):
    """Xếp hạng lại candidate chunks theo độ liên quan."""

    @property
    def name(self) -> str: ...

    async def rerank(
        self,
        query: str,
        candidates: Sequence[RetrievedChunk],
        *,
        top_n: int,
    ) -> list[RetrievedChunk]: ...


@runtime_checkable
class LLM(Protocol):
    """Provider LLM bất đồng bộ, hỗ trợ complete và streaming."""

    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse: ...

    def stream(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]: ...


@runtime_checkable
class PromptProvider(Protocol):
    """Đọc prompt template đã version hoá."""

    def get(self, name: str, *, version: str | None = None) -> PromptTemplate: ...


@runtime_checkable
class DocumentRepository(Protocol):
    """Lưu metadata tài liệu trong DB."""

    async def save(self, document: Document) -> None: ...

    async def get(self, document_id: str, *, tenant_id: str) -> Document | None: ...

    async def get_by_hash(
        self,
        content_hash: str,
        *,
        tenant_id: str,
    ) -> Document | None: ...

    async def list(
        self,
        *,
        tenant_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Document], int]: ...

    async def set_status(
        self,
        document_id: str,
        *,
        tenant_id: str,
        status: DocumentStatus,
        chunk_count: int | None = None,
    ) -> None: ...

    async def delete(self, document_id: str, *, tenant_id: str) -> bool: ...


@runtime_checkable
class ChunkRepository(Protocol):
    """Lưu metadata chunk trong DB (vector nằm ở vector store)."""

    async def save_many(self, chunks: Sequence[Chunk]) -> None: ...

    async def list_by_document(
        self,
        document_id: str,
        *,
        tenant_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Chunk], int]: ...

    async def delete_by_document(self, document_id: str, *, tenant_id: str) -> int: ...


@runtime_checkable
class IngestionJobRepository(Protocol):
    async def save(self, job: IngestionJob) -> None: ...

    async def get(self, job_id: str, *, tenant_id: str) -> IngestionJob | None: ...


@runtime_checkable
class TaskQueue(Protocol):
    """Hàng đợi cho ingestion bất đồng bộ."""

    async def enqueue_ingestion(self, job_id: str) -> None: ...


__all__ = [
    "LLM",
    "ChunkRepository",
    "Chunker",
    "DocumentLoader",
    "DocumentRepository",
    "Embedder",
    "EmbeddingCache",
    "IngestionJobRepository",
    "Parser",
    "PromptProvider",
    "Reranker",
    "Retriever",
    "SparseRetriever",
    "TaskQueue",
    "VectorStore",
]
