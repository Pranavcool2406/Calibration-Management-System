#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/home/gcadmin/Global}"
PATCH_DIR="$(cd "$(dirname "$0")" && pwd)"

if [[ ! -d "${PROJECT_DIR}/app" ]]; then
  echo "CMS project not found: ${PROJECT_DIR}" >&2
  exit 1
fi

BACKUP_DIR="${PROJECT_DIR}/.patch-backups/src-outward-$(date +%Y%m%d-%H%M%S)"
mkdir -p "${BACKUP_DIR}"
backup_file() {
  local relative_path="$1"
  if [[ -f "${PROJECT_DIR}/${relative_path}" ]]; then
    mkdir -p "${BACKUP_DIR}/$(dirname "${relative_path}")"
    cp -p "${PROJECT_DIR}/${relative_path}" "${BACKUP_DIR}/${relative_path}"
  fi
}
for relative_path in \
  app/src.py app/master_track.py \
  app/templates/src/index.html app/templates/src_track/index.html app/templates/src_track/form.html \
  app/templates/master_track/index.html app/templates/master_track/form.html app/templates/master_track/barcode.html \
  app/templates/components/_sidebar.html app/templates/base.html; do
  backup_file "${relative_path}"
done

install -D -m 644 "${PATCH_DIR}/app/src.py" "${PROJECT_DIR}/app/src.py"
install -D -m 644 "${PATCH_DIR}/app/master_track.py" "${PROJECT_DIR}/app/master_track.py"
install -D -m 644 "${PATCH_DIR}/app/templates/src/index.html" "${PROJECT_DIR}/app/templates/src/index.html"
install -D -m 644 "${PATCH_DIR}/app/templates/src_track/index.html" "${PROJECT_DIR}/app/templates/src_track/index.html"
install -D -m 644 "${PATCH_DIR}/app/templates/src_track/form.html" "${PROJECT_DIR}/app/templates/src_track/form.html"
install -D -m 644 "${PATCH_DIR}/app/templates/master_track/index.html" "${PROJECT_DIR}/app/templates/master_track/index.html"
install -D -m 644 "${PATCH_DIR}/app/templates/master_track/form.html" "${PROJECT_DIR}/app/templates/master_track/form.html"
install -D -m 644 "${PATCH_DIR}/app/templates/master_track/barcode.html" "${PROJECT_DIR}/app/templates/master_track/barcode.html"
install -D -m 644 "${PATCH_DIR}/app/templates/components/_sidebar.html" "${PROJECT_DIR}/app/templates/components/_sidebar.html"
install -D -m 644 "${PATCH_DIR}/app/templates/base.html" "${PROJECT_DIR}/app/templates/base.html"

sudo systemctl restart global-cms 2>/dev/null || true
echo "SRC filters, split NABL/PO columns, Outward label, and Asset Code labels applied."
