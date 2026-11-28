#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/home/gcadmin/Global}"
PATCH_DIR="$(cd "$(dirname "$0")" && pwd)"

if [[ ! -d "${PROJECT_DIR}/app" ]]; then
  echo "CMS project not found: ${PROJECT_DIR}" >&2
  exit 1
fi

BACKUP_DIR="${PROJECT_DIR}/.patch-backups/all-instruments-dc-$(date +%Y%m%d-%H%M%S)"
mkdir -p "${BACKUP_DIR}"
for relative_path in app/dashboard.py app/templates/dashboard.html app/templates/src/index.html; do
  if [[ -f "${PROJECT_DIR}/${relative_path}" ]]; then
    mkdir -p "${BACKUP_DIR}/$(dirname "${relative_path}")"
    cp -p "${PROJECT_DIR}/${relative_path}" "${BACKUP_DIR}/${relative_path}"
  fi
done

install -D -m 644 "${PATCH_DIR}/app/dashboard.py" "${PROJECT_DIR}/app/dashboard.py"
install -D -m 644 "${PATCH_DIR}/app/templates/dashboard.html" "${PROJECT_DIR}/app/templates/dashboard.html"
install -D -m 644 "${PATCH_DIR}/app/templates/src/index.html" "${PROJECT_DIR}/app/templates/src/index.html"

sudo systemctl restart global-cms 2>/dev/null || true
echo "All Instruments Delivery Challan columns and SRC INST LOC update applied."
echo "Backup created at: ${BACKUP_DIR}"
