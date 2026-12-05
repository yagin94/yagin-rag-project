# Notebooks

Thư mục cho khám phá dữ liệu và thử nghiệm **không** phải production code.

## Quy ước

- Đặt tên: `NN_<mục-đích>.ipynb` (ví dụ `01_explore_documents.ipynb`).
- Không commit output chứa PII/dữ liệu thật.
- Logic ổn định → chuyển vào `src/rag/` kèm test; notebook chỉ để khám phá.
- Không import notebook từ code production.
- Nếu thêm dependency chỉ dùng cho notebook, cân nhắc extra `docs` hoặc ghi rõ trong cell đầu.

## Gợi ý notebook

1. `01_explore_documents.ipynb` — thống kê độ dài, ngôn ngữ, loại file.
2. `02_chunking_experiments.ipynb` — so sánh chunk size/overlap.
3. `03_retrieval_debug.ipynb` — xem score dense/sparse/fusion cho một query.
4. `04_eval_analysis.ipynb` — phân tích failure từ report.
