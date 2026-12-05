from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError as PydanticValidationError

from rag.domain.models import (
    Answer,
    Chunk,
    Citation,
    Document,
    DocumentStatus,
    IngestionReport,
    ParsedDocument,
    PromptTemplate,
    Query,
    RawDocument,
    SearchFilter,
    Section,
    TokenUsage,
)

TENANT = "tenant-acme"
DOCUMENT = "doc-1"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "chunk_id": "chunk-1",
        "document_id": DOCUMENT,
        "tenant_id": TENANT,
        "chunk_index": 0,
        "content": "Nội dung chunk",
        "content_hash": digest("Nội dung chunk"),
        "source": "policy.pdf",
        "char_start": 0,
        "char_end": 13,
        "token_count": 3,
    }
    data.update(overrides)
    return data


def citation_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "index": 1,
        "chunk_id": "chunk-1",
        "document_id": DOCUMENT,
        "source": "policy.pdf",
    }
    data.update(overrides)
    return data


def test_chunk_is_frozen() -> None:
    chunk = Chunk(**chunk_data())

    with pytest.raises(PydanticValidationError):
        chunk.content = "changed"  # type: ignore[misc]


def test_chunk_rejects_invalid_hash() -> None:
    with pytest.raises(PydanticValidationError):
        Chunk(**chunk_data(content_hash="not-a-sha256"))


def test_chunk_rejects_invalid_range() -> None:
    with pytest.raises(PydanticValidationError):
        Chunk(**chunk_data(char_start=10, char_end=5))


def test_parsed_document_rejects_section_out_of_bounds() -> None:
    with pytest.raises(PydanticValidationError):
        ParsedDocument(
            document_id=DOCUMENT,
            tenant_id=TENANT,
            source="policy.pdf",
            text="short",
            content_hash=digest("short"),
            sections=[Section(title="Heading", char_start=0, char_end=100)],
        )


def test_parsed_document_accepts_valid_sections() -> None:
    document = ParsedDocument(
        document_id=DOCUMENT,
        tenant_id=TENANT,
        source="policy.pdf",
        text="hello world",
        content_hash=digest("hello world"),
        sections=[Section(title="Heading", char_start=0, char_end=5)],
    )

    assert document.sections[0].char_end == 5


def test_query_strips_whitespace() -> None:
    query = Query(text="  hoàn tiền?  ")

    assert query.text == "hoàn tiền?"


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_query_rejects_blank(text: str) -> None:
    with pytest.raises(PydanticValidationError):
        Query(text=text)


def test_query_rejects_top_n_greater_than_top_k() -> None:
    with pytest.raises(PydanticValidationError):
        Query(text="hello", top_k=3, top_n=5)


def test_search_filter_dedupes_and_validates_dates() -> None:
    now = datetime.now(UTC)
    filters = SearchFilter(
        tenant_id=TENANT,
        document_ids=["doc-1", "doc-1", "doc-2"],
        tags=["a", "a", "b"],
    )

    assert filters.document_ids == ["doc-1", "doc-2"]
    assert filters.tags == ["a", "b"]

    with pytest.raises(PydanticValidationError):
        SearchFilter(
            tenant_id=TENANT,
            created_after=now,
            created_before=now - timedelta(days=1),
        )


def test_search_filter_requires_tenant() -> None:
    with pytest.raises(PydanticValidationError):
        SearchFilter()  # type: ignore[call-arg]


def test_answer_rejects_duplicate_citation_indexes() -> None:
    with pytest.raises(PydanticValidationError):
        Answer(
            text="Câu trả lời",
            citations=[
                Citation(**citation_data(index=1)),
                Citation(**citation_data(index=1, chunk_id="chunk-2")),
            ],
        )


def test_token_usage_total() -> None:
    usage = TokenUsage(prompt_tokens=100, completion_tokens=25, cost_usd=0.001)

    assert usage.total_tokens == 125


def test_ingestion_report_totals_and_success_rate() -> None:
    report = IngestionReport(
        job_id="job-1",
        tenant_id=TENANT,
        total=10,
        succeeded=8,
        skipped=1,
        failed=1,
    )

    assert report.success_rate == 0.9

    with pytest.raises(PydanticValidationError):
        IngestionReport(
            job_id="job-1",
            tenant_id=TENANT,
            total=10,
            succeeded=8,
            skipped=0,
            failed=0,
        )


def test_document_rejects_invalid_timestamps() -> None:
    now = datetime.now(UTC)
    with pytest.raises(PydanticValidationError):
        Document(
            document_id=DOCUMENT,
            tenant_id=TENANT,
            source="policy.pdf",
            content_hash=digest("content"),
            status=DocumentStatus.INDEXED,
            created_at=now,
            updated_at=now - timedelta(seconds=1),
        )


def test_prompt_template_validates_placeholders() -> None:
    template = PromptTemplate(
        name="answer",
        version="v1",
        template="Question: {question}",
        variables=["question"],
    )
    assert template.name == "answer"

    with pytest.raises(PydanticValidationError):
        PromptTemplate(
            name="answer",
            version="v1",
            template="No placeholder",
            variables=["question"],
        )


def test_prompt_template_rejects_duplicate_variables() -> None:
    with pytest.raises(PydanticValidationError):
        PromptTemplate(
            name="answer",
            version="v1",
            template="{question} {question}",
            variables=["question", "question"],
        )


def test_sensitive_content_is_hidden_from_repr() -> None:
    raw = RawDocument(source="upload", mime_type="text/plain", data=b"super-secret-bytes")
    chunk = Chunk(**chunk_data(content="super-secret-content"))
    query = Query(text="super-secret-question")
    answer = Answer(text="super-secret-answer", citations=[Citation(**citation_data())])
    citation = Citation(**citation_data(quote="super-secret-quote"))

    representations = " ".join(map(repr, [raw, chunk, query, answer, citation]))

    assert "super-secret" not in representations
