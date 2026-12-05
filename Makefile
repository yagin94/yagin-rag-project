.DEFAULT_GOAL := help
SHELL := /bin/bash
ENV ?= dev
PATH_IN ?= data/raw
Q ?=
PY := uv run

.PHONY: help install sync dev worker beat up down logs migrate revision \
        lint format format-check typecheck test test-all cov secrets \
        ingest query eval pre-commit clean

help: ## Hiển thị danh sách lệnh
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install: sync ## Cài đặt dependencies (alias)
sync: ## Cài dependencies + pre-commit hooks
	uv sync --all-extras
	$(PY) pre-commit install

dev: ## Chạy API ở chế độ reload
	RAG_ENV=$(ENV) $(PY) uvicorn rag.api.app:app --reload --host 0.0.0.0 --port 8000

worker: ## Chạy Celery worker
	$(PY) celery -A rag.workers.celery_app worker --loglevel=INFO --concurrency=4

beat: ## Chạy Celery beat
	$(PY) celery -A rag.workers.celery_app beat --loglevel=INFO

up: ## Khởi động hạ tầng local (postgres, qdrant, redis)
	docker compose up -d postgres qdrant redis

down: ## Dừng toàn bộ stack
	docker compose down

logs: ## Xem log stack
	docker compose logs -f --tail=100

migrate: ## Chạy migration lên head
	$(PY) alembic upgrade head

revision: ## Tạo migration mới (m="message")
	$(PY) alembic revision --autogenerate -m "$(m)"

lint: ## Kiểm tra lint
	$(PY) ruff check src tests scripts

format: ## Format code
	$(PY) ruff format src tests scripts
	$(PY) ruff check --fix src tests scripts

format-check: ## Kiểm tra format (CI)
	$(PY) ruff format --check src tests scripts

typecheck: ## Kiểm tra type
	$(PY) mypy src

test: ## Chạy unit test
	$(PY) pytest -m "not integration and not e2e and not llm"

test-all: ## Chạy unit + integration
	$(PY) pytest -m "not e2e and not llm"

cov: ## Chạy test kèm coverage
	$(PY) pytest -m "not integration and not e2e and not llm" --cov=rag --cov-report=term-missing --cov-report=html

secrets: ## Quét secret trong các file đã track
	$(PY) detect-secrets-hook --baseline .secrets.baseline $$(git ls-files)

ingest: ## Ingest tài liệu: make ingest PATH_IN=... 
	$(PY) rag ingest "$(PATH_IN)"

query: ## Hỏi đáp: make query Q="..."
	$(PY) rag query "$(Q)"

eval: ## Chạy đánh giá
	$(PY) rag eval --dataset data/eval/dataset.jsonl

pre-commit: ## Chạy toàn bộ pre-commit
	$(PY) pre-commit run --all-files

clean: ## Xoá cache/build artifacts
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage dist build
