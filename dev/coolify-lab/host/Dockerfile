# Đóng vai một server Linux: có sshd cho Coolify vào và Docker riêng bên trong.
FROM docker:29-dind
RUN apk add --no-cache openssh bash curl jq git coreutils openssl && ssh-keygen -A && mkdir -p /data/coolify /tls
RUN sed -i 's#^root:.*#root:x:0:0:root:/root:/bin/bash#' /etc/passwd && echo 'root:*' | chpasswd -e \
    && echo 'PermitRootLogin prohibit-password' >> /etc/ssh/sshd_config
COPY --chmod=755 start.sh /start.sh
CMD ["/start.sh"]
