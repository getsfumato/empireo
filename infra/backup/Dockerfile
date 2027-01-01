FROM alpine:3.22
# The version of the server, 16: what a newer pg_restore sends, an older server refuses. They go up together.
RUN apk add --no-cache rclone postgresql16-client tzdata
COPY backup.sh restore.sh loop.sh /usr/local/bin/
CMD ["loop.sh"]
