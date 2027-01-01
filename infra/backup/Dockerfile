FROM alpine:3.22
# pg_dump reads servers of its own version and older ones
RUN apk add --no-cache rclone postgresql17-client tzdata
COPY backup.sh restore.sh loop.sh /usr/local/bin/
CMD ["loop.sh"]
