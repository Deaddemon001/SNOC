# syntax=docker/dockerfile:1
FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SMARTNOC_CONTAINER_MODE=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends iputils-ping \
    && rm -rf /var/lib/apt/lists/* \
    && install -m 0755 /usr/bin/ping /usr/local/bin/ping \
    && groupadd --gid 10001 snoc && useradd --uid 10001 --gid 10001 --no-create-home snoc \
    && install -d -o snoc -g snoc /app/data/service-state /app/backups /app/logs
COPY requirements-linux.txt ./
RUN pip install --no-cache-dir -r requirements-linux.txt
COPY api.py noc_config.py alert_engine.py olt_connector.py network_map.py ./
COPY vsol_mib.py trap_receiver.py syslog_server.py tftp_server.py gen_cert.py ./
COPY --from=frontend /build/dist /app/frontend/dist
USER snoc
EXPOSE 5000/tcp 1162/udp 5141/udp 1069/udp
CMD ["python", "api.py"]
