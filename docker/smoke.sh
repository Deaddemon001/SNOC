#!/bin/sh
set -eu

export COMPOSE_PROJECT_NAME="snoc-smoke-$$"
export SNOC_IMAGE="${SNOC_IMAGE:-snoc:smoke}"
export SNOC_EXPECTED_VERSION="${SNOC_EXPECTED_VERSION:-0.6.3}"
export SMARTNOC_PUBLIC_ORIGIN=http://127.0.0.1:18080
export SNOC_WEB_BIND_IP=127.0.0.1 SNOC_COLLECTOR_BIND_IP=127.0.0.1
export SNOC_WEB_PORT=18080 SNOC_SYSLOG_PORT=15141 SNOC_SNMP_PORT=11162 SNOC_TFTP_PORT=11069
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
export SNOC_DB_PASSWORD="$(openssl rand -hex 24)"
export SMARTNOC_INITIAL_ADMIN_PASSWORD="$(openssl rand -hex 24)"

cleanup() {
    result=$?
    if [ "$result" -ne 0 ]; then
        docker compose --profile collectors logs --tail=70
    fi
    docker compose --profile collectors down --volumes
    exit "$result"
}
trap cleanup EXIT

test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$SNOC_IMAGE")" = linux/amd64
docker compose --profile collectors up --wait --wait-timeout 120 --pull missing
docker compose exec -T web ping -c 1 -W 5 db
python3 docker/smoke.py
docker compose --profile collectors up --force-recreate --wait --wait-timeout 120
SNOC_VERIFY_PERSISTENCE=1 python3 docker/smoke.py
