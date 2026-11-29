FROM node:22-bookworm-slim AS frontend
WORKDIR /ui
COPY checkout/frontend/package*.json ./
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi
COPY checkout/frontend/ ./
RUN npm run build && test -s dist/index.html

FROM python:3.12-slim
# Match the production PostgreSQL sslrootcert path; keep TLS verification enabled.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && mkdir -p /opt/disha \
    && curl --fail --silent --show-error --location --retry 3 \
       https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem \
       -o /opt/disha/rds-ca.pem \
    && chmod 644 /opt/disha/rds-ca.pem \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system checkout
COPY checkout checkout
COPY --from=frontend /ui/dist checkout/frontend/dist
COPY recovery-agent/recovery recovery-agent/recovery
COPY pdep pdep
COPY alembic.ini .
COPY migrations migrations
RUN mkdir -p /tmp/checkout-db && chown -R checkout:checkout /app /tmp/checkout-db
ENV PDEP_DB=/tmp/checkout-db/checkout-v2.sqlite3
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
  CMD curl -f http://localhost:8080/healthz || exit 1
USER checkout
RUN python -c "import ssl; ctx = ssl.create_default_context(cafile='/opt/disha/rds-ca.pem'); assert ctx.cert_store_stats()['x509_ca'] > 0"
CMD ["sh", "-ec", "if [ -n \"$DATABASE_URL\" ]; then alembic upgrade head; fi; exec uvicorn checkout.server:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
