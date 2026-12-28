FROM postgres:17-alpine
COPY --chmod=755 backup.sh restore.sh result.sh /usr/local/bin/
ENTRYPOINT ["backup.sh"]
