#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/home/gcadmin/Global}"
SERVICE_NAME="${SERVICE_NAME:-global-cms}"
STATIC_DIR="${PROJECT_DIR}/app/static"

if [[ ! -d "${STATIC_DIR}/css" ]]; then
  echo "Static directory not found: ${STATIC_DIR}" >&2
  exit 1
fi

# Ubuntu is case-sensitive; keep the template reference aligned with the shipped asset.
LOGIN_TEMPLATE="${PROJECT_DIR}/app/templates/login.html"
if [[ -f "${LOGIN_TEMPLATE}" ]]; then
  sed -i "s/calibration-bg1\.jpg/Calibration-bg1.jpg/g" "${LOGIN_TEMPLATE}"
fi

sudo chown -R www-data:www-data "${STATIC_DIR}" 2>/dev/null || true
# Nginx must be able to traverse the project path before it can read static files.
sudo chmod o+x "$(dirname "${PROJECT_DIR}")"
sudo chmod o+rx "${PROJECT_DIR}" "${PROJECT_DIR}/app" "${STATIC_DIR}"
find "${STATIC_DIR}" -type d -exec chmod 755 {} \;
find "${STATIC_DIR}" -type f -exec chmod 644 {} \;

sudo nginx -t
sudo systemctl reload nginx
sudo systemctl restart "${SERVICE_NAME}"

echo "Static assets repaired. Verify these URLs in the browser:"
echo "  /static/css/theme.css"
echo "  /static/Calibration-bg1.jpg"
