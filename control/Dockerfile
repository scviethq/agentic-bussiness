# Trung tâm điều khiển: api, worker, migrate và các lệnh control.users, control.servers, control.new_env.
# Build bằng deploy/studio/build.sh. Danh sách file được vào image nằm ở Dockerfile.dockerignore bên cạnh.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY . .
RUN uv sync --frozen --no-dev --no-editable --package control

FROM python:3.12-slim
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /app
# /ai-secrets: chỗ cổng AI của Studio giữ khóa; volume mới lấy quyền của thư mục này.
RUN useradd --system --uid 10001 app && install -d -o 10001 -m 700 /ai-secrets
COPY --from=build /opt/venv /opt/venv
COPY control/alembic.ini control/alembic.ini
COPY control/migrations control/migrations
# Worker gửi gói này lên Coolify khi dựng bản chạy.
COPY bundle/compose.yaml bundle/compose.yaml
COPY bundle/older bundle/older
USER app
EXPOSE 8000
# Số này cũng là phiên bản dùng cho bản chạy mới: nâng trung tâm là nút Nâng cấp của các doanh nghiệp bật lên.
ARG BUNDLE_VERSION
ENV BUNDLE_VERSION=$BUNDLE_VERSION ALEMBIC_CONFIG=/app/control/alembic.ini
