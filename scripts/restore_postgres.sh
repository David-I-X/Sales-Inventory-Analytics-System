#!/usr/bin/env bash
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-/home/ubuntu/sas-vertical/docker-compose.prod.yml}"
PG_USER="${PG_USER:-sasadmin}"
PG_DB="${PG_DB:-sas_vertical}"
DB_SERVICE="${DB_SERVICE:-db}"

usage() {
    echo "Uso: $0 <ruta_al_archivo.sql.gz> --yes" >&2
    echo "Ejemplo: $0 /home/ubuntu/backups/postgres/sas_vertical_20261223T030000Z.sql.gz --yes" >&2
}

if [ $# -ne 2 ] || [ "$2" != "--yes" ]; then
    usage
    exit 1
fi

BACKUP_FILE="$1"

if [ ! -f "$BACKUP_FILE" ]; then
    echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] ERROR: Backup file not found: ${BACKUP_FILE}" >&2
    exit 1
fi

if [ -f "${BACKUP_FILE}.sha256" ]; then
    echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] Verifying SHA-256 checksum..."
    sha256sum -c "${BACKUP_FILE}.sha256"
fi

echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] Verifying gzip integrity..."
gzip -t "$BACKUP_FILE"

echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] Restoring ${BACKUP_FILE} into ${PG_DB}..."
gunzip -c "$BACKUP_FILE" | docker compose -f "$COMPOSE_FILE" exec -T "$DB_SERVICE" \
    psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB"

echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] Restore completed successfully."
