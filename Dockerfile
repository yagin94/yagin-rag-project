# syntax=docker/dockerfile:1.7
# =============================================================================
# Build stage
# =============================================================================
FROM python:3.15-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# 1) Cài dependencies trước để tận dụng layer cache
COPY pyproject.toml ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev --no-install-project

# 2) Copy source và cài package
COPY src ./src
COPY README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev

# =============================================================================
# Runtime stage
# =============================================================================
FROM python:3.15-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH" \
    RAG__APP__ENV=prod

RUN groupadd --system --gid 1001 rag \
    && useradd --system --uid 1001 --gid rag --create-home rag

WORKDIR /app

COPY --from=builder --chown=rag:rag /app/.venv /app/.venv
COPY --chown=rag:rag src ./src
COPY --chown=rag:rag configs ./configs

RUN mkdir -p /app/data && chown -R rag:rag /app/data

USER rag

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health/live')" || exit 1

CMD ["uvicorn", "rag.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
