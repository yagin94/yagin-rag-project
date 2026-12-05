# ADR 0001 — Ghi lại các quyết định kiến trúc

- **Trạng thái:** Accepted
- **Ngày:** 2026-12-03
- **Người quyết định:** Yagin Team

## Bối cảnh

Dự án RAG cần nhiều quyết định dài hạn (vector store, model, chiến lược retrieval, cách triển khai). Nếu chỉ thảo luận trong PR/chat, kiến thức sẽ mất và dễ bị thay đổi tùy tiện.

## Quyết định

Dùng **Architecture Decision Record (ADR)** lưu trong `docs/adr/`, đặt tên `NNNN-<slug>.md`, không sửa nội dung ADR đã Accepted — thay vào đó tạo ADR mới để thay thế (supersede).

Mỗi ADR gồm: trạng thái, bối cảnh, quyết định, hệ quả, lựa chọn thay thế.

## Hệ quả

- **Tích cực:** lịch sử quyết định rõ ràng; onboarding nhanh; giảm tranh luận lặp lại.
- **Tiêu cực:** thêm một bước tài liệu cho thay đổi lớn.
- **Bắt buộc:** thay đổi interface/public behavior phải kèm ADR; review ADR cùng PR code.
