FROM python:3.13-alpine3.23@sha256:bf88c40985006a79ca25458159a4da1dffc457f9ae234e948b2d6df56ca5ebd2

RUN apk add --no-cache openssh-client-default \
    && addgroup -g 65532 ontlog \
    && adduser -D -H -u 65532 -G ontlog -s /sbin/nologin ontlog

COPY relay.py /opt/ont-log-collector/relay.py
USER 65532:65532
ENTRYPOINT ["python", "-u", "/opt/ont-log-collector/relay.py"]
