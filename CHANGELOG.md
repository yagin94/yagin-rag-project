# Changelog

Mọi thay đổi đáng chú ý của dự án được ghi lại trong file này.
Định dạng theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/) và tuân thủ [Semantic Versioning](https://semver.org/lang/vi/).

## [Unreleased]

### Added

- Khung dự án RAG đầy đủ: cấu trúc `src/rag/`, tests, configs, docs, deploy.
- `AGENTS.md` (hướng dẫn agent) và `RULES.md` (quy tắc kỹ thuật).
- Config mặc định/dev/prod + prompt templates versioned.
- Docker Compose (PostgreSQL + pgvector, Qdrant, Redis, API, worker, beat).
- CI skeleton (lint, typecheck, test) và pre-commit.
- ADR mẫu và tài liệu kiến trúc/luồng dữ liệu.

### Changed

- Không có.

### Fixed

- Không có.
