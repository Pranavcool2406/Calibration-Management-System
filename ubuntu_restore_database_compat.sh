#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/home/gcadmin/Global}"
DB_NAME="${DB_NAME:-GMS}"
DB_USER="${DB_USER:-GMS}"
DB_PASSWORD="${DB_PASSWORD:-GMS@123}"
DB_DUMP="${PROJECT_DIR}/Final_GCR_Pune_database.sql"

if [[ ! -f "${DB_DUMP}" ]]; then
  DB_DUMP="${PROJECT_DIR}/database/Final_GCR_Pune_database.sql"
fi
if [[ ! -f "${DB_DUMP}" ]]; then
  echo "Database dump not found under ${PROJECT_DIR}" >&2
  exit 1
fi

TEMP_DUMP="$(mktemp)"
trap 'rm -f "${TEMP_DUMP}"' EXIT

# Dumps made by PostgreSQL 17 contain this setting; older PostgreSQL versions reject it.
sed -E '/^[[:space:]]*SET[[:space:]]+transaction_timeout[[:space:]]*=/d' "${DB_DUMP}" > "${TEMP_DUMP}"
PGPASSWORD="${DB_PASSWORD}" psql -h localhost -U "${DB_USER}" -d "${DB_NAME}" -v ON_ERROR_STOP=1 -f "${TEMP_DUMP}"
echo "Database restore completed successfully."
