# Build từ gốc kho: docker build -f bundle/api/Dockerfile .
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY . .
RUN uv sync --frozen --no-dev --package instance-api \
    && useradd --system --uid 10001 app
USER app
EXPOSE 8000
