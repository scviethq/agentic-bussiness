# Trang Workspace và cổng vào của bản chạy. Build bằng bundle/build.sh, từ gốc kho.
FROM --platform=$BUILDPLATFORM node:24-alpine AS build
RUN npm install -g pnpm@10.17.0
WORKDIR /src
COPY web/workspace/package.json web/workspace/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/workspace .
RUN pnpm build

FROM nginx:1.27-alpine
# Khi khởi động, image nginx thay ${API_HOST} rồi ghi ra conf.d. Chỉ thay biến này, không đụng $host và các biến của nginx.
COPY bundle/web/nginx.conf /etc/nginx/templates/default.conf.template
ENV API_HOST=api NGINX_ENVSUBST_FILTER=^API_HOST$
COPY --from=build /src/dist/assets /usr/share/nginx/html/assets
COPY --from=build /src/dist/index.html /usr/share/nginx/index.html.template
COPY bundle/web/nap-file.html /usr/share/nginx/html/nap-file.html
COPY bundle/web/render-index.sh /docker-entrypoint.d/40-render-index.sh
RUN chmod +x /docker-entrypoint.d/40-render-index.sh
