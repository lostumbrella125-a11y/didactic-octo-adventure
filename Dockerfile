# syntax=docker/dockerfile:1.7
#
# Backend image: FastAPI server (server/) + answer pipeline (src/) + verse DB (data/gita.sqlite).
# Run by docker-compose.yml; see DEPLOY.md. The same image also runs the daily users-DB backup.
#
# Build args:
#   SERVER_SRC   folder holding the server package and its requirements.txt (default: server).
#                Only the test harness changes it (deploy/test/stub_server).
# Optional build secret:
#   build_ca     extra CA bundle for builds behind a TLS-intercepting proxy. Used only during
#                the pip install / model download steps; never stored in the image.

FROM python:3.13-slim

ARG SERVER_SRC=server

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src:/app/server \
    GITA_MODEL_CACHE=/opt/models/fastembed \
    GITA_DB_PATH=/app/data/gita.sqlite \
    GITA_DB=/app/data/gita.sqlite \
    USERS_DB_PATH=/data/users.sqlite \
    GITA_ISSUES_PATH=/data/issues.jsonl \
    PORT=8000

# Fixed uid/gid 10001 so volume ownership stays stable across rebuilds.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /home/app --create-home --shell /usr/sbin/nologin app \
 && mkdir -p /app /data /backups /opt/models \
 && chown app:app /data /backups /opt/models

WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY requirements.txt /app/requirements.txt
COPY ${SERVER_SRC}/requirements.txt /app/server-requirements.txt
RUN --mount=type=secret,id=build_ca,required=false \
    if [ -s /run/secrets/build_ca ]; then \
      export PIP_CERT=/run/secrets/build_ca SSL_CERT_FILE=/run/secrets/build_ca REQUESTS_CA_BUNDLE=/run/secrets/build_ca; \
    fi \
 && pip install -r /app/requirements.txt -r /app/server-requirements.txt

# Pre-download the embedding model (BAAI/bge-small-en-v1.5, ~130 MB) so the first query
# doesn't fetch it. Done as the app user so fastembed owns its cache at runtime.
USER app
RUN --mount=type=secret,id=build_ca,required=false,uid=10001 \
    if [ -s /run/secrets/build_ca ]; then \
      export SSL_CERT_FILE=/run/secrets/build_ca REQUESTS_CA_BUNDLE=/run/secrets/build_ca CURL_CA_BUNDLE=/run/secrets/build_ca; \
    fi \
 && python -c "from fastembed import TextEmbedding; m = TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/opt/models/fastembed'); assert len(list(m.query_embed(['warm up']))[0]) == 384"
USER root

# Code and data. Owned by root and not writable by the app user: the verse DB is read-only.
COPY data/gita.sqlite /app/data/gita.sqlite
COPY src/ /app/src/
COPY ${SERVER_SRC}/ /app/server/
COPY deploy/backup.py deploy/healthcheck.py /app/deploy/
RUN chmod -R a+rX,go-w /app && chmod 0444 /app/data/gita.sqlite

USER app
EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "/app/deploy/healthcheck.py"]

# --timeout-keep-alive is longer than Caddy's upstream keepalive (30 s), so Caddy never reuses a
# connection uvicorn is just closing (that race shows up as random 502s).
CMD ["sh", "-c", "exec uvicorn gita_server.app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 75"]
