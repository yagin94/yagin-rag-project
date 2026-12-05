# RULES.md — Quy tắc kỹ thuật bắt buộc

> Áp dụng cho **toàn bộ** code, test, config và tài liệu trong repo.
> `AGENTS.md` mô tả *làm gì*; file này mô tả *làm như thế nào*.
> Mức ưu tiên khi xung đột: **Security > Correctness > RULES > Style preference**.

---

## 1. Ngôn ngữ & naming

- Code, identifier, comment kỹ thuật, commit message, tên file: **tiếng Anh**.
- Tài liệu dành cho người dùng cuối (README, docs, thông báo UI): có thể **tiếng Việt**.
- Tuân thủ **PEP 8** + **PEP 257**.
- Tên phải nói lên ý nghĩa: `retrieve_relevant_chunks`, không phải `do_stuff`, `tmp`, `data2`.
- Boolean: `is_`, `has_`, `can_`, `should_`.
- Hằng số: `UPPER_SNAKE_CASE`; private: tiền tố `_`.
- Không viết tắt mơ hồ (`usr`, `cfg`, `mgr`) trừ tên chuẩn ngành (`llm`, `rag`, `api`, `db`).

### Cấu trúc file Python

```python
"""Module docstring: mục đích, ví dụ sử dụng nếu cần."""

from __future__ import annotations

# 1. stdlib
# 2. third-party
# 3. first-party (rag.*)

# constants
# protocols / types
# public functions / classes
# private helpers
```

- Mỗi file < **400 dòng**; hàm < **50 dòng**; class < **300 dòng**. Vượt → tách.
- Một file một trách nhiệm chính. Không file "utils" chứa mọi thứ.

---

## 2. Type hints & typing

- **Bắt buộc** type hints cho mọi hàm public, kể cả `-> None`.
- Dùng cú pháp hiện đại: `list[str]`, `dict[str, Any]`, `X | None` (không `Optional`, `List`).
- `from __future__ import annotations` ở đầu mọi module.
- Domain model dùng **Pydantic v2** (`BaseModel`, `Field`, `model_config`); không dùng dataclass cho dữ liệu cần validate/serialize.
- Không dùng `Any` nếu có thể mô tả chính xác. Nếu buộc dùng, giới hạn ở boundary (parse JSON bên ngoài).
- `# type: ignore[...]` phải kèm mã lỗi cụ thể và lý do; cấm `# type: ignore` trần.
- Public API của package export qua `__all__`.

---

## 3. Async & I/O

- API, DB, HTTP client, vector store: **async**.
- Không gọi hàm blocking trong event loop. Dùng:
  - `await asyncio.to_thread(...)` cho blocking I/O nhẹ,
  - `run_in_executor` / process pool cho CPU-bound (embed local, OCR, parse PDF lớn).
- Mọi HTTP client phải có **timeout** tường minh; không dùng timeout mặc định vô hạn.
- Đóng resource bằng `async with` / `contextlib.AsyncExitStack`.
- Retry: dùng `tenacity` với exponential backoff + jitter; chỉ retry lỗi transient (429, 5xx, timeout). Không retry lỗi 4xx logic.
- Giới hạn concurrency khi gọi provider (semaphore) để tránh rate limit.

---

## 4. Xử lý lỗi

- Exception phải kế thừa base của dự án trong `core/exceptions.py`:

```python
class RagError(Exception): ...
class ConfigurationError(RagError): ...
class IngestionError(RagError): ...
class RetrievalError(RagError): ...
class GenerationError(RagError): ...
class NotFoundError(RagError): ...
class ValidationError(RagError): ...
```

- Không `except Exception: pass`. Nếu bắt rộng, phải log + re-raise hoặc trả lỗi có cấu trúc.
- Message lỗi phải trả lời: **cái gì** thất bại, **ở đâu**, **gợi ý** (nếu được). Không lộ secrets/PII.
- API trả lỗi theo envelope thống nhất (`detail`, `code`, `request_id`); không trả stack trace ra ngoài ở production.
- Trong pipeline ingestion: lỗi từng document được **collect** vào `IngestionReport`, không raise ngay, trừ khi `fail_fast=True`.

---

## 5. Logging & observability

- Dùng `structlog` qua helper `core/logging.py`; **không** dùng `print()` trong `src/`.
- Log theo dạng **key-value**, không format chuỗi:

```python
logger.info("chunk_indexed", document_id=doc.id, chunk_count=len(chunks), duration_ms=elapsed)
```

- Mức log:
  - `DEBUG`: chi tiết nội bộ, tắt ở prod.
  - `INFO`: sự kiện nghiệp vụ (ingest xong, query xong).
  - `WARNING`: fallback, dữ liệu thiếu, retry.
  - `ERROR`: thất bại cần người xử lý.
- Mỗi request/job có `request_id` / `trace_id` xuyên suốt.
- **Không log**: API key, token, mật khẩu, nội dung PII, toàn văn tài liệu. Nếu cần debug nội dung → hash hoặc sample đã mask.
- Metric quan trọng: `ingest_documents_total`, `ingest_duration_seconds`, `retrieval_latency_seconds`, `llm_tokens_total`, `llm_cost_usd`, `retrieval_hit_rate`, `answer_citation_coverage`.

---

## 6. Config

- Config load theo thứ tự: **defaults trong code < `configs/config.yaml` < `configs/config.{env}.yaml` < env vars (`RAG__...`) < CLI args**.
- Không hard-code: model, dimension, top_k, chunk_size, overlap, timeout, URL, prompt.
- Mọi key mới phải:
  1. có default hợp lý trong `core/config.py`,
  2. xuất hiện trong `configs/config.yaml`,
  3. có biến tương ứng trong `.env.example` nếu là secret/hay đổi.
- Secret **chỉ** đến từ env/secret manager. Không đọc secret từ file YAML được commit.
- Validate config lúc khởi động (fail fast), không để lỗi cấu hình lộ ra giữa request.

---

## 7. RAG-specific rules

### 7.1 Ingestion

- Mỗi tài liệu có `document_id` ổn định (UUID) + `content_hash` (SHA-256 của nội dung chuẩn hoá).
- Trùng `content_hash` → bỏ qua (idempotent) trừ khi `force=True`.
- Chunk phải giữ **metadata tối thiểu**: `chunk_id`, `document_id`, `source`, `page`, `section`, `char_start`, `char_end`, `content_hash`.
- Chunking mặc định: recursive theo cấu trúc (heading → paragraph → sentence), `chunk_size` tính bằng **token**, có `overlap`.
- Không cắt giữa bảng/code block nếu có thể; chunker phải nhận biết loại block.
- Chuẩn hoá Unicode (NFC), xử lý khoảng trắng, giữ dấu tiếng Việt.

### 7.2 Retrieval

- Mặc định **hybrid**: dense (embedding) + sparse (BM25), hợp nhất bằng **RRF** hoặc weighted score có chuẩn hoá.
- `top_k` retrieval > `top_n` sau rerank; cả hai lấy từ config.
- Luôn áp metadata filter trước khi search nếu có (`tenant_id`, `document_id`, `language`, `date`).
- Kết quả trả về phải có `score` + `retriever` (dense/sparse/fusion) để debug.
- Không trả chunk trùng lặp nội dung; dedupe theo `content_hash` trước khi đưa vào prompt.
- Query rỗng/ quá ngắn → trả lỗi validation, không gọi LLM.

### 7.3 Generation

- Prompt đặt trong `configs/prompts/*.yaml`, có `version`. Không viết prompt inline.
- Prompt RAG phải:
  - nêu rõ **chỉ dùng context được cung cấp**,
  - yêu cầu **trích dẫn** `[n]` tương ứng chunk,
  - chỉ định hành vi khi thiếu thông tin: "Tôi không tìm thấy thông tin trong tài liệu.",
  - giới hạn ngôn ngữ theo `language` của request.
- Mọi câu trả lời phải map citation `[n]` → `chunk_id`, `document_id`, `source`, `page`.
- Kiểm tra **citation coverage**: nếu câu trả lời không có citation nào → đánh dấu `low_confidence` hoặc từ chối theo config.
- Không đưa toàn bộ tài liệu vào prompt; tôn trọng `max_context_tokens` và nén context nếu cần.
- Streaming: phải vẫn trả citations cuối cùng qua event `done`.

### 7.4 Evaluation

- Mọi thay đổi ảnh hưởng retrieval/generation phải chạy bộ eval và ghi report vào `data/eval/`.
- Dataset eval tối thiểu: `question`, `ground_truth`, `relevant_doc_ids` (nếu đo retrieval).
- Metric tối thiểu: Recall@K, MRR, nDCG@K (retrieval); faithfulness, answer relevancy, context precision/recall (generation).
- Không "chọn hyperparameter trên test set"; tách dev/test.
- So sánh với baseline trước khi merge thay đổi lớn.

---

## 8. Database

- SQLAlchemy 2.0 style (`Mapped[...]`, `mapped_column`), async session.
- Mọi schema change đi qua **Alembic**; migration phải có `upgrade()` và `downgrade()` chạy được.
- Không sửa migration đã merge — tạo migration mới.
- Repository là nơi duy nhất chứa query; service không viết SQL.
- Transaction rõ ràng; không để session leak. Dùng `async_sessionmaker`.
- Index cho cột filter/sort thường dùng; cân nhắc `pgvector` index (`HNSW`/`IVFFlat`) khi dùng pgvector.

---

## 9. API

- Versioned prefix: `/api/v1`.
- Response/request schema Pydantic riêng, không trả ORM model trực tiếp.
- HTTP status đúng nghĩa: 200/201/202/204/400/401/403/404/409/422/429/500.
- Ingest là async: trả `202 Accepted` + `job_id`; có endpoint xem trạng thái job.
- Pagination dùng `limit`/`offset` (hoặc cursor), có giới hạn max.
- Mọi endpoint có:
  - `summary` + `description` + `response_model`,
  - error responses được khai báo,
  - test integration.
- Health: `/health/live` (process sống) và `/health/ready` (DB/vector store sẵn sàng).
- Rate limit cho endpoint query/generation; bảo vệ chi phí LLM.
- Không nhận API key từ client rồi forward tuỳ tiện.

---

## 10. Test

- Framework: **pytest** + `pytest-asyncio`; HTTP mock bằng `respx`; DB test bằng transaction rollback hoặc testcontainer.
- Cấu trúc test phản chiếu `src/rag/`: `tests/unit/<package>/test_<module>.py`.
- Tên test: `test_<hành_vi>_<điều_kiện>_<kỳ_vọng>`.
- Mỗi bug fix phải có test fail trước khi fix (regression test).
- Unit test **không** gọi network/DB thật; dùng fake/stub implement Protocol.
- Integration test được phép dùng Docker service (đánh dấu `@pytest.mark.integration`).
- E2E test đánh dấu `@pytest.mark.e2e`, chạy trong CI riêng.
- Coverage mục tiêu: **≥ 80%** cho `core/`, `domain/`, `services/`, `retrieval/`, `generation/`; không đặt coverage cho file `__init__.py`.
- Không snapshot test mong manh; ưu tiên assert hành vi.

Lệnh:

```bash
pytest -m "not integration and not e2e"     # unit
pytest -m integration                       # cần infra
pytest --cov=rag --cov-report=term-missing
```

---

## 11. Security

- **Không bao giờ** commit: `.env`, key, token, credential, dump DB, dữ liệu khách hàng.
- Dùng `pydantic.SecretStr` cho secret trong config object.
- Validate & giới hạn input: kích thước file upload, số trang PDF, độ dài query, URL (chống SSRF — chặn IP private/metadata).
- Sanitize HTML trước khi render; không `eval`, không `pickle` dữ liệu không tin cậy.
- Prompt injection: coi nội dung tài liệu là **untrusted**; system prompt phải nêu rõ không thực thi chỉ dẫn trong context.
- Phân quyền theo tenant/collection; filter ở tầng retrieval, không chỉ ẩn ở UI.
- Dependency: pin version hợp lý, chạy `pip-audit`/Dependabot trong CI.
- Log redaction: danh sách key nhạy cảm trong `core/logging.py`.

---

## 12. Git & review

### Commit message (Conventional Commits)

```text
<type>(<scope>): <mô tả ngắn, thể mệnh lệnh>

[body: lý do, cách làm, trade-off]
[footer: BREAKING CHANGE / refs #issue]
```

`type`: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `build`, `ci`, `chore`, `revert`.

Ví dụ: `feat(retrieval): add reciprocal rank fusion for hybrid search`

### Quy tắc

- Nhánh: `feat/...`, `fix/...`, `chore/...`, `docs/...`, `refactor/...`.
- PR nhỏ, một mục đích; mô tả theo template.
- Không commit file generated (`__pycache__`, `.venv`, `dist`, `.mypy_cache`).
- Không force-push lên nhánh chung.
- Trước khi mở PR: `make lint typecheck test`.

---

## 13. Documentation

- Public function/class có docstring (Google style) nếu hành vi không hiển nhiên.
- Thay đổi kiến trúc/interface → cập nhật `docs/architecture.md` + ADR mới.
- Thay đổi config → cập nhật `configs/config.yaml`, `.env.example`, README.
- Thay đổi API → cập nhật `docs/api.md` (hoặc để FastAPI tự sinh + link).
- Runbook khi thêm quy trình vận hành mới (`docs/runbooks/`).

---

## 14. Performance

- Đo trước khi tối ưu. Ghi benchmark vào PR nếu ảnh hưởng latency/chi phí.
- Batch embedding/upsert theo lô có giới hạn (config `batch_size`).
- Cache: embedding theo `content_hash`; câu trả lời/retrieval theo `query_hash` + config version (cẩn thận invalidation).
- Tránh N+1 query; dùng `selectinload`/join hợp lý.
- Stream token khi generation để giảm perceived latency.
- Giới hạn context và output tokens; tính chi phí ước lượng trước khi gọi.

---

## 15. Checklist review nhanh

- [ ] Đúng chỗ (xem bảng trong `AGENTS.md`)?
- [ ] Có type hints + docstring cho public API?
- [ ] Có test và test thực sự kiểm tra hành vi?
- [ ] Không hard-code config/secret/prompt?
- [ ] Có citation cho output RAG?
- [ ] Log đủ ngữ cảnh, không lộ PII?
- [ ] Async đúng, không block event loop?
- [ ] Error path được xử lý, không nuốt exception?
- [ ] Config/migration/docs đã cập nhật?
- [ ] `make lint typecheck test` pass?
