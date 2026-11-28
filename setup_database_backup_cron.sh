#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/home/gcadmin/Global}"
BACKUP_DIR="${CMS_BACKUP_DIR:-/home/gcadmin/Global-Backup}"
RUN_USER="${SUDO_USER:-$(id -un)}"
PYTHON_BIN="${PROJECT_DIR}/venv/bin/python"
BACKUP_SCRIPT="${PROJECT_DIR}/database_backup.py"
LOG_FILE="${BACKUP_DIR}/database-backup.log"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Python virtual environment not found: ${PYTHON_BIN}" >&2
  exit 1
fi
if [[ ! -f "${BACKUP_SCRIPT}" ]]; then
  echo "Backup script not found: ${BACKUP_SCRIPT}" >&2
  exit 1
fi

sudo mkdir -p "${BACKUP_DIR}"
sudo chown "${RUN_USER}:${RUN_USER}" "${BACKUP_DIR}"

CRON_LINE="17 2 * * * cd ${PROJECT_DIR} && ${PYTHON_BIN} ${BACKUP_SCRIPT} >> ${LOG_FILE} 2>&1"
TEMP_CRON="$(mktemp)"
trap 'rm -f "${TEMP_CRON}"' EXIT
crontab -l 2>/dev/null | grep -Fv "${BACKUP_SCRIPT}" > "${TEMP_CRON}" || true
printf '%s\n' "${CRON_LINE}" >> "${TEMP_CRON}"
crontab "${TEMP_CRON}"

echo "Daily database backup scheduled at 02:17."
echo "Output: ${BACKUP_DIR}/Database-backup.dump"
echo "Log: ${LOG_FILE}"
