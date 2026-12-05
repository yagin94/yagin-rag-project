# Đánh giá chất lượng (Evaluation)

Mục tiêu: mọi thay đổi ảnh hưởng **retrieval** hoặc **generation** phải có bằng chứng định lượng là không tệ đi.

## 1. Dataset

### 1.1 Định dạng

`data/eval/dataset.jsonl` — mỗi dòng một mẫu:

```json
{
  "id": "q001",
  "question": "Chính sách hoàn tiền áp dụng trong bao lâu?",
  "ground_truth": "Khách hàng được hoàn tiền trong vòng 30 ngày kể từ ngày mua.",
  "relevant_doc_ids": ["doc_abc"],
  "relevant_chunk_ids": ["chk_123"],
  "metadata": { "language": "vi", "category": "policy", "difficulty": "easy" }
}
```

- `relevant_chunk_ids` cần cho metric retrieval chi tiết; `relevant_doc_ids` là mức tối thiểu.
- Tách **dev set** (tune) và **test set** (chỉ báo cáo, không dùng để chọn hyperparameter).
- Giữ bộ câu hỏi "không có đáp án" (unanswerable) để đo khả năng từ chối.

### 1.2 Kích thước tối thiểu

| Giai đoạn | Số mẫu |
|---|---|
| Smoke | 20 |
| Dev | 100–200 |
| Regression | 300+ |

### 1.3 Xây dataset

1. Lấy từ log query thật + feedback (đã ẩn danh).
2. Người có chuyên môn viết ground truth + gán relevant chunk.
3. Review chéo; thống nhất guideline.
4. Version dataset (`dataset.v1.jsonl`) — không sửa đè.

---

## 2. Metric retrieval

Với mỗi câu hỏi, lấy top-K chunk:

| Metric | Ý nghĩa | Công thức |
|---|---|---|
| **Recall@K** | Tỉ lệ chunk liên quan được lấy | `|retrieved ∩ relevant| / |relevant|` |
| **Precision@K** | Tỉ lệ chunk lấy về là liên quan | `|retrieved ∩ relevant| / K` |
| **MRR** | Vị trí chunk liên quan đầu tiên | `1 / rank_first_relevant` |
| **nDCG@K** | Chất lượng xếp hạng có trọng số vị trí | `DCG@K / IDCG@K` |
| **Hit@K** | Có ít nhất 1 chunk liên quan | `1 nếu có, ngược lại 0` |

Báo cáo trung bình trên toàn dataset + breakdown theo `category`, `language`, `difficulty`.

---

## 3. Metric generation

| Metric | Ý nghĩa | Cách đo |
|---|---|---|
| **Faithfulness** | Câu trả lời có được context hỗ trợ? | RAGAS / LLM judge |
| **Answer relevancy** | Trả lời đúng câu hỏi? | RAGAS / embedding similarity |
| **Context precision** | Chunk lấy về có hữu ích? | RAGAS |
| **Context recall** | Có lấy đủ thông tin cần? | RAGAS (cần ground truth) |
| **Citation coverage** | Tỉ lệ khẳng định có citation hợp lệ | Custom |
| **Answer correctness** | So khớp với ground truth | LLM judge + human spot-check |
| **Refusal accuracy** | Từ chối đúng khi không có đáp án | Custom |

### Custom metric: citation coverage

```text
coverage = (# câu/khẳng định có citation trỏ tới chunk tồn tại) / (# khẳng định)
```

Ngưỡng mục tiêu: `>= 0.9` với câu trả lời có thông tin; `low_confidence` phải bật nếu `< 0.5`.

---

## 4. Quy trình chạy

```bash
# 1. Đảm bảo index đã sẵn sàng
uv run rag ingest data/eval/corpus

# 2. Chạy eval
uv run rag eval --dataset data/eval/dataset.v1.jsonl --output data/eval/reports/run-$(date +%F)

# 3. So sánh với baseline
uv run rag eval compare data/eval/reports/run-A data/eval/reports/run-B
```

Report gồm:

- `summary.json`: metric trung bình + CI.
- `per_question.jsonl`: điểm từng mẫu + lý do (LLM judge).
- `failures.md`: các mẫu điểm thấp, nhóm theo nguyên nhân (retrieval miss, hallucination, citation sai).
- `config_snapshot.yaml`: config + git SHA + model version để tái lập.

---

## 5. Ngưỡng chất lượng (gợi ý)

| Metric | Ngưỡng tối thiểu | Mục tiêu |
|---|---|---|
| Recall@10 | 0.80 | 0.90 |
| MRR | 0.60 | 0.75 |
| nDCG@10 | 0.65 | 0.80 |
| Faithfulness | 0.85 | 0.92 |
| Answer relevancy | 0.80 | 0.90 |
| Citation coverage | 0.90 | 0.97 |
| Refusal accuracy | 0.85 | 0.95 |

Ngưỡng phải điều chỉnh theo domain; ghi rõ trong PR nếu thay đổi.

---

## 6. A/B & regression

- Mỗi PR thay đổi retrieval/generation: chạy eval trên **dev set**, đính kèm report.
- Chỉ chạy test set khi chuẩn bị release.
- So sánh paired (cùng câu hỏi) + bootstrap CI; không chỉ so trung bình.
- Nếu metric giảm > 2% ở bất kỳ nhóm quan trọng → cần giải thích hoặc rollback.
- Lưu baseline đã duyệt trong `data/eval/baselines/`.

---

## 7. Lỗi thường gặp & cách xử lý

| Triệu chứng | Nguyên nhân | Hành động |
|---|---|---|
| Recall thấp | Chunk quá lớn/nhỏ, embedding kém, thiếu BM25 | Tune chunk, thử model khác, bật hybrid |
| Faithfulness thấp | Prompt lỏng, context nhiễu | Siết prompt, rerank, giảm top_n |
| Citation sai | Offset sai, map index sai | Kiểm tra chunk offset, test mapping |
| Trả lời chung chung | Context thiếu, câu hỏi mơ hồ | Query rewrite, hỏi lại, cải thiện tài liệu |
| Từ chối quá nhiều | Threshold cao, retrieval miss | Hạ threshold, tăng top_k, kiểm tra index |
| Chi phí cao | Context dài, model đắt | Giảm top_n, cache, model rẻ hơn cho rerank |

---

## 8. Đạo đức & riêng tư

- Không đưa dữ liệu thật chứa PII vào dataset commit.
- Ẩn danh hoá trước khi dùng log thật.
- LLM judge có thể thiên lệch; spot-check thủ công ≥ 10% mẫu.
- Ghi rõ model judge + version khi báo cáo.
