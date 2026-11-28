#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/home/gcadmin/Global}"
DB_NAME="${DB_NAME:-GMS}"
DB_USER="${DB_USER:-GMS}"
DB_PASSWORD="${DB_PASSWORD:-GMS@123}"
SERVICE_NAME="${SERVICE_NAME:-global-cms}"

echo "WARNING: This will permanently remove all CMS database records."
read -r -p "Type RESET CMS DATABASE to continue: " CONFIRMATION
if [[ "${CONFIRMATION}" != "RESET CMS DATABASE" ]]; then
  echo "Cancelled. No database changes were made."
  exit 1
fi

sudo systemctl stop "${SERVICE_NAME}" 2>/dev/null || true

sudo -u postgres psql -v ON_ERROR_STOP=1 \
  -v db_name="${DB_NAME}" \
  -d postgres <<'SQL'
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE datname = :'db_name' AND pid <> pg_backend_pid();
SQL

sudo -u postgres dropdb --if-exists "${DB_NAME}"
sudo -u postgres createdb --owner="${DB_USER}" "${DB_NAME}"

export DB_NAME DB_USER DB_PASSWORD
"${PROJECT_DIR}/venv/bin/python" "${PROJECT_DIR}/init_db.py"

sudo systemctl start "${SERVICE_NAME}"
echo "Empty CMS database initialized successfully."
echo "Default login: SuperAdmin / Admin@123"
