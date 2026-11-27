FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN groupadd --gid 10001 appgroup && \
    useradd --uid 10001 --gid appgroup --create-home --shell /usr/sbin/nologin appuser && \
    mkdir -p /app/data && chown -R appuser:appgroup /app

COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --no-install-project

COPY src ./src
COPY seed_docs ./seed_docs
RUN uv sync --no-dev && chown -R appuser:appgroup /app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src"

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.getenv('PORT', '8000'); path = os.getenv('HEALTH_PATH', '/api/v1/health'); urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=2)" || exit 1

CMD ["uvicorn", "secureshare.main:app", "--host", "0.0.0.0", "--port", "8000"]
