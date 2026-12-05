from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from rag.domain.models import LLMResponse, Message, TokenUsage
from rag.domain.ports import LLM, Embedder, VectorStore


class FakeEmbedder:
    model_name = "fake-embedder"
    dimension = 3

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0, 2.0, 3.0] for _ in texts]

    async def embed_query(self, text: str) -> list[float]:
        return [1.0, 2.0, 3.0]


class FakeLLM:
    provider = "fake"
    model = "fake-model"

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        return LLMResponse(text="ok", model=self.model, usage=TokenUsage())

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        yield "ok"


class IncompleteEmbedder:
    dimension = 3


class FakeVectorStore:
    name = "fake-store"

    async def ensure_collection(self, dimension: int) -> None:
        return None

    async def upsert(self, chunks: Sequence[Any], vectors: Sequence[Sequence[float]]) -> None:
        return None

    async def search(
        self,
        vector: Sequence[float],
        *,
        top_k: int,
        filters: Any,
    ) -> list[Any]:
        return []

    async def delete_by_document(self, document_id: str, *, tenant_id: str) -> int:
        return 0

    async def count(self, *, tenant_id: str | None = None) -> int:
        return 0

    async def health(self) -> bool:
        return True


def test_embedder_protocol_is_structural() -> None:
    assert isinstance(FakeEmbedder(), Embedder)
    assert not isinstance(IncompleteEmbedder(), Embedder)


def test_llm_protocol_is_structural() -> None:
    assert isinstance(FakeLLM(), LLM)


def test_vector_store_protocol_is_structural() -> None:
    assert isinstance(FakeVectorStore(), VectorStore)
