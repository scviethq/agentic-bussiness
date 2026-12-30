FROM nginx:1.27-alpine
# Khi khởi động, image nginx thay ${API_HOST} rồi ghi ra conf.d. Chỉ thay biến này, không đụng $host và các biến của nginx.
COPY nginx.conf /etc/nginx/templates/default.conf.template
ENV API_HOST=api NGINX_ENVSUBST_FILTER=^API_HOST$
COPY index.html /usr/share/nginx/index.html.template
COPY nap-file.html /usr/share/nginx/html/nap-file.html
COPY render-index.sh /docker-entrypoint.d/40-render-index.sh
RUN chmod +x /docker-entrypoint.d/40-render-index.sh
