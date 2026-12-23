FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

# Dependencies first, in their own layer: a code change then rebuilds in seconds.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
RUN uv sync --frozen --no-dev

RUN useradd --create-home hani
USER hani
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# Migrations are additive, so applying them before the new code starts is safe for a single instance.
CMD ["sh", "-c", "alembic upgrade head && uvicorn hani_api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
