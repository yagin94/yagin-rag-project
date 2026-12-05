# AGENTS.md — Hướng dẫn cho AI Agent & Contributor

> File này là **nguồn sự thật duy nhất** về cách làm việc trong repo.
> Mọi agent (Claude, GPT, Cursor, Copilot, OpenCode…) phải đọc file này **và** [`RULES.md`](./RULES.md) trước khi viết bất kỳ dòng code nào.
> Nếu hướng dẫn trong file này xung đột với yêu cầu tức thời của người dùng, **hỏi lại** thay vì tự suy diễn.

---

## 1. Tổng quan dự án

**Yagin RAG** là một hệ thống Retrieval-Augmented Generation cấp production, viết bằng Python, phục vụ:

- **Ingestion**: nạp tài liệu đa định dạng (PDF, HTML, Markdown, DOCX, TXT, CSV, web) → parse → chunk → embed → index.
- **Retrieval**: tìm kiếm hybrid (dense + sparse/BM25), lọc metadata, hợp nhất kết quả, rerank.
- **Generation**: sinh câu trả lời có trích dẫn (citations), guardrails, streaming.
- **Evaluation**: đo chất lượng retrieval & generation (Recall@K, MRR, nDCG, faithfulness, answer relevancy…).
- **Observability**: tracing, metrics, audit log, feedback loop.
- **API/CLI**: FastAPI + Typer, có health check, versioning, rate limit.

Mục tiêu chất lượng: **correctness > clarity > performance > cleverness**. Code phải chạy được, có test, có kiểu dữ liệu rõ ràng, và có thể thay thế từng adapter (vector DB, LLM, embedding model) mà không sửa business logic.

---

## 2. Tech stack

| Lớp | Công nghệ mặc định | Ghi chú |
|---|---|---|
| Ngôn ngữ | Python **3.12+** | Bắt buộc type hints |
| Package manager | **uv** | `uv sync`, `uv run` |
| API | FastAPI + Uvicorn | async-first |
| CLI | Typer + Rich | entrypoint `rag` |
| Config | Pydantic Settings + YAML | env prefix `RAG__` |
| Validation | Pydantic v2 | |
| Logging | structlog (JSON ở prod) | |
| DB metadata | PostgreSQL + SQLAlchemy 2.0 async | Alembic migrate |
| Vector store | Qdrant (mặc định), pgvector (fallback) | qua interface `VectorStore` |
| Embedding | OpenAI / Sentence-Transformers / BGE | qua interface `Embedder` |
| LLM | OpenAI / Anthropic / Ollama | qua interface `LLM` |
| Rerank | Cross-Encoder / Cohere / LLM | optional |
| Eval | RAGAS + custom metrics | |
| Observability | OpenTelemetry + Langfuse + Prometheus | |
| Queue | Celery + Redis | ingestion bất đồng bộ |
| Test | pytest, pytest-asyncio, respx | |
| Lint/format | Ruff | |
| Type check | mypy (strict dần theo module) | |
| Container | Docker + Docker Compose | |
| Deploy | Kubernetes + Helm | |

---

## 3. Cấu trúc thư mục

```text
yagin-rag-project/
├── AGENTS.md                  # File này — hướng dẫn agent
├── RULES.md                   # Quy tắc code bắt buộc
├── README.md                  # Quickstart cho con người
├── pyproject.toml             # Metadata + dependencies + tool config
├── Makefile                   # Lệnh tắt cho dev
├── docker-compose.yml         # Stack local (api, worker, postgres, qdrant, redis)
├── Dockerfile                 # Image production
├── alembic.ini                # Cấu hình migration
├── configs/                   # Config theo môi trường + prompt templates
│   ├── config.yaml            # Default
│   ├── config.dev.yaml
│   ├── config.prod.yaml
│   ├── logging.yaml
│   └── prompts/               # Prompt tách khỏi code, versioned
├── data/                      # Dữ liệu local (KHÔNG commit nội dung)
│   ├── raw/                   # Tài liệu gốc
│   ├── processed/             # Sau parse
│   ├── chunks/                # Sau chunk
│   ├── indexes/               # Snapshot index
│   ├── eval/                  # Dataset + report đánh giá
│   └── cache/                 # Cache embedding/LLM
├── docs/                      # Tài liệu kiến trúc, ADR, runbook
├── src/rag/                   # Mã nguồn chính (src layout)
│   ├── main.py                # Entrypoint CLI
│   ├── api/                   # FastAPI app, routers, schemas, middleware
│   ├── core/                  # Config, logging, exception, security
│   ├── domain/                # Model nghiệp vụ + Protocol/interface
│   ├── ingestion/             # loaders → parsers → chunkers → pipeline
│   ├── embeddings/            # Adapter embedding + cache
│   ├── vectorstore/           # Adapter vector DB
│   ├── retrieval/             # Dense, sparse, hybrid, fusion, rewrite
│   ├── reranking/             # Adapter reranker
│   ├── generation/            # Prompt builder, answer generator, citations
│   ├── llm/                   # Adapter LLM
│   ├── evaluation/            # Dataset, metrics, runner, report
│   ├── observability/         # Tracing, metrics, audit
│   ├── db/                    # SQLAlchemy models + repositories
│   ├── services/              # Use-case orchestration
│   ├── workers/               # Celery app + tasks
│   ├── cli/                   # Lệnh Typer
│   └── utils/                 # Helper thuần, không phụ thuộc domain
├── migrations/                # Alembic versions
├── tests/                     # unit / integration / e2e / load
├── scripts/                   # Script vận hành một lần
├── notebooks/                 # Khám phá dữ liệu (không phải production)
└── deploy/                    # k8s manifests + Helm chart
```

**Quy ước quan trọng:** `src/rag/` là package duy nhất. Không tạo package top-level mới nếu chưa có ADR.

---

## 4. Kiến trúc & nguyên tắc

### 4.1 Ports & Adapters (Hexagonal)

- `domain/ports.py` định nghĩa **Protocol** cho mọi dependency ngoài: `Embedder`, `VectorStore`, `LLM`, `Reranker`, `DocumentLoader`, `Chunker`, `DocumentRepository`…
- Adapter cụ thể (OpenAI, Qdrant, pgvector…) nằm ở package riêng và **implement Protocol**.
- `services/` chỉ phụ thuộc `domain/` + `core/`, **không import trực tiếp** SDK (openai, qdrant_client…).
- `api/` và `cli/` chỉ gọi `services/`, không chứa business logic.

### 4.2 Luồng dữ liệu

```text
File/URL
  └─ Loader ──► RawDocument
        └─ Parser ──► ParsedDocument (text + metadata + sections)
              └─ Chunker ──► Chunk[]
                    └─ Embedder ──► vector
                          └─ VectorStore.upsert + DocumentRepository.save

Query
  └─ QueryRewriter (optional)
        └─ Retriever (dense + sparse → fusion)
              └─ Reranker (optional)
                    └─ PromptBuilder ──► LLM ──► Answer + Citations
```

### 4.3 Nguyên tắc bất biến

1. **Dependency Injection**: service nhận dependency qua constructor; factory chịu trách nhiệm khởi tạo.
2. **Async ở I/O**: mọi call network/DB dùng `async`; CPU-bound (embed local, parse PDF) chạy trong thread/process pool.
3. **Không hard-code**: model name, top_k, chunk_size, prompt… lấy từ config.
4. **Mọi câu trả lời RAG phải có citation** trỏ về `chunk_id` + `document_id` + vị trí.
5. **Idempotent ingestion**: hash nội dung để tránh index trùng; re-ingest phải ghi đè được.
6. **Fail soft**: một tài liệu lỗi không làm sập cả batch; ghi lỗi vào report.
7. **Không log PII/secrets**: xem `RULES.md` mục Security.

---

## 5. Bản đồ "đặt code ở đâu"

| Bạn cần làm gì | Đặt file ở đâu |
|---|---|
| Thêm endpoint | `src/rag/api/routers/*.py` + schema ở `api/schemas.py` + logic ở `services/` |
| Thêm loại tài liệu (vd. EPUB) | loader `ingestion/loaders/epub.py` + đăng ký trong factory/pipeline |
| Đổi chiến lược chunk | `ingestion/chunkers/` + chọn trong config |
| Thêm vector DB | `vectorstore/<name>.py` implement `VectorStore` + factory |
| Thêm LLM provider | `llm/<name>.py` implement `LLM` + factory |
| Thêm metric eval | `evaluation/metrics.py` + test tương ứng |
| Thêm bảng DB | `db/models.py` + repository + migration Alembic |
| Thêm background job | `workers/tasks.py` + gọi từ `services/ingestion_service.py` |
| Thêm prompt | `configs/prompts/<name>.yaml` + load qua `PromptBuilder` |
| Sửa hành vi toàn hệ thống | Viết ADR trong `docs/adr/` trước |

**Không được** đặt business logic trong router, trong model SQLAlchemy, hay trong `utils/`.

---

## 6. Lệnh thường dùng

```bash
# Cài đặt
uv sync --all-extras
cp .env.example .env

# Chạy dev
make dev                 # uvicorn --reload
make worker              # celery worker
make up                  # docker compose up -d (infra)
make migrate             # alembic upgrade head

# Chất lượng
make lint                # ruff check
make format              # ruff format
make typecheck           # mypy src
make test                # pytest unit
make test-all            # unit + integration
make cov                 # coverage report

# Nghiệp vụ
make ingest path=data/raw
make query q="Câu hỏi của bạn"
make eval                # chạy bộ đánh giá
```

> Khi thêm lệnh mới: cập nhật `Makefile`, `pyproject.toml [project.scripts]` và mục này.

---

## 7. Workflow bắt buộc cho agent

1. **Đọc**: `AGENTS.md` → `RULES.md` → file liên quan trong `docs/`.
2. **Khảo sát**: grep/đọc code hiện có; không đoán API của thư viện — kiểm tra phiên bản trong `pyproject.toml`.
3. **Lập kế hoạch**: nêu ngắn gọn file sẽ tạo/sửa và lý do. Với thay đổi lớn (> 3 file hoặc đổi interface), viết ADR.
4. **Triển khai nhỏ nhất**: một thay đổi logic = một diff rõ ràng; không refactor lan man.
5. **Test**: thêm/sửa test cùng lúc với code. Bug fix phải có test tái hiện.
6. **Kiểm tra**: `make lint && make typecheck && make test` trước khi báo xong.
7. **Cập nhật tài liệu**: nếu đổi hành vi/config/API, sửa README/docs/config mẫu.
8. **Báo cáo**: liệt kê file đã đổi, cách chạy, kết quả test, rủi ro còn lại.

### Khi không chắc chắn

- Thiếu thông tin nghiệp vụ → **hỏi**, không tự bịa.
- Nhiều cách làm hợp lý → chọn cách đơn giản nhất, ghi chú trade-off.
- Phát hiện code cũ sai → không sửa lén; báo riêng và đề xuất.

---

## 8. Definition of Done

Một task chỉ được coi là xong khi:

- [ ] Code chạy được với Python 3.12, không warning mới.
- [ ] Có type hints đầy đủ ở public API; `mypy` không lỗi mới.
- [ ] `ruff check` + `ruff format --check` pass.
- [ ] Có test cho logic mới; test cũ vẫn pass.
- [ ] Không có secret, token, hay dữ liệu thật trong code/repo.
- [ ] Config mới có default + documented trong `configs/config.yaml` và `.env.example`.
- [ ] Log/error message đủ ngữ cảnh để debug nhưng không lộ PII.
- [ ] Tài liệu (README/docs/AGENTS) được cập nhật nếu hành vi thay đổi.
- [ ] Migration DB (nếu có) chạy được cả up và down.

---

## 9. Ranh giới & điều cấm

- ❌ Không commit `.env`, file trong `data/raw`, `data/indexes`, model weights, hoặc API key.
- ❌ Không gọi SDK LLM/vector DB trực tiếp từ `api/` hoặc `services/` — phải qua port.
- ❌ Không sửa migration đã merge; tạo migration mới.
- ❌ Không thêm dependency nặng (> 50MB) hoặc license không rõ mà không hỏi.
- ❌ Không tắt test, không `# type: ignore` hàng loạt, không `except Exception: pass`.
- ❌ Không đổi tên public interface mà không cập nhật tất cả adapter + test.
- ❌ Không đưa prompt inline trong code Python; đặt trong `configs/prompts/`.

---

## 10. Trạng thái hiện tại

Repo đang ở **giai đoạn skeleton**:

- ✅ Đã có cấu trúc thư mục, config mẫu, tài liệu kiến trúc, CI, Docker.
- ⬜ Các file `.py` trong `src/` đang **rỗng** — implement theo thứ tự ưu tiên:
  1. `core/` (config, logging, exceptions)
  2. `domain/` (models, ports)
  3. `ingestion/` (loader → chunker → pipeline)
  4. `embeddings/` + `vectorstore/`
  5. `retrieval/` + `reranking/`
  6. `llm/` + `generation/`
  7. `services/` + `api/` + `cli/`
  8. `evaluation/` + `observability/`
  9. `workers/` + deploy
- ⬜ Viết test song song với từng lớp, không dồn về cuối.

Xem `docs/architecture.md` để biết chi tiết thiết kế và `docs/adr/` cho các quyết định.
