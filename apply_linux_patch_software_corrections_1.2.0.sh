#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="${1:-}"
if [[ -z "$TARGET_DIR" || ! -d "$TARGET_DIR" ]]; then
  echo "Usage: sudo $0 /path/to/Global" >&2
  exit 2
fi

PATCH_DIR="$(cd "$(dirname "$0")" && pwd)"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="$TARGET_DIR/.patch-backups/software-corrections-1.2.0-$STAMP"
mkdir -p "$BACKUP_DIR"

FILES=(
  "app/templates/delivery/form.html"
  "app/templates/calibration/enter.html"
  "app/templates/calibration/index.html"
  "app/calibration.py"
  "app/templates/calibration/review.html"
  "app/reports.py"
  "CHANGES.md"
)

for relative_path in "${FILES[@]}"; do
  source_path="$PATCH_DIR/$relative_path"
  target_path="$TARGET_DIR/$relative_path"
  if [[ ! -f "$source_path" ]]; then
    echo "Patch file is missing: $relative_path" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$target_path")" "$(dirname "$BACKUP_DIR/$relative_path")"
  if [[ -f "$target_path" ]]; then
    cp -p "$target_path" "$BACKUP_DIR/$relative_path"
  fi
  install -m 0644 "$source_path" "$target_path"
done

PYTHON_BIN="$TARGET_DIR/venv/bin/python"
if [[ -x "$PYTHON_BIN" ]]; then
  "$PYTHON_BIN" -m compileall -q "$TARGET_DIR/app"
else
  python3 -m compileall -q "$TARGET_DIR/app"
fi

if systemctl list-unit-files --type=service 2>/dev/null | grep -q '^global-cms\.service'; then
  systemctl restart global-cms.service
  systemctl --no-pager --full status global-cms.service | sed -n '1,14p'
else
  echo "global-cms.service was not found; files were installed without restarting a service."
fi

echo "Patch installed successfully."
echo "Backup saved to: $BACKUP_DIR"
