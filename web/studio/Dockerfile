# Giao diện Studio và cổng vào của api. Build bằng deploy/studio/build.sh, đứng ở thư mục web:
# trang xem trước màn hình dùng lại các khối của Workspace.
FROM --platform=$BUILDPLATFORM node:24-alpine AS build
RUN npm install -g pnpm@10.17.0
WORKDIR /src/studio
COPY studio/package.json studio/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . /src/
RUN pnpm build

FROM nginx:1.27-alpine
COPY studio/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/studio/dist /usr/share/nginx/html
