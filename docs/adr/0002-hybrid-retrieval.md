# ADR 0002 — Hybrid retrieval với Reciprocal Rank Fusion

- **Trạng thái:** Proposed
- **Ngày:** 2026-12-03
- **Người quyết định:** Yagin Team

## Bối cảnh

Người dùng đặt câu hỏi bằng ngôn ngữ tự nhiên, nhưng tài liệu chứa nhiều thuật ngữ chuyên ngành, mã sản phẩm, tên riêng. Dense retrieval (embedding) mạnh về ngữ nghĩa nhưng yếu với từ khoá hiếm/mã chính xác. Sparse retrieval (BM25) ngược lại.

## Quyết định

Mặc định dùng **hybrid retrieval**: chạy song song dense và sparse, hợp nhất bằng **Reciprocal Rank Fusion (RRF)**:

```text
score(d) = Σ_i w_i / (k + rank_i(d))
```

- `k = 60` (config `retrieval.rrf_k`)
- `w_dense = 0.6`, `w_sparse = 0.4` (config)
- Dedupe theo `content_hash` sau fusion
- Rerank là bước tuỳ chọn sau fusion, giữ `top_n`

## Hệ quả

- **Tích cực:** tăng recall với tên riêng/mã; không phụ thuộc một loại tín hiệu; RRF không cần chuẩn hoá score giữa hai hệ.
- **Tiêu cực:** hai lần search → tăng latency; cần vector store hỗ trợ sparse (Qdrant sparse vector) hoặc BM25 index phụ; phức tạp hơn dense-only.
- **Giảm thiểu:** chạy song song; cache; cho phép config `retrieval.mode=dense` để tắt khi cần.
- **Đo lường:** so sánh Recall@10/MRR/nDCG@10 với baseline dense-only trên dev set trước khi bật mặc định.

## Lựa chọn thay thế

1. **Dense-only** — đơn giản, ít latency; loại bỏ nếu recall với mã/tên riêng không đạt.
2. **Weighted score fusion** — cần chuẩn hoá score, nhạy cảm phân phối; giữ làm option `fusion=weighted`.
3. **Cross-encoder trước fusion** — quá tốn kém ở quy mô lớn; chỉ dùng sau fusion.
