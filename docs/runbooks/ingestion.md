# Runbook — Ingestion

## Khi nào dùng

- Cần nạp tài liệu mới / nạp lại toàn bộ.
- Job ingest bị kẹt, lỗi hàng loạt, hoặc số liệu chunk bất thường.

## 1. Kiểm tra trước

```bash
# Hạ tầng sẵn sàng?
curl -s localhost:8000/health/ready | jq

# Hàng đợi worker
redis-cli -u "$RAG__REDIS__URL" llen celery

# Không gian đĩa (vector snapshot + raw)
df -h
```

Kiểm tra config hiện hành:

```bash
uv run python -c "from rag.core.config import get_settings; print(get_settings().model_dump_json(indent=2))"
```

## 2. Ingest

### Qua CLI (một lần, đồng bộ)

```bash
uv run rag ingest data/raw --recursive --force
```

### Qua API (bất đồng bộ)

```bash
curl -s -X POST localhost:8000/api/v1/ingest/file \
  -F "file=@data/raw/policy.pdf" \
  -F "tenant_id=acme" | jq
# → job_id
curl -s localhost:8000/api/v1/ingest/$JOB_ID | jq
```

## 3. Xác minh

```bash
# Số document/chunk theo tenant
psql "$DATABASE_URL" -c "select tenant_id, count(*) from documents group by 1;"

# Vector count trong Qdrant
curl -s localhost:6333/collections/yagin_documents | jq '.result.points_count'

# Thử truy vấn mẫu
uv run rag query "câu hỏi kiểm tra"
```

## 4. Sự cố thường gặp

| Triệu chứng | Nguyên nhân | Xử lý |
|---|---|---|
| Job `queued` mãi | Worker chết / sai broker URL | `docker compose ps`, xem log worker, kiểm tra `CELERY_BROKER_URL` |
| Nhiều `ParseError` | PDF scan/encrypted | Bật OCR, kiểm tra quyền file, loại file hỏng |
| `dimension mismatch` | Đổi embedding model nhưng chưa re-index | Re-index toàn bộ hoặc khôi phục model cũ |
| Vector count không tăng | Upsert lỗi / filter sai | Xem log `vectorstore`, kiểm tra collection name |
| Chunk rỗng | Parser không trích được text | Kiểm tra `ParsedDocument.text`, bật OCR |
| DB có document nhưng không search được | Lỗi đồng bộ DB ↔ vector | Chạy reconcile job; kiểm tra `document_id` payload |

## 5. Re-index toàn bộ (an toàn)

1. Tạo collection mới: `yagin_documents_v2`.
2. Trỏ config `vectorstore.collection` sang collection mới.
3. Chạy ingest với `force=true`.
4. So sánh count + chạy eval smoke.
5. Chuyển traffic; giữ collection cũ 7 ngày để rollback.

## 6. Rollback

```bash
# Trỏ lại collection cũ
kubectl set env deploy/yagin-api RAG__VECTORSTORE__COLLECTION=yagin_documents
kubectl rollout status deploy/yagin-api

# Hoặc revert image
kubectl rollout undo deploy/yagin-api
```
