# Contributing

Cảm ơn bạn muốn đóng góp cho Yagin RAG. Vui lòng đọc [`AGENTS.md`](./AGENTS.md) và [`RULES.md`](./RULES.md) — hai file này là chuẩn bắt buộc.

## Quy trình

1. Tạo issue mô tả vấn đề/tính năng.
2. Fork hoặc tạo nhánh: `feat/...`, `fix/...`, `docs/...`, `refactor/...`.
3. Cài môi trường:

   ```bash
   uv sync --all-extras
   cp .env.example .env
   pre-commit install
   ```

4. Implement + viết test.
5. Chạy kiểm tra:

   ```bash
   make lint
   make typecheck
   make test
   ```

6. Mở PR theo template, mô tả rõ hành vi thay đổi và cách kiểm tra.

## Commit

Theo [Conventional Commits](https://www.conventionalcommits.org/):

```text
feat(retrieval): add reciprocal rank fusion
fix(ingestion): handle encrypted PDF gracefully
docs(adr): record vector store choice
```

## Thay đổi lớn

- Viết ADR trong `docs/adr/` trước khi implement.
- Cập nhật `configs/config.yaml`, `.env.example`, `docs/` tương ứng.
- Nếu ảnh hưởng retrieval/generation: chạy eval và đính kèm report.

## Báo lỗi bảo mật

**Không** mở public issue. Xem [`SECURITY.md`](./SECURITY.md).
