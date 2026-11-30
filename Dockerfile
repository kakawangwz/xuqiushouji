# syntax=docker/dockerfile:1
FROM python:3.14-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev --no-install-project 2>/dev/null || uv sync --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev 2>/dev/null || uv sync --no-dev

FROM python:3.14-slim AS runtime

RUN useradd --create-home --uid 10001 roster
WORKDIR /app
COPY --from=builder --chown=roster:roster /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

USER roster
EXPOSE 8000

# Override for workers, e.g.:
#   celery -A apps.worker.celery_app worker -Q reports --loglevel=INFO
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
