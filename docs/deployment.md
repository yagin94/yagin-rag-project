# Deployment

## 1. Môi trường

| Môi trường | Mục đích | Config | Ghi chú |
|---|---|---|---|
| `dev` | Phát triển local | `configs/config.dev.yaml` | reload, log console, rerank off |
| `staging` | Kiểm thử tích hợp | `configs/config.prod.yaml` + override | dữ liệu giả lập |
| `prod` | Người dùng thật | `configs/config.prod.yaml` | log JSON, auth bật, tracing bật |

Chọn môi trường: `RAG_ENV=dev|staging|prod` (hoặc `RAG__APP__ENV`).

---

## 2. Local (Docker Compose)

```bash
cp .env.example .env          # điền OPENAI_API_KEY
make up                       # postgres + qdrant + redis
make migrate
make dev                      # API :8000
make worker                   # terminal khác
```

Kiểm tra:

```bash
curl -s localhost:8000/health/live | jq
curl -s localhost:8000/health/ready | jq
```

---

## 3. Build image

```bash
docker build -t yagin-rag:0.1.0 .
docker run --rm -p 8000:8000 --env-file .env yagin-rag:0.1.0
```

Image dùng multi-stage, chạy user không phải root, có `HEALTHCHECK`.

---

## 4. Kubernetes

Manifests trong `deploy/k8s/`:

| File | Nội dung |
|---|---|
| `namespace.yaml` | Namespace |
| `configmap.yaml` | Biến không nhạy cảm |
| `secret.example.yaml` | Mẫu secret (không commit bản thật) |
| `deployment-api.yaml` | API replicas, probe, resource |
| `deployment-worker.yaml` | Celery worker |
| `service.yaml` | ClusterIP |
| `ingress.yaml` | TLS + host |
| `hpa.yaml` | Autoscale theo CPU/RPS |

### Nguyên tắc

- **12-factor**: config qua env/secret, không bake vào image.
- **Probes**: `liveness` → `/health/live`, `readiness` → `/health/ready`.
- **Resources**: đặt requests/limits; API chủ yếu network-bound, worker CPU/RAM cao hơn.
- **Security context**: `runAsNonRoot`, `readOnlyRootFilesystem` (trừ mount data/tmp), drop capabilities.
- **Secrets**: dùng External Secrets/Sealed Secrets; không đưa plaintext vào Git.
- **Migrations**: chạy Job riêng trước rollout (`alembic upgrade head`), không chạy trong app container.
- **Rollout**: `maxUnavailable: 0`, `maxSurge: 1`; API stateless nên an toàn.
- **PDB**: đảm bảo còn ít nhất 1 replica khi drain.

### Helm

```bash
helm upgrade --install yagin deploy/helm/rag \
  -n yagin --create-namespace \
  -f deploy/helm/rag/values.yaml \
  --set image.tag=0.1.0
```

Chart skeleton nằm ở `deploy/helm/rag/`; cần bổ sung templates (`deployment.yaml`, `service.yaml`, `ingress.yaml`, `hpa.yaml`, `_helpers.tpl`) khi triển khai thật.

---

## 5. Biến môi trường quan trọng

| Biến | Bắt buộc | Ghi chú |
|---|---|---|
| `RAG__DATABASE__URL` | ✓ | `postgresql+asyncpg://...` |
| `RAG__VECTORSTORE__URL` | ✓ | Qdrant endpoint |
| `OPENAI_API_KEY` | ✓ (nếu dùng OpenAI) | Secret |
| `RAG__LLM__MODEL` | | Mặc định `gpt-4o-mini` |
| `RAG__EMBEDDINGS__MODEL` | | Phải khớp dimension |
| `RAG__REDIS__URL` | worker | |
| `LANGFUSE_*` | optional | Tracing |
| `JWT_SECRET` | nếu bật auth | Secret |

> Đổi embedding model ⇒ phải re-index toàn bộ (dimension/không gian vector thay đổi). Ghi rõ trong migration plan.

---

## 6. Vận hành

### 6.1 Backup

- PostgreSQL: snapshot hằng ngày + PITR; test restore định kỳ.
- Qdrant: snapshot collection (`/collections/{name}/snapshots`) trước thay đổi lớn.
- Có thể rebuild vector từ `data/raw` + config nếu snapshot hỏng (chậm hơn).

### 6.2 Scale

| Thành phần | Cách scale |
|---|---|
| API | tăng replicas (stateless), HPA theo RPS/CPU |
| Worker | tăng replicas; tách queue theo loại job nếu cần |
| Qdrant | scale vertical trước, sharding/replication sau |
| PostgreSQL | read replica cho đọc metadata; connection pool |

### 6.3 Monitoring & alert

- `5xx rate > 1%` trong 5 phút.
- `p95 query latency > 5s`.
- `retrieval_hit_rate` giảm mạnh.
- `LLM error rate > 5%` hoặc `429` tăng.
- Worker queue backlog > ngưỡng.
- Disk > 80%, DB connection pool cạn.

### 6.4 Rollback

1. `kubectl rollout undo deployment/yagin-api`.
2. Nếu schema đổi: chạy migration `downgrade` tương ứng (đã test trước).
3. Nếu index đổi: trỏ lại collection cũ (giữ collection versioned `yagin_documents_vN`).

---

## 7. Checklist trước release

- [ ] `make lint typecheck test-all` pass.
- [ ] Eval trên dev set không giảm so baseline.
- [ ] Migration up/down đã test trên bản copy.
- [ ] Secret đã cấu hình ở môi trường đích.
- [ ] Backup DB + vector store trước migration.
- [ ] Dashboard/alert đã có cho service mới.
- [ ] Runbook cập nhật (`docs/runbooks/`).
- [ ] Image tag cố định (không dùng `latest`).
