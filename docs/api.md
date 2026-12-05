# API Contract (dự kiến)

Base URL: `/api/v1` · Auth: Bearer JWT (bật bằng `security.require_auth`) · Content-Type: `application/json`

> Đây là hợp đồng mục tiêu. Khi implement, FastAPI là nguồn sự thật cuối cùng (`/docs`, `/openapi.json`).
> Mọi response lỗi dùng envelope thống nhất bên dưới.

## Error envelope

```json
{
  "detail": "Document not found",
  "code": "DOCUMENT_NOT_FOUND",
  "request_id": "req_01J..."
}
```

| HTTP | `code` | Khi nào |
|---|---|---|
| 400 | `BAD_REQUEST` | Input không hợp lệ về ngữ nghĩa |
| 401 | `UNAUTHORIZED` | Thiếu/sai token |
| 403 | `FORBIDDEN` | Không có quyền với tenant/tài nguyên |
| 404 | `NOT_FOUND` | Không tìm thấy document/job |
| 409 | `CONFLICT` | Trùng tài nguyên, job đang chạy |
| 422 | `VALIDATION_ERROR` | Pydantic validation |
| 429 | `RATE_LIMITED` | Vượt rate limit |
| 500 | `INTERNAL_ERROR` | Lỗi không mong đợi |
| 503 | `DEPENDENCY_UNAVAILABLE` | DB/vector store/LLM không sẵn sàng |

---

## Health

### `GET /health/live`

Process còn sống. Không kiểm tra dependency.

```json
{ "status": "ok", "version": "0.1.0" }
```

### `GET /health/ready`

Kiểm tra PostgreSQL, vector store, Redis.

```json
{
  "status": "ok",
  "checks": { "postgres": "ok", "vectorstore": "ok", "redis": "ok" }
}
```

Trả `503` nếu bất kỳ check nào fail.

---

## Ingest

### `POST /ingest/file`

`multipart/form-data`

| Field | Kiểu | Bắt buộc | Mô tả |
|---|---|---|---|
| `file` | file | ✓ | Tài liệu |
| `tenant_id` | string | | Mặc định từ auth |
| `tags` | string[] | | Nhãn |
| `force` | bool | | Re-index dù hash không đổi |

**Response `202`:**

```json
{ "job_id": "job_01J...", "status": "queued", "document_id": "doc_01J..." }
```

### `POST /ingest/url`

```json
{ "url": "https://example.com/doc", "tenant_id": "acme", "tags": ["faq"] }
```

Response `202` giống trên. URL được kiểm tra SSRF.

### `POST /ingest/batch`

```json
{ "paths": ["data/raw/a.pdf", "data/raw/b.md"], "force": false }
```

Chỉ bật ở môi trường nội bộ (admin scope).

### `GET /ingest/{job_id}`

```json
{
  "job_id": "job_01J...",
  "status": "completed_with_errors",
  "total": 10,
  "succeeded": 9,
  "skipped": 0,
  "failed": 1,
  "errors": [
    { "source": "a.pdf", "stage": "parse", "message": "Encrypted PDF" }
  ],
  "duration_ms": 4231
}
```

`status`: `queued | running | completed | completed_with_errors | failed | cancelled`.

### `POST /ingest/{job_id}/cancel`

`202` nếu job còn trong hàng đợi/đang chạy.

---

## Query

### `POST /query`

```json
{
  "query": "Chính sách hoàn tiền là gì?",
  "top_k": 20,
  "top_n": 6,
  "filters": { "document_id": null, "language": "vi", "tags": ["policy"] },
  "stream": false
}
```

| Field | Mặc định | Ghi chú |
|---|---|---|
| `query` | — | 1..`max_query_length` ký tự |
| `top_k` | config | Số chunk retrieval |
| `top_n` | config | Số chunk sau rerank/đưa vào prompt |
| `filters` | null | Áp thêm, luôn AND với tenant filter |
| `stream` | false | SSE nếu true |

**Response `200`:**

```json
{
  "answer": "Chính sách hoàn tiền trong 30 ngày [1]...",
  "citations": [
    {
      "index": 1,
      "chunk_id": "chk_...",
      "document_id": "doc_...",
      "source": "policy.pdf",
      "page": 4,
      "quote": "..."
    }
  ],
  "usage": { "prompt_tokens": 1200, "completion_tokens": 180, "cost_usd": 0.0007 },
  "low_confidence": false,
  "latency_ms": 842,
  "trace_id": "4bf92f..."
}
```

**Streaming:** `text/event-stream`

```text
event: token
data: {"text":"Chính"}

event: token
data: {"text":" sách"}

event: done
data: {"citations":[...],"usage":{...},"low_confidence":false}
```

### `POST /query/retrieve` (debug)

Chỉ trả chunk + score, không gọi LLM. Dùng để tuner retrieval, yêu cầu scope admin.

---

## Documents

### `GET /documents`

Query: `limit` (≤100), `offset`, `tenant_id`, `status`, `q`.

```json
{
  "items": [
    {
      "document_id": "doc_...",
      "title": "Policy",
      "source": "policy.pdf",
      "status": "indexed",
      "chunk_count": 42,
      "created_at": "2026-01-01T00:00:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

### `GET /documents/{document_id}`

Chi tiết + metadata + thống kê chunk.

### `GET /documents/{document_id}/chunks`

Phân trang chunk (nội dung + vị trí) để debug citation.

### `DELETE /documents/{document_id}`

`204`. Xoá vector + metadata + audit log.

---

## Feedback

### `POST /feedback`

```json
{
  "query_id": "qry_...",
  "rating": 1,
  "comment": "Thiếu thông tin về thời hạn",
  "citation_ids": ["chk_..."]
}
```

`rating`: `-1 | 0 | 1`. Dùng để xây dataset eval và cải thiện retrieval.

---

## Auth & phân quyền (dự kiến)

- `Authorization: Bearer <jwt>`; JWT chứa `sub`, `tenant_id`, `scopes`.
- Scope: `query:read`, `documents:read`, `documents:write`, `ingest:write`, `admin`.
- Tenant filter inject từ token, không nhận từ body.
- Rate limit theo `sub` + tenant.

---

## Versioning

- Breaking change → tăng prefix `/api/v2`, giữ `/v1` trong thời gian chuyển đổi.
- Field mới thêm là non-breaking; không đổi kiểu field đã publish.
- Deprecation: header `Sunset` + log cảnh báo.
