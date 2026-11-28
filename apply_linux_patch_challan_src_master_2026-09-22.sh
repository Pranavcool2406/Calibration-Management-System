#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/home/gcadmin/Global}"
PATCH_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="$PROJECT_DIR/.patch-backups/challan-src-master-$STAMP"

if [[ ! -d "$PROJECT_DIR/app" ]]; then
  echo "Application directory not found: $PROJECT_DIR/app" >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR/app/templates/src" "$BACKUP_DIR/app/templates/calibration"
mkdir -p "$BACKUP_DIR/app/static/js"
for file in \
  app/src.py \
  app/settings.py \
  app/calibration.py \
  app/delivery.py \
  app/templates/src/form.html \
  app/templates/src/barcode.html \
  app/static/js/qz-tray.js \
  app/templates/calibration/enter.html; do
  if [[ -f "$PROJECT_DIR/$file" ]]; then
    mkdir -p "$BACKUP_DIR/$(dirname "$file")"
    cp -p "$PROJECT_DIR/$file" "$BACKUP_DIR/$file"
  fi
done

install -D -m 0644 "$PATCH_DIR/app/src.py" "$PROJECT_DIR/app/src.py"
install -D -m 0644 "$PATCH_DIR/app/settings.py" "$PROJECT_DIR/app/settings.py"
install -D -m 0644 "$PATCH_DIR/app/calibration.py" "$PROJECT_DIR/app/calibration.py"
install -D -m 0644 "$PATCH_DIR/app/delivery.py" "$PROJECT_DIR/app/delivery.py"
install -D -m 0644 "$PATCH_DIR/app/templates/src/form.html" "$PROJECT_DIR/app/templates/src/form.html"
install -D -m 0644 "$PATCH_DIR/app/templates/src/barcode.html" "$PROJECT_DIR/app/templates/src/barcode.html"
install -D -m 0644 "$PATCH_DIR/app/static/js/qz-tray.js" "$PROJECT_DIR/app/static/js/qz-tray.js"
install -D -m 0644 "$PATCH_DIR/app/templates/calibration/enter.html" "$PROJECT_DIR/app/templates/calibration/enter.html"
install -D -m 0644 "$PATCH_DIR/set_src_job_series.py" "$PROJECT_DIR/set_src_job_series.py"

PYTHON="$PROJECT_DIR/venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  echo "Virtual environment Python not found: $PYTHON" >&2
  exit 1
fi

"$PYTHON" "$PROJECT_DIR/set_src_job_series.py"
"$PYTHON" -m py_compile \
  "$PROJECT_DIR/app/src.py" \
  "$PROJECT_DIR/app/settings.py" \
  "$PROJECT_DIR/app/calibration.py" \
  "$PROJECT_DIR/app/delivery.py"

if systemctl list-unit-files --type=service 2>/dev/null | grep -q '^global-cms\.service'; then
  sudo systemctl restart global-cms
  sudo systemctl --no-pager --full status global-cms | sed -n '1,12p'
else
  echo "Patch applied. No global-cms systemd service was found; restart the app process manually."
fi

echo "Backup saved to: $BACKUP_DIR"
