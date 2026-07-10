#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
source "$DIR/.deploy-state.env"

RG="skw-rg"
PG="skw-pg-${SUFFIX}"
HOST="${PG}.postgres.database.azure.com"
PG_USER="skwadmin"
PG_DB="postgres"

export PGPASSWORD="$PG_PASS"
export PGSSLMODE="require"

q() { psql -h "$HOST" -U "$PG_USER" -d "$PG_DB" -P pager=off "$@"; }

cmd="${1:-help}"; shift || true
case "$cmd" in
  psql)     q ;;
  sql)      q -c "$1" ;;
  tables)   q -c "SELECT relname AS bang, n_live_tup AS so_dong FROM pg_stat_user_tables ORDER BY relname;" ;;
  users)    q -c "SELECT email, display_name, created_at FROM users ORDER BY created_at;" ;;
  docs)     q -c "SELECT title, type, index_status, created_at FROM documents ORDER BY created_at;" ;;
  size)     q -tA -c "SELECT pg_size_pretty(pg_database_size('$PG_DB'));" ;;
  allow-me)
    ip="$(curl -s https://api.ipify.org)"
    echo "IP hiện tại: $ip"
    az postgres flexible-server firewall-rule create -g "$RG" -s "$PG" \
      --name claude-inspect --start-ip-address "$ip" --end-ip-address "$ip" -o table ;;
  deny-me)
    az postgres flexible-server firewall-rule delete -g "$RG" -s "$PG" \
      --rule-name claude-inspect --yes && echo "Đã xóa rule claude-inspect." ;;
  stop)     az postgres flexible-server stop  -g "$RG" -n "$PG" -o table ;;
  start)    az postgres flexible-server start -g "$RG" -n "$PG" -o table ;;
  backups)  az postgres flexible-server backup list -g "$RG" -n "$PG" -o table ;;
  metrics)
    az postgres flexible-server show -g "$RG" -n "$PG" \
      --query "{state:state, tier:sku.tier, sku:sku.name, storageGB:storage.storageSizeGb, backupDays:backup.backupRetentionDays}" -o table ;;
  *)        sed -n '2,30p' "$0" ;;
esac
