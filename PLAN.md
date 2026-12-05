# PLAN — Yagin RAG

> Cập nhật: **2026-12-05** · Trạng thái: **Skeleton + `core/` + `domain/` đã xong**, các module nghiệp vụ còn trống.
> File này là bản bàn giao cho session tiếp theo. Đọc kèm: [`AGENTS.md`](./AGENTS.md), [`RULES.md`](./RULES.md), [`docs/architecture.md`](./docs/architecture.md), [`docs/data-flow.md`](./docs/data-flow.md).

---

## 1. Thông tin repo & môi trường

| Mục | Giá trị |
|---|---|
| Repo | `https://github.com/yagin94/yagin-rag-project` |
| Remote `origin` | `https://github.com/yagin94/yagin-rag-project.git` |
| Commit hiện tại | `aabd339` — `[yagin] first commit for init project` |
| Nhánh local | `chore/initial-setup` → tracking `origin/chore/initial-setup` |
| `main` | `main` = `origin/main` = `aabd339` |
| Working tree | Sạch (đã commit + push) |
| Python | `3.12.3` (yêu cầu `>=3.12`) |
| Package manager | `uv` (**chưa cài trên máy này**) |
| Virtualenv | **Chưa có** `.venv` |
| Docker | **Không có** trên máy → không chạy được PostgreSQL/Qdrant/Redis local |

> ⚠️ Lần verify gần nhất dùng dependency cài tạm vào `/tmp/opencode/ragdeps` (không bền vững).
> Session sau **phải bootstrap lại môi trường** trước khi code (xem §6 bước 0).

---

## 2. Đã hoàn thành (DONE)

### 2.1 Khung dự án & hạ tầng
- Cây thư mục `src/rag/` (src layout), `configs/`, `data/`, `docs/`, `deploy/`, `migrations/`, `tests/`, `scripts/`, `notebooks/`.
- `pyproject.toml` (deps runtime + dev, ruff/mypy/pytest/coverage config), `Makefile`, `Dockerfile`, `docker-compose.yml`, `.env.example`, `.dockerignore`, `.editorconfig`, `.pre-commit-config.yaml`, `alembic.ini`.
- CI GitHub Actions (`.github/workflows/`) + PR/issue templates + Dependabot. Job integration bị gate bởi `vars.ENABLE_INTEGRATION == 'true'`.
- Deploy: K8s manifests + Helm chart placeholder.

### 2.2 Tài liệu
- `AGENTS.md`, `RULES.md`, `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `LICENSE`.
- `docs/architecture.md`, `docs/data-flow.md`, `docs/api.md`, `docs/evaluation.md`, `docs/deployment.md`.
- ADR: `0001-record-architecture-decisions`, `0002-hybrid-retrieval`, template.
- Runbook: `docs/runbooks/ingestion.md`, `docs/runbooks/incident-response.md`.

### 2.3 Config & prompt
- `configs/config.yaml` (default), `config.dev.yaml`, `config.prod.yaml`, `logging.yaml`.
- 5 prompt YAML versioned: `system`, `rag_answer`, `query_rewrite`, `rerank`, `evaluation` (mỗi file có `version`, `variables`, `template`).

### 2.4 `src/rag/core/` — HOÀN CHỈNH
| File | Nội dung |
|---|---|
| `constants.py` | `PROJECT_ROOT`, config/prompts dir, `RAG_ENV`, `RAG_CONFIG_DIR`, prefix `RAG__`, header, danh sách key redact |
| `exceptions.py` | `RagError` + hierarchy đầy đủ (`ConfigurationError`, `ValidationError`, `NotFoundError`, `RateLimitError`, `IngestionError` + con, `RetrievalError`, `EmbeddingError`, `VectorStoreError`, `LLMError`, `GenerationError`, `CitationError`, `PromptError`, `StorageError`…). Có `code`, `status_code`, `to_dict()` không lộ `cause` |
| `config.py` | `Settings` (Pydantic Settings) 15 section: `app`, `logging`, `database`, `redis`, `vectorstore`, `embeddings`, `llm`, `ingestion`, `chunking`, `retrieval`, `reranking`, `generation`, `evaluation`, `observability`, `security`. Load theo thứ tự init → env `RAG__…` → `.env` → YAML default → YAML env → default code. Validate chéo. `SecretStr` cho API key. `safe_dump()` mask password DB/Redis. `get_settings()` cache + `reload_settings()` |
| `logging.py` | structlog JSON/console, gắn `service`/`environment`/`request_id`/`trace_id`, processor redact key nhạy cảm lồng nhau, `bind_request_context`/`clear_request_context` |
| `security.py` | `sanitize_filename`, `ensure_within_directory` (path traversal), `validate_outbound_url` (SSRF), `hash_token`/`verify_token_hash` constant-time, `mask_secret`, `generate_request_id` |
| `__init__.py` | Export `Settings`, `get_settings`, `RagError`… |

### 2.5 `src/rag/domain/` — HOÀN CHỈNH
| File | Nội dung |
|---|---|
| `models.py` | Enum: `DocumentStatus`, `JobStatus`, `RetrievalMode`, `RetrieverType`, `MessageRole`, `FinishReason`. Model: `RawDocument`, `Section`, `Table`, `ParsedDocument`, `Chunk`, `RetrievedChunk`, `Citation`, `TokenUsage`, `Message`, `LLMResponse`, `Answer`, `SearchFilter`, `Query`, `PromptTemplate`, `Document`, `IngestionError`, `IngestionReport`, `IngestionJob`. Tất cả `frozen`, `extra="forbid"`, field nhạy cảm `repr=False` |
| `ports.py` | Protocol `DocumentLoader`, `Parser`, `Chunker`, `Embedder`, `EmbeddingCache`, `VectorStore`, `SparseRetriever`, `Retriever`, `Reranker`, `LLM`, `PromptProvider`, `DocumentRepository`, `ChunkRepository`, `IngestionJobRepository`, `TaskQueue` (`runtime_checkable`) |
| `__init__.py` | Re-export toàn bộ model + port |

### 2.6 Test & chất lượng
- `tests/conftest.py`: reset settings cache + log context giữa các test.
- Test đã viết:
  - `tests/unit/core/test_config.py`
  - `tests/unit/core/test_exceptions.py`
  - `tests/unit/core/test_logging.py`
  - `tests/unit/core/test_security.py`
  - `tests/unit/domain/test_models.py`
  - `tests/unit/domain/test_ports.py`
  - `tests/unit/test_smoke.py`
- Kết quả verify gần nhất:
  - ✅ `ruff check src tests scripts` — pass
  - ✅ `ruff format --check src tests scripts` — pass
  - ✅ `mypy` (cấu hình `packages = ["rag"]`) — `Success: no issues found in 123 source files`
  - ✅ `pytest` — **83 passed**
  - ✅ coverage module đã implement — **90.29%** (ngưỡng `fail_under = 80`)

### 2.7 Bảo mật / Git hooks
- `.gitignore` mở rộng: `.env*`, private key/cert, credential cloud, `secrets/`, Terraform state, K8s/Helm secret, DB file… Giữ file mẫu `.env.example`, `secret.example.yaml`.
- `.secrets.baseline`: 11 false positive đã review (toàn bộ là credential local/test: `rag:rag`, chuỗi test `super-secret`…).
- `.pre-commit-config.yaml`:
  - `pre-commit-hooks` (trailing whitespace, EOF, YAML/TOML/JSON, large files, `detect-private-key`, `no-commit-to-branch main`…)
  - `ruff`, `ruff-format`, `mypy`
  - `detect-secrets` (Yelp v1.5.0) — đã test: secret mới bị chặn, file tracked hiện tại pass.
- `Makefile` có target `secrets` để quét tay.

---

## 3. Chưa hoàn thành (NOT DONE)

Tất cả file dưới đây **đang rỗng 0 byte**, cần implement theo thứ tự ở §6.

| Package | File cần implement |
|---|---|
| `src/rag/utils/` | `files.py`, `hashing.py`, `retry.py`, `text.py`, `timing.py`, `tokens.py` |
| `src/rag/db/` | `models.py` (Base + bảng), `session.py` (async engine/session), `repositories/documents.py`, `repositories/feedback.py`, `repositories/conversations.py` |
| `src/rag/ingestion/loaders/` | `base.py`, `text.py`, `markdown.py`, `html.py`, `pdf.py`, `docx.py`, `csv.py`, `web.py` |
| `src/rag/ingestion/parsers/` | `base.py`, `pdf_parser.py`, `html_parser.py`, `ocr.py` |
| `src/rag/ingestion/chunkers/` | `base.py`, `recursive.py`, `semantic.py`, `sentence.py`, `table.py` |
| `src/rag/ingestion/` | `pipeline.py` |
| `src/rag/embeddings/` | `base.py`, `openai.py`, `sentence_transformer.py`, `bge.py`, `cache.py`, `factory.py` |
| `src/rag/vectorstore/` | `base.py`, `qdrant.py`, `pgvector.py`, `chroma.py`, `factory.py` |
| `src/rag/retrieval/` | `base.py`, `dense.py`, `sparse.py`, `bm25.py`, `filters.py`, `fusion.py`, `hybrid.py`, `query_rewrite.py` |
| `src/rag/reranking/` | `base.py`, `cross_encoder.py`, `cohere.py`, `llm_reranker.py` |
| `src/rag/llm/` | `base.py`, `openai.py`, `anthropic.py`, `ollama.py`, `factory.py` |
| `src/rag/generation/` | `base.py`, `prompt_builder.py`, `answer_generator.py`, `citations.py`, `guardrails.py` |
| `src/rag/services/` | `document_service.py`, `ingestion_service.py`, `retrieval_service.py`, `rag_service.py` |
| `src/rag/api/` | `app.py`, `dependencies.py`, `middleware.py`, `schemas.py`, `routers/health.py`, `routers/ingest.py`, `routers/query.py`, `routers/documents.py`, `routers/feedback.py` |
| `src/rag/cli/` | `commands/ingest.py`, `commands/query.py`, `commands/evaluate.py`, `commands/serve.py` |
| `src/rag/evaluation/` | `datasets.py`, `metrics.py`, `retrieval_eval.py`, `ragas_runner.py`, `report.py` |
| `src/rag/observability/` | `tracing.py`, `metrics.py`, `audit.py`, `langfuse.py` |
| `src/rag/workers/` | `celery_app.py`, `tasks.py` |
| `src/rag/` | `main.py` (Typer entrypoint), `__main__.py` |
| `migrations/versions/` | Chưa có migration nào; `migrations/env.py` đang `target_metadata = None` |
| Test | `tests/unit/ingestion/*`, `tests/unit/retrieval/*`, `tests/unit/generation/*`, `tests/unit/evaluation/*`, `tests/integration/*`, `tests/e2e/*`, `tests/load/locustfile.py` — đều rỗng |
| Deploy | `deploy/helm/rag/templates/*` mới có `.gitkeep`; K8s manifests đang placeholder |
| Scripts/notebooks | Chưa có nội dung |

---

## 4. Vấn đề cần lưu ý (Known issues / gotchas)

1. **Chưa có `uv` và `.venv`** trên máy → `make *` (dùng `uv run`) sẽ fail cho tới khi cài `uv` + `uv sync`.
2. `/tmp/opencode/ragdeps` là nơi cài tạm để verify trước đó — **có thể mất**, không dùng làm môi trường chính thức.
3. `migrations/env.py`: `target_metadata = None` (đã có TODO). Phải nối `rag.db.models.Base.metadata` sau khi tạo `Base`.
4. Integration test / CI integration bị tắt vì chưa có DB/Qdrant/Redis; bật bằng repository variable `ENABLE_INTEGRATION=true` sau khi module hạ tầng xong.
5. **Docker không có** trên máy → test integration/e2e phải mock hoặc chạy ở môi trường khác.
6. Pre-commit hook `no-commit-to-branch --branch main` sẽ **chặn commit trực tiếp lên `main`**. Làm việc trên nhánh feature rồi merge/PR.
7. `.secrets.baseline` có 11 false positive đã review. Nếu detect-secrets báo mới, thêm `# pragma: allowlist secret` hoặc regenerate baseline.
8. `README.md` vẫn ghi trạng thái "Skeleton" — cập nhật khi có vertical slice chạy được.
9. VS Code đang chọn Python **3.15.2 (homebrew)**; project yêu cầu **3.12+** nhưng vài dependency (ragas/sentence-transformers) có thể chưa support 3.15 → ưu tiên Python 3.12 qua `uv`.
10. `security.require_auth` đã có trong config nhưng **chưa có middleware/auth implementation**.
11. Chưa có `data/eval/dataset.jsonl` — evaluation sẽ cần dataset mẫu.
12. `src/rag/__init__.py` hiện rỗng (hợp lệ); nếu cần `__version__` thì bổ sung sau.

---

## 5. Thứ tự implement đề xuất (NEXT STEPS)

> Nguyên tắc: **vertical slice trước, horizontal sau**. Ưu tiên có một luồng chạy được end-to-end sớm để test thật.

### Bước 0 — Bootstrap môi trường (làm trước tiên)
```bash
cd "/home/minions/.openclaw/workspace/stuart the coder/yagin-rag-project"

# Cài uv nếu chưa có
curl -LsSf https://astral.sh/uv/install.sh | sh

cp .env.example .env          # điền key nếu cần; KHÔNG commit
uv sync --all-extras
uv run pre-commit install

# Verify baseline hiện tại
make lint && make typecheck && make test
make cov                      # kỳ vọng >= 80%
make secrets
```
**Done khi:** các lệnh trên pass, `.venv` được tạo, pre-commit hook hoạt động.

---

### Bước 1 — `utils/` (nền tảng, ít phụ thuộc)
- `hashing.py`: SHA-256 text/bytes, `content_hash` chuẩn dùng cho idempotent ingestion.
- `text.py`: normalize Unicode, whitespace, sentence split, truncate.
- `tokens.py`: đếm token (tiktoken) + fallback.
- `timing.py`: đo thời gian, context manager.
- `retry.py`: wrapper `tenacity` cho I/O.
- `files.py`: đọc/ghi an toàn, detect mime/extension, size guard.
- Test: `tests/unit/utils/` (tạo mới).
**Done khi:** unit test cho từng helper, không import domain/SDK nặng.

---

### Bước 2 — `db/` + Alembic
- `db/models.py`: `Base` (SQLAlchemy 2.0 declarative), bảng `documents`, `chunks`, `ingestion_jobs`, `feedback` (tối thiểu), index `tenant_id`, unique `(tenant_id, content_hash)`.
- `db/session.py`: async engine/session factory từ `Settings.database`.
- `db/repositories/*`: implement `DocumentRepository`, `ChunkRepository`, `IngestionJobRepository` theo port.
- `migrations/env.py`: nối `target_metadata = Base.metadata`.
- Tạo migration đầu tiên: `make revision m="init schema"` → kiểm tra up/down.
**Done khi:** `alembic upgrade head` + `downgrade base` chạy được (có thể test bằng SQLite async hoặc mock), repository có unit test với session giả/in-memory.

---

### Bước 3 — `ingestion/` (loader → parser → chunker → pipeline)
- Loader: `text`, `markdown`, `html`, `pdf`, `docx`, `csv`, `web` (dùng `validate_outbound_url` cho web).
- Factory/registry theo `IngestionSettings.allowed_extensions`.
- Parser: text/html/pdf; OCR optional.
- Chunker: `recursive` trước (dùng `langchain-text-splitters` hoặc tự viết), sau đó `sentence`/`table`/`semantic` nếu cần.
- `pipeline.py`: orchestrate, idempotent theo `content_hash`, fail-soft + `IngestionReport`.
- Test: `tests/unit/ingestion/test_loaders.py`, `test_chunkers.py` + fixtures trong `tests/fixtures/`.
**Done khi:** ingest 1 file TXT/MD → `ParsedDocument` → `list[Chunk]` có overlap/metadata đúng; PDF/DOCX có test tối thiểu.

---

### Bước 4 — `embeddings/` + `vectorstore/`
- `embeddings/base.py`: helper chung.
- Adapter: `openai` (bắt buộc), `sentence_transformer`, `bge` (optional).
- `cache.py`: cache theo `(model, content_hash)`.
- `factory.py`: chọn theo `Settings.embeddings.provider`.
- `vectorstore`: `base.py` + `qdrant.py` (mặc định), `pgvector.py` fallback, `chroma.py` optional.
- Test: mock HTTP cho OpenAI; test cache; test adapter bằng fake client/in-memory.
**Done khi:** embed batch + upsert/search/delete/count/health hoạt động với Qdrant (integration) hoặc fake (unit).

> 💡 Gợi ý: thêm một `InMemoryVectorStore` (chỉ dùng cho test/dev) implement `VectorStore` để có thể chạy e2e mà không cần Qdrant.

---

### Bước 5 — `retrieval/` + `reranking/`
- `dense.py`: embed query + `VectorStore.search`.
- `sparse.py`/`bm25.py`: BM25 trên corpus/DB.
- `fusion.py`: RRF + weighted.
- `hybrid.py`: kết hợp dense + sparse, dedupe theo content hash.
- `filters.py`: chuyển `SearchFilter` → adapter filter.
- `query_rewrite.py`: dùng prompt `query_rewrite.yaml` (optional).
- `reranking`: `cross_encoder` (mặc định), `cohere`, `llm_reranker` (optional).
- Test: `tests/unit/retrieval/test_fusion.py`, `test_hybrid.py`.
**Done khi:** hybrid trả `list[RetrievedChunk]` đúng thứ tự, RRF có test số học, filter tenant hoạt động.

---

### Bước 6 — `llm/` + `generation/`
- `llm/base.py`: helper chung.
- Adapter: `openai`, `anthropic`, `ollama`; `factory.py` theo config.
- `prompt_builder.py`: load & render `configs/prompts/*.yaml` (versioned), validate biến.
- `citations.py`: parse `[n]` → `Citation` trỏ `chunk_id`/`document_id`/`source`/page.
- `answer_generator.py`: build context, gọi LLM, streaming, gắn citation.
- `guardrails.py`: câu hỏi ngoài phạm vi, thiếu citation → `low_confidence`, fallback "không tìm thấy".
- Test: `tests/unit/generation/test_prompt_builder.py`, `test_citations.py`; mock LLM.
**Done khi:** `Answer` luôn có citation khi `citation_required=true`; streaming hoạt động; prompt không inline trong code.

---

### Bước 7 — `services/` (use-case orchestration)
- `document_service.py`: CRUD metadata tài liệu.
- `ingestion_service.py`: load → parse → chunk → embed → upsert → save metadata, ghi report/job.
- `retrieval_service.py`: retrieve + rerank.
- `rag_service.py`: retrieve → build prompt → generate → citations → observability.
- Chỉ phụ thuộc `domain/` + `core/`, nhận dependency qua constructor.
**Done khi:** service test với fake ports, không import SDK trực tiếp.

---

### Bước 8 — `api/` + `cli/` + `main.py`
- `api/app.py`: FastAPI factory, middleware (request-id, logging, error handler map `RagError` → HTTP), CORS, rate limit.
- `schemas.py`: request/response Pydantic.
- Routers: `health` (`/health`, `/ready`), `ingest` (202 + job), `query` (sync + stream), `documents` (list/get/delete), `feedback`.
- `cli/`: Typer commands `ingest`, `query`, `eval`, `serve`; `main.py` gắn entrypoint `rag`.
- Test: `tests/integration/test_api.py` với `httpx.AsyncClient` + fake service.
**Done khi:** `make dev` lên được `/docs`; `uv run rag --help` chạy; health check OK.

---

### Bước 9 — `evaluation/` + `observability/`
- `datasets.py`: đọc/validate JSONL.
- `metrics.py` + `retrieval_eval.py`: Recall@K, MRR, nDCG@K.
- `ragas_runner.py`: faithfulness, answer relevancy, context precision/recall.
- `report.py`: xuất JSON/Markdown vào `data/eval/reports/`.
- `observability`: OpenTelemetry tracing, Prometheus metrics, audit log, Langfuse adapter (optional).
**Done khi:** `make eval` chạy với dataset mẫu; report sinh ra; tracing/metrics có test khói.

---

### Bước 10 — `workers/` + deploy
- `celery_app.py`: cấu hình broker/backend từ `Settings.redis`.
- `tasks.py`: task ingest bất đồng bộ, retry, fail-soft.
- K8s/Helm: điền manifests, secret refs, resource limits; giữ `secret.example.yaml` không chứa secret thật.
**Done khi:** worker chạy được (có Redis), task ingest end-to-end; `helm template` render không lỗi.

---

### Bước 11 — Hoàn thiện test & CI
- Bổ sung integration/e2e, load test (`locust`).
- Bật `ENABLE_INTEGRATION=true` khi hạ tầng ổn.
- Cập nhật README trạng thái + hướng dẫn.
- Giữ coverage ≥ 80% và `ruff`/`mypy` pass.

---

## 6. Lệnh thường dùng

```bash
make help          # danh sách target
make sync          # uv sync --all-extras + pre-commit install
make dev           # API reload
make worker        # Celery worker
make up / down     # hạ tầng Docker
make migrate       # alembic upgrade head
make revision m="..."

make lint
make format
make format-check
make typecheck
make test
make test-all
make cov
make secrets
make pre-commit
```

---

## 7. Definition of Done (theo `AGENTS.md`)

- [ ] Chạy được với Python 3.12, không warning mới.
- [ ] Type hints đầy đủ ở public API; `mypy` không lỗi mới.
- [ ] `ruff check` + `ruff format --check` pass.
- [ ] Có test cho logic mới; test cũ vẫn pass.
- [ ] Không có secret/dữ liệu thật trong code/repo.
- [ ] Config mới có default + documented trong `configs/config.yaml` và `.env.example`.
- [ ] Log/error đủ ngữ cảnh, không lộ PII.
- [ ] Tài liệu cập nhật nếu hành vi thay đổi.
- [ ] Migration DB (nếu có) chạy được cả up và down.

---

## 8. Handoff — bắt đầu session mới ở đâu

1. Đọc theo thứ tự: `PLAN.md` (file này) → `AGENTS.md` → `RULES.md` → `docs/architecture.md` → `docs/data-flow.md`.
2. Chạy **Bước 0** để bootstrap `uv` + `.venv` + verify baseline.
3. Kiểm tra trạng thái git:
   ```bash
   git status -sb
   git log --oneline -3
   ```
   Kỳ vọng: sạch, HEAD `aabd339` trên `chore/initial-setup`.
4. Bắt đầu code tại **Bước 1 — `utils/`**, rồi **Bước 2 — `db/`**.
5. Với mỗi bước: viết code + test cùng lúc, chạy `make lint && make typecheck && make test` trước khi báo xong.
6. Tạo nhánh feature mới (đừng commit trực tiếp `main`):
   ```bash
   git checkout -b feature/utils
   ```

### Câu hỏi cần chốt trước khi implement (nếu chưa rõ)
- Vector store mặc định cho dev: **Qdrant** hay dùng `InMemoryVectorStore` để tránh Docker?
- Embedding provider mặc định cho dev: OpenAI (cần key) hay `sentence-transformer` local?
- Multi-tenant: `tenant_id` lấy từ đâu (API key/JWT/header) trong giai đoạn đầu?
- Format dataset evaluation mẫu (question / ground_truth / relevant_chunk_ids)?

---

## 9. Nhật ký thay đổi của file này

| Ngày | Nội dung |
|---|---|
| 2026-12-05 | Tạo file, ghi nhận skeleton + `core/` + `domain/` hoàn thành, liệt kê việc còn lại và thứ tự implement |
