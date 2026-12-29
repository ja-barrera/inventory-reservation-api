FROM postgres:16.16-alpine3.25@sha256:e7642ac3e515e24afb33f63eb6a21f3326e4c0ae6110129f5ef206ee48502c93
# Start as postgres directly. The entrypoint never needs a root-to-postgres switch.
RUN apk add --no-cache --upgrade busybox=1.38.0-r13 && rm /usr/local/bin/gosu
USER postgres
