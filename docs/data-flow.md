# Luồng dữ liệu chi tiết

Tài liệu này mô tả chính xác dữ liệu đi qua từng bước, kiểu dữ liệu, và các điểm lỗi cần xử lý. Dùng làm checklist khi implement pipeline.

## 1. Ingestion

### 1.1 Bước 1 — Load

**Input:** file path / URL / raw bytes + metadata từ request.

**Output:** `RawDocument`

```text
RawDocument:
  source: str              # đường dẫn, URL, hoặc "upload://filename"
  mime_type: str
  raw_bytes: bytes
  filename: str | None
  fetched_at: datetime
  metadata: dict           # tenant_id, uploader, tags, language...
```

**Quy tắc:**

- Kiểm tra extension + MIME + magic bytes (không tin đuôi file).
- Giới hạn `max_file_size_mb`, `max_pages`.
- URL: chỉ http/https; chặn private IP, localhost, link-local, cloud metadata (SSRF); timeout; giới hạn redirect.
- Lưu bản gốc vào `data/raw/{tenant}/{hash}` (tuỳ chọn) để tái xử lý.

**Lỗi:** `UnsupportedFormatError`, `FileTooLargeError`, `FetchError` → ghi report, tiếp tục file khác.

### 1.2 Bước 2 — Parse

**Output:** `ParsedDocument`

```text
ParsedDocument:
  document_id: str         # UUID ổn định (hoặc derive từ source)
  text: str                # đã chuẩn hoá NFC
  title: str | None
  language: str | None
  sections: list[Section]  # heading + offset
  tables: list[Table]
  metadata: dict
  content_hash: str        # SHA-256 của text chuẩn hoá
```

**Quy tắc:**

- PDF: trích text theo trang; nếu trang không có text và `ocr_enabled` → OCR.
- HTML: bỏ script/style/nav; giữ heading, list, table; chuyển link thành text kèm URL.
- DOCX: paragraph + heading + table; giữ thứ tự.
- Chuẩn hoá: NFC, gộp whitespace, sửa hyphenation cuối dòng, bỏ header/footer lặp.
- Giữ mapping `char_offset` để citation chính xác.

**Lỗi:** `ParseError` (file hỏng, mã hoá lạ) → report; không raise toàn batch.

### 1.3 Bước 3 — Chunk

**Output:** `list[Chunk]`

**Chiến lược mặc định (recursive):**

1. Tách theo heading/section.
2. Trong section, tách theo paragraph.
3. Nếu paragraph > `chunk_size` token → tách theo câu.
4. Ghép lại đến gần `chunk_size`, overlap `chunk_overlap` token.
5. Không tách bảng/code block nếu `keep_tables`/`keep_code_blocks`.

**Bất biến:**

- `chunk.token_count <= chunk_size + overlap`.
- `chunk.char_start/char_end` ánh xạ đúng vào `ParsedDocument.text`.
- Chunk ID deterministic: `sha1(document_id + index + content_hash)[:16]`.
- Không sinh chunk rỗng hoặc chỉ toàn whitespace.

### 1.4 Bước 4 — Embed

**Input:** `list[str]` (batch theo `embeddings.batch_size`).

**Output:** `list[list[float]]` dimension = `embeddings.dimension`.

**Quy tắc:**

- Cache theo `(provider, model, content_hash)`; cache hit không gọi API.
- Retry 429/5xx với backoff; không retry 4xx validation.
- Validate dimension khớp config; fail fast nếu lệch.
- Normalize vector nếu `normalize=true` (cho cosine).
- Giới hạn concurrency; theo dõi token usage/chi phí.

### 1.5 Bước 5 — Index

**Vector store payload tối thiểu:**

```json
{
  "chunk_id": "...",
  "document_id": "...",
  "tenant_id": "...",
  "content": "...",
  "source": "...",
  "page": 3,
  "section": "2.1 ...",
  "content_hash": "...",
  "language": "vi",
  "created_at": "2026-..."
}
```

**Quy tắc:**

- Upsert theo `chunk_id` (idempotent).
- Batch theo `vectorstore.upsert_batch_size`.
- Nếu document đã tồn tại và `content_hash` không đổi → skip toàn bộ (trừ `force`).
- Nếu đổi → xoá chunk cũ của document trước khi upsert bản mới (tránh orphan).
- Ghi metadata vào PostgreSQL trong cùng "đơn vị công việc" logic; nếu lỗi một bên → đánh dấu job `needs_reconcile`.

### 1.6 Bước 6 — Report

```text
IngestionReport:
  job_id: str
  total: int
  succeeded: int
  skipped: int
  failed: int
  errors: list[IngestionError]   # source, stage, message
  duration_ms: int
```

Lưu vào DB + log. API trả report khi job xong.

---

## 2. Query

### 2.1 Chuẩn hoá & validate

- Trim, chuẩn hoá Unicode, giới hạn `max_query_length`.
- Query rỗng → `422`.
- Xác định `language` (request hoặc detect).
- Áp filter bắt buộc: `tenant_id` từ auth context.

### 2.2 Query rewriting (tuỳ chọn)

- Sinh tối đa `max_queries` biến thể.
- Nếu LLM lỗi → fallback dùng query gốc (không chặn luồng).
- Không rewrite nếu query quá ngắn hoặc là mã/từ khoá chính xác.

### 2.3 Retrieval

**Dense:** embed query → `VectorStore.search(vector, top_k, filters)`.

**Sparse:** BM25 trên corpus (Qdrant sparse vector hoặc index nội bộ). Nếu không hỗ trợ → fallback dense-only và log warning.

**Fusion RRF:**

```text
score(d) = Σ_i 1 / (k + rank_i(d)),  k = rrf_k (mặc định 60)
```

- Hợp nhất theo `chunk_id`.
- Chuẩn hoá score về [0,1] nếu dùng weighted.
- Dedupe theo `content_hash` (giữ score cao nhất).
- Áp `score_threshold` sau fusion.

### 2.4 Rerank (tuỳ chọn)

- Lấy `top_k` → rerank → giữ `top_n`.
- Cross-encoder: batch theo `batch_size`, chạy trong executor nếu CPU.
- LLM reranker: chấm điểm song song có giới hạn; fallback nếu lỗi.
- Nếu reranker lỗi toàn bộ → dùng thứ hạng fusion (fail soft).

### 2.5 Prompt building

- Sắp chunk theo thứ hạng, đánh số `[1]..[n]`.
- Cắt context theo `max_context_tokens`, ưu tiên chunk điểm cao; bỏ chunk vượt ngân sách.
- Chèn metadata nguồn ngắn gọn (source, page) để LLM trích dẫn.
- System prompt + template từ `configs/prompts/`, render biến an toàn.

### 2.6 Generation

- Gọi LLM với temperature thấp, timeout, retry.
- Streaming: phát token; khi kết thúc parse citation.
- Guardrails:
  - câu trả lời rỗng → fallback;
  - không có citation khi `citation_required` → đánh dấu `low_confidence` (hoặc retry 1 lần với prompt nhắc);
  - citation trỏ tới `n` không tồn tại → loại bỏ + cảnh báo;
  - phát hiện prompt injection trong output → lọc.

### 2.7 Response

```text
QueryResponse:
  answer: str
  citations: list[Citation]
  chunks: list[RetrievedChunk]   # tuỳ chọn, cho debug
  usage: {prompt_tokens, completion_tokens, cost_usd}
  latency_ms: int
  low_confidence: bool
  trace_id: str
```

---

## 3. Xoá & cập nhật tài liệu

- **Delete:** xoá vector theo filter `document_id` → xoá chunk metadata → xoá document; ghi audit. Thứ tự này đảm bảo không truy xuất được tài liệu đã xoá.
- **Update:** so `content_hash`; nếu đổi → re-index; nếu không → no-op.
- **Reconcile job:** định kỳ so sánh DB ↔ vector store, phát hiện orphan/thiếu.

## 4. Sơ đồ trạng thái job

```text
queued ──► running ──► completed
                  ├──► completed_with_errors
                  └──► failed
queued/running ──► cancelled
```

## 5. Checklist implement pipeline

- [ ] Mọi bước nhận/trả model Pydantic rõ ràng.
- [ ] Mỗi bước có thể test độc lập (không cần hạ tầng thật).
- [ ] Lỗi từng document không làm hỏng batch.
- [ ] Có progress/log theo `job_id`.
- [ ] Idempotent khi chạy lại cùng input.
- [ ] Citation offset chính xác với text gốc.
- [ ] Có metric thời gian từng bước.
