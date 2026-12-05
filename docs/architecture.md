# Kiến trúc hệ thống

> Trạng thái: **skeleton** — tài liệu mô tả thiết kế đích; code sẽ được implement dần theo roadmap trong `AGENTS.md`.

## 1. Mục tiêu thiết kế

| Mục tiêu | Cách đạt được |
|---|---|
| Thay thế provider dễ dàng | Ports & Adapters: mọi SDK nằm sau Protocol |
| Chất lượng trả lời có kiểm chứng | Hybrid retrieval + rerank + citation bắt buộc + eval |
| Vận hành an toàn | Config validate sớm, health check, rate limit, audit log |
| Mở rộng theo chiều ngang | API stateless, worker tách riêng, vector store/DB bên ngoài |
| Debug được | Trace ID, structured log, retrieval score, eval report |

## 2. Sơ đồ tổng quát

```mermaid
flowchart LR
    subgraph Client
        UI[Web / Chat]
        CLI[CLI]
    end

    subgraph API["FastAPI (src/rag/api)"]
        R1[/ingest/]
        R2[/query/]
        R3[/documents/]
        R4[/health/]
    end

    subgraph Services["Use cases (src/rag/services)"]
        IS[IngestionService]
        RS[RetrievalService]
        GS[RagService]
        DS[DocumentService]
    end

    subgraph Domain["Domain (src/rag/domain)"]
        M[Models]
        P[Ports / Protocols]
    end

    subgraph Adapters
        L[Loaders + Parsers]
        C[Chunkers]
        E[Embedders]
        V[VectorStore]
        RR[Rerankers]
        LLM[LLM Providers]
    end

    subgraph Infra
        PG[(PostgreSQL)]
        QD[(Qdrant)]
        RD[(Redis)]
        OBS[OTel / Langfuse / Prometheus]
    end

    UI --> API
    CLI --> Services
    API --> Services
    IS --> L --> C
    IS --> E
    IS --> V
    IS --> PG
    IS -.job.-> RD
    RS --> E
    RS --> V
    RS --> RR
    GS --> RS
    GS --> LLM
    GS --> OBS
    DS --> PG
    V --> QD
```

## 3. Các lớp và trách nhiệm

### 3.1 `api/` — giao tiếp

- Chỉ validate request, gọi service, map response.
- Không chứa business logic, không gọi SDK.
- Router tách theo tài nguyên: `health`, `ingest`, `query`, `documents`, `feedback`.
- Middleware: request ID, logging, error envelope, CORS, rate limit.
- Schema Pydantic tách khỏi domain model.

### 3.2 `services/` — use case

- `IngestionService`: điều phối load → parse → chunk → embed → upsert; idempotent; trả `IngestionReport`.
- `RetrievalService`: rewrite (optional) → dense + sparse → fusion → filter → rerank → dedupe.
- `RagService`: retrieval + prompt build + generation + citation mapping + guardrails.
- `DocumentService`: CRUD metadata, liệt kê chunk, xoá document (cascade vector + DB).
- Service nhận dependency qua constructor (DI), không tự khởi tạo client.

### 3.3 `domain/` — lõi

- `models.py`: `Document`, `Chunk`, `RetrievedChunk`, `Citation`, `Answer`, `Query`, `IngestionReport`.
- `ports.py`: Protocol cho `DocumentLoader`, `Chunker`, `Embedder`, `VectorStore`, `Retriever`, `Reranker`, `LLM`, `DocumentRepository`, `JobQueue`.
- Không import thư viện hạ tầng trong domain (chỉ stdlib + pydantic).

### 3.4 Adapters

| Package | Protocol | Implementations |
|---|---|---|
| `ingestion/loaders` | `DocumentLoader` | pdf, html, markdown, docx, text, csv, web |
| `ingestion/parsers` | `Parser` | pdf, html, ocr |
| `ingestion/chunkers` | `Chunker` | recursive, semantic, sentence, table |
| `embeddings` | `Embedder` | openai, sentence_transformer, bge (+ cache decorator) |
| `vectorstore` | `VectorStore` | qdrant, pgvector, chroma |
| `retrieval` | `Retriever` | dense, sparse/bm25, hybrid |
| `reranking` | `Reranker` | cross_encoder, cohere, llm |
| `llm` | `LLM` | openai, anthropic, ollama |

Mỗi adapter:
- nhận config qua constructor,
- map lỗi SDK → exception của dự án,
- có timeout + retry,
- có test unit với mock HTTP/SDK.

### 3.5 `core/`

- `config.py`: Pydantic Settings, load YAML theo env, validate, expose singleton `get_settings()`.
- `logging.py`: cấu hình structlog, redaction, bind context (`request_id`, `trace_id`).
- `exceptions.py`: hierarchy lỗi.
- `security.py`: auth dependency, rate limit helper, input guards.
- `constants.py`: hằng số dùng chung.

### 3.6 `db/`

- SQLAlchemy 2.0 async, `AsyncSession` qua dependency.
- Bảng dự kiến: `documents`, `chunks` (metadata, không lưu vector nếu dùng Qdrant), `conversations`, `messages`, `feedback`, `ingestion_jobs`.
- Repository là nơi duy nhất viết query.
- Alembic migration trong `migrations/versions/`.

### 3.7 `workers/`

- Celery + Redis cho ingestion bất đồng bộ, re-index, cleanup.
- Task idempotent, có retry/backoff, ghi trạng thái vào `ingestion_jobs`.
- API trả `202` + `job_id`.

### 3.8 `observability/`

- OpenTelemetry trace cho mỗi request/job; span con cho retrieval, rerank, LLM.
- Prometheus metric (xem `RULES.md` mục 5).
- Langfuse cho prompt/response/cost (tuỳ chọn).
- Audit log bất biến cho hành động ingest/delete.

## 4. Luồng ingest

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant Q as Queue
    participant W as Worker
    participant P as Pipeline
    participant V as VectorStore
    participant D as Postgres

    C->>A: POST /api/v1/ingest (file/url)
    A->>D: tạo ingestion_job (queued)
    A->>Q: enqueue job_id
    A-->>C: 202 {job_id}
    Q->>W: consume
    W->>P: run(document)
    P->>P: load → parse → chunk
    P->>P: embed (batch, cache)
    P->>V: upsert chunks + vectors
    P->>D: lưu document/chunk metadata
    W->>D: cập nhật job (completed/failed)
    C->>A: GET /api/v1/ingest/{job_id}
    A-->>C: trạng thái + report
```

**Idempotency:** `document.content_hash` (SHA-256) quyết định skip/update. Chunk ID deterministic từ `document_id + chunk_index + content_hash`.

**Fail soft:** lỗi một file được ghi vào report; job vẫn `completed_with_errors` nếu `fail_fast=false`.

## 5. Luồng query

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant R as RetrievalService
    participant V as VectorStore
    participant RR as Reranker
    participant G as RagService
    participant L as LLM

    C->>A: POST /api/v1/query
    A->>R: retrieve(query, filters, top_k)
    R->>R: rewrite (optional)
    par dense
        R->>V: search(vector)
    and sparse
        R->>V: search(bm25)
    end
    R->>R: fusion (RRF) + dedupe + filter
    R->>RR: rerank(top_n)
    R-->>A: chunks + scores
    A->>G: generate(query, chunks)
    G->>L: prompt(system + context + question)
    L-->>G: answer
    G->>G: map citations [n] → chunk
    G-->>A: answer + citations + usage
    A-->>C: 200 response
```

**Fallback:** nếu không có chunk nào vượt ngưỡng → trả answer chuẩn "không tìm thấy", không gọi LLM (tiết kiệm chi phí), trừ khi `force_llm=true`.

## 6. Hợp đồng dữ liệu cốt lõi (dự kiến)

```python
class Chunk(BaseModel):
    chunk_id: str
    document_id: str
    content: str
    content_hash: str
    source: str
    page: int | None
    section: str | None
    char_start: int
    char_end: int
    token_count: int
    metadata: dict[str, Any]

class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float
    retriever: Literal["dense", "sparse", "fusion", "rerank"]
    rank: int

class Citation(BaseModel):
    index: int              # [n] trong câu trả lời
    chunk_id: str
    document_id: str
    source: str
    page: int | None
    quote: str | None

class Answer(BaseModel):
    text: str
    citations: list[Citation]
    usage: Usage
    low_confidence: bool
```

## 7. Quyết định & trade-off

| Quyết định | Lý do | Hệ quả |
|---|---|---|
| Qdrant mặc định | Hybrid + filter + payload mạnh, self-host dễ | Cần thêm service; pgvector là fallback |
| Hybrid retrieval mặc định | Tăng recall cho thuật ngữ hiếm/tên riêng | Tốn 2 lần search; cần fusion chuẩn |
| Citation bắt buộc | Chống hallucination, tăng tin cậy | Cần map chunk chính xác; xử lý thiếu citation |
| Prompt trong YAML | Versioned, A/B test, không cần deploy code | Cần loader + validate biến |
| Celery cho ingest | Tách tải nặng khỏi API, retry được | Thêm Redis; cần monitoring worker |
| PostgreSQL metadata | Transaction, query linh hoạt, quen thuộc | Đồng bộ DB ↔ vector store cần cơ chế bù |

Các quyết định lớn phải được ghi thành ADR trong `docs/adr/`.

## 8. Bảo mật nhiều tenant (dự kiến)

- Mọi bảng/chunk có `tenant_id`.
- Filter `tenant_id` được inject ở tầng service, không tin client.
- Vector payload có `tenant_id`; query luôn kèm filter.
- API key/JWT map → tenant; audit mọi truy cập tài liệu.
- Giới hạn upload (size, extension, page count, URL SSRF).

## 9. Điểm mở rộng

- Thêm modality (ảnh, audio): loader/parser mới, giữ nguyên chunk + citation.
- GraphRAG: thêm retriever mới implement `Retriever`, không đổi `RagService`.
- Agentic RAG: thêm bước planning trước retrieval, dùng chung port.
- Multi-index: `collection` theo tenant/domain, chọn qua config/filter.
