# Security Policy

## Phiên bản hỗ trợ

| Phiên bản | Hỗ trợ |
|---|---|
| 0.1.x | ✅ |

## Báo cáo lỗ hổng

**Không** tạo public issue cho lỗ hổng bảo mật.

Gửi email tới `security@yagin.example` (thay bằng địa chỉ thật khi triển khai) với:

- Mô tả lỗ hổng và mức ảnh hưởng.
- Các bước tái hiện (proof of concept nếu có).
- Phiên bản/commit bị ảnh hưởng.
- Đề xuất khắc phục (nếu có).

Chúng tôi sẽ xác nhận trong vòng 48 giờ và phối hợp disclosure có kiểm soát.

## Nguyên tắc

- Không commit secret, key, token, dữ liệu khách hàng.
- Báo cáo ngay nếu nghi ngờ secret bị lộ; revoke trước, điều tra sau.
- Tuân thủ `RULES.md` mục Security (SSRF, prompt injection, upload limits, tenant isolation).
- Dependency được audit tự động trong CI (`pip-audit`) và Dependabot.
