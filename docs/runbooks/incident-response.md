# Runbook — Incident Response

## Mức độ

| Sev | Mô tả | Thời gian phản hồi | Ví dụ |
|---|---|---|---|
| SEV-1 | Mất dịch vụ / lộ dữ liệu | 15 phút | API down toàn bộ, secret bị lộ |
| SEV-2 | Suy giảm nghiêm trọng | 30 phút | p95 > 10s, error > 20%, LLM down |
| SEV-3 | Ảnh hưởng một phần | 4 giờ | một tenant lỗi, một loại file lỗi |
| SEV-4 | Không ảnh hưởng người dùng | 1 ngày | metric sai, log nhiễu |

## 1. Nhận diện

Nguồn: alert Prometheus, báo cáo người dùng, health check, dashboard.

```bash
curl -s localhost:8000/health/ready | jq
kubectl get pods -n yagin
kubectl logs -n yagin deploy/yagin-api --tail=200
```

## 2. Triage nhanh

1. **Phạm vi:** tất cả tenant hay một tenant? tất cả endpoint hay một?
2. **Thời điểm:** thay đổi gần nhất (deploy, migration, config, model)?
3. **Dependency:** DB, Qdrant, Redis, LLM provider — cái nào lỗi?
4. **Tác động:** người dùng có nhận câu trả lời sai (nguy hiểm hơn lỗi 500) không?

## 3. Hành động theo tình huống

### API 5xx hàng loạt

```bash
kubectl rollout undo deploy/yagin-api
kubectl rollout status deploy/yagin-api
```

Nếu do dependency: bật fallback `retrieval.mode=dense`, tắt rerank, hoặc trả lỗi có kiểm soát.

### LLM provider lỗi / rate limit

- Kiểm tra status provider + key/quota.
- Bật fallback provider nếu đã cấu hình (`llm.provider`).
- Giảm `top_n`, tắt query rewrite để giảm token.
- Trả `503 DEPENDENCY_UNAVAILABLE` thay vì treo.

### Vector store chậm/chết

- Kiểm tra Qdrant health, disk, memory.
- Tạm chuyển sang replica/pgvector nếu có.
- Nếu read-only: trả kết quả từ cache + cảnh báo.

### Nghi ngờ lộ secret

1. **Revoke key ngay** ở provider.
2. Rotate secret trong secret manager, rollout.
3. Kiểm tra audit log truy cập bất thường.
4. Xoá secret khỏi Git history nếu đã commit; thông báo theo quy trình.

### Dữ liệu sai / hallucination tăng

- So sánh eval report gần nhất, kiểm tra thay đổi prompt/model/index.
- Rollback prompt version hoặc model.
- Bật `citation_required=true` + `low_confidence` nếu chưa.

## 4. Truy vết

```bash
# Trace một request
# - Lấy trace_id từ response header/body
# - Mở Langfuse/Jaeger, xem span retrieval/rerank/llm

# Log theo request
kubectl logs -n yagin deploy/yagin-api | grep "$REQUEST_ID" | jq
```

## 5. Khắc phục & đóng incident

- Xác nhận health + smoke query + eval smoke.
- Ghi timeline, root cause, impact, hành động.
- Tạo postmortem (blameless) trong vòng 48h với action item có owner + deadline.
- Cập nhật runbook/alert nếu phát hiện thiếu.

## 6. Liên hệ

| Vai trò | Người | Kênh |
|---|---|---|
| On-call | (điền) | PagerDuty |
| Tech lead | (điền) | Slack |
| Security | (điền) | security@ |

> Điền thông tin liên hệ thật trước khi đưa vào production.
