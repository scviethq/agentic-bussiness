# Trạm trên server của khách. Build bằng deploy/studio/build.sh, đứng ở gốc kho.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY . .
RUN uv sync --frozen --no-dev --no-editable --package site-agent

FROM python:3.12-slim
# Chạy bằng root: trạm cầm socket Docker, nên người dùng khác cũng không bớt quyền được.
COPY --from=docker:29-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:29-cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
COPY --from=build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 SITE_DIR=/site SITE_EXPORT_DIR=/export
ENTRYPOINT ["agentic-site"]
ARG AGENT_VERSION
ENV AGENT_VERSION=$AGENT_VERSION
