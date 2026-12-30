# Build bằng bundle/build.sh.
# Image này giao cho khách: tầng cuối chỉ có venv của instance-api (kèm bộ máy chạy luồng) và migration, không có mã nguồn khác trong kho.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY . .
RUN uv sync --frozen --no-dev --no-editable --package instance-api

FROM python:3.12-slim
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /app
# Volume mới lấy chủ sở hữu của thư mục này, nên app ghi được khóa vào đó.
RUN useradd --system --uid 10001 app && install -d -o 10001 -m 700 /secrets /ai-secrets
COPY --from=build /opt/venv /opt/venv
COPY bundle/api/alembic.ini bundle/api/alembic.ini
COPY bundle/api/migrations bundle/api/migrations
USER app
EXPOSE 8000
# Số phiên bản nằm sẵn trong image, nên /api/health luôn nói đúng phần mềm đang chạy.
ARG BUNDLE_VERSION
ENV BUNDLE_VERSION=$BUNDLE_VERSION ALEMBIC_CONFIG=/app/bundle/api/alembic.ini
