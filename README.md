# Yagin RAG

Hệ thống **Retrieval-Augmented Generation** cấp production viết bằng Python: ingestion đa định dạng, hybrid retrieval, reranking, generation có trích dẫn, evaluation và observability.

> **Trạng thái:** 🏗️ Skeleton — cấu trúc, config và tài liệu đã sẵn sàng; các module trong `src/rag/` đang chờ implement.
> Đọc [`AGENTS.md`](./AGENTS.md) và [`RULES.md`](./RULES.md) trước khi đóng góp.

---

## Tính năng

| Nhóm | Nội dung |
|---|---|
| Ingestion | PDF, HTML, Markdown, DOCX, TXT, CSV, web; OCR (tuỳ chọn); chunk theo cấu trúc; idempotent theo `content_hash` |
| Retrieval | Dense + BM25, hybrid fusion (RRF), metadata filter, query rewriting |
| Reranking | Cross-encoder, Cohere, LLM reranker (tuỳ chọn) |
| Generation | Prompt versioned, streaming, citations `[n]`, guardrails, fallback "không tìm thấy" |
| Evaluation | Recall@K, MRR, nDCG@K, faithfulness, answer relevancy, context precision/recall |
| API | FastAPI `/api/v1`, async ingest (202 + job), health/readiness, rate limit |
| CLI | `rag ingest`, `rag query`, `rag eval`, `rag serve` |
| Hạ tầng | PostgreSQL + Qdrant + Redis, Celery worker, Docker Compose, K8s/Helm |
| Observability | structlog, OpenTelemetry, Prometheus, Langfuse, audit log |

---

## Kiến trúc

```text
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│  Loaders    │ ──► │   Parsers    │ ──► │  Chunkers   │ ──► │  Embeddings  │
└─────────────┘     └──────────────┘     └─────────────┘     └──────┬───────┘
                                                                     │
                                              ┌──────────────────────▼───────┐
                                              │  Qdrant / pgvector + Postgres │
                                              └──────────────────────▲───────┘
                                                                     │
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌───────┴──────┐
│  Answer +   │ ◄── │  Generation  │ ◄── │  Reranker   │ ◄── │  Hybrid      │
│  Citations  │     │  + Guardrails│     │  (optional) │     │  Retrieval   │
└─────────────┘     └──────────────┘     └─────────────┘     └──────────────┘
```

Chi tiết: [`docs/architecture.md`](./docs/architecture.md) · Luồng dữ liệu: [`docs/data-flow.md`](./docs/data-flow.md)

---

## Cấu trúc repo

```text
.
├── AGENTS.md / RULES.md      # Hướng dẫn agent & quy tắc code
├── configs/                  # Config theo môi trường + prompt YAML
├── data/                     # Dữ liệu local (không commit nội dung)
├── docs/                     # Architecture, ADR, runbook, API
├── src/rag/                  # Mã nguồn (src layout)
│   ├── api/ core/ domain/
│   ├── ingestion/ embeddings/ vectorstore/
│   ├── retrieval/ reranking/ generation/ llm/
│   ├── evaluation/ observability/
│   ├── db/ services/ workers/ cli/ utils/
├── migrations/               # Alembic
├── tests/                    # unit / integration / e2e / load
├── scripts/                  # Script vận hành
├── notebooks/                # Khám phá dữ liệu
└── deploy/                   # k8s + Helm
```

---

## Quickstart

### Yêu cầu

- Python **3.12+**
- [uv](https://docs.astral.sh/uv/)
- Docker + Docker Compose (cho PostgreSQL, Qdrant, Redis)

### Cài đặt

```bash
git clone <repo-url> yagin-rag-project
cd yagin-rag-project

cp .env.example .env        # điền API key
uv sync --all-extras

# Hạ tầng local
make up
make migrate
```

### Chạy

```bash
# API (http://localhost:8000/docs)
make dev

# CLI
uv run rag ingest data/raw
uv run rag query "Tóm tắt tài liệu về ..."

# Worker (ingestion bất đồng bộ)
make worker

# Đánh giá
uv run rag eval --dataset data/eval/dataset.jsonl
```

### Test & chất lượng

```bash
make lint        # ruff check
make format      # ruff format
make typecheck   # mypy src
make test        # unit tests
make test-all    # unit + integration
make cov         # coverage
```

---

## Cấu hình

Thứ tự ưu tiên (thấp → cao):

1. Default trong `src/rag/core/config.py`
2. `configs/config.yaml`
3. `configs/config.{env}.yaml` (`RAG_ENV=dev|prod`)
4. Biến môi trường prefix `RAG__` (ví dụ `RAG__LLM__MODEL=gpt-4o-mini`)
5. CLI args

Xem [`configs/config.yaml`](./configs/config.yaml) và [`.env.example`](./.env.example).

---

## Tài liệu

- [Kiến trúc](docs/architecture.md)
- [Luồng dữ liệu](docs/data-flow.md)
- [API](docs/api.md)
- [Đánh giá chất lượng](docs/evaluation.md)
- [Triển khai](docs/deployment.md)
- [ADR](docs/adr/)
- [Runbook](docs/runbooks/)

---

## Roadmap

- [x] Khung dự án, config, tài liệu, CI, Docker
- [ ] `core/` + `domain/` (config, logging, ports, models)
- [ ] Ingestion pipeline (loaders, parsers, chunkers)
- [ ] Embeddings + vector store adapters
- [ ] Hybrid retrieval + reranking
- [ ] LLM adapters + generation + citations
- [ ] Services, API, CLI
- [ ] Evaluation suite + baseline report
- [ ] Observability, worker, production hardening

---

## License

MIT — xem [`LICENSE`](./LICENSE).
