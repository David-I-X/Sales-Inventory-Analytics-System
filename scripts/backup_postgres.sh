#!/usr/bin/env bash
set -euo pipefail
umask 077

COMPOSE_FILE="${COMPOSE_FILE:-/home/ubuntu/sas-vertical/docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-/home/ubuntu/backups/postgres}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
PG_USER="${PG_USER:-sasadmin}"
PG_DB="${PG_DB:-sas_vertical}"
DB_SERVICE="${DB_SERVICE:-db}"

TIMESTAMP="$(date -u +'%Y%m%dT%H%M%SZ')"
FINAL_FILE="${BACKUP_DIR}/${PG_DB}_${TIMESTAMP}.sql.gz"
TMP_FILE="${FINAL_FILE}.tmp"

cleanup() {
    rm -f "$TMP_FILE"
}
trap cleanup EXIT

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] Starting PostgreSQL backup for ${PG_DB}..."

docker compose -f "$COMPOSE_FILE" exec -T "$DB_SERVICE" \
    pg_dump -U "$PG_USER" -d "$PG_DB" --no-owner --no-privileges --clean --if-exists \
    | gzip -9 > "$TMP_FILE"

if [ ! -s "$TMP_FILE" ]; then
    echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] ERROR: Backup file is empty." >&2
    exit 1
fi

gzip -t "$TMP_FILE"

if ! gzip -dc "$TMP_FILE" | awk 'NR<=25 && /PostgreSQL database dump/ {found=1} END {exit !found}'; then
    echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] ERROR: Backup does not contain a valid PostgreSQL dump header." >&2
    exit 1
fi

mv "$TMP_FILE" "$FINAL_FILE"
chmod 600 "$FINAL_FILE"
sha256sum "$FINAL_FILE" > "${FINAL_FILE}.sha256"
chmod 600 "${FINAL_FILE}.sha256"

# Safe rotation: remove expired dumps while always keeping the newly created backup.
find "$BACKUP_DIR" -maxdepth 1 -type f \
    \( -name "${PG_DB}_*.sql.gz" -o -name "${PG_DB}_*.sql.gz.sha256" \) \
    ! -path "$FINAL_FILE" \
    ! -path "${FINAL_FILE}.sha256" \
    -mtime +"$RETENTION_DAYS" \
    -delete

SIZE="$(du -h "$FINAL_FILE" | awk '{print $1}')"
echo "[$(date -u +'%Y-%m-%dT%H:%M:%SZ')] Backup completed: file=${FINAL_FILE} size=${SIZE} retention_days=${RETENTION_DAYS}"
