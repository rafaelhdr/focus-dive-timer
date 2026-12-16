# Production image. Dependencies are installed at build time from uv.lock;
# the container starts the venv's fastapi directly, so nothing is synced or
# downloaded at boot and dev-only packages are never installed.
FROM ghcr.io/astral-sh/uv:0.11.32 AS uv

FROM python:3.14-slim AS builder

COPY --from=uv /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

COPY pyproject.toml uv.lock /app/
RUN uv sync --locked --no-dev

COPY . /app

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin app

WORKDIR /app

# Owned by root and read-only for the app user.
COPY --from=builder /app /app

USER 10001

EXPOSE 8000

# Liveness only (/health does not touch Mongo or Redis); /health/ready reports
# dependency status for the platform's readiness check.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

CMD ["fastapi", "run", "src/focusdive_api/main.py", "--host", "0.0.0.0", "--port", "8000"]
