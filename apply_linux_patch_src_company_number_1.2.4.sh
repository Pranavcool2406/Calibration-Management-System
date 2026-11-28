#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="${1:-$(pwd)}"
PATCH_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="$TARGET_DIR/.patch-backups/src-company-number-1.2.4-$STAMP"

if [[ ! -d "$TARGET_DIR/app" ]]; then
  echo "Application directory not found: $TARGET_DIR/app" >&2
  exit 1
fi
mkdir -p "$BACKUP_DIR"

copy_with_backup() {
  local source="$1" relative="$2" destination="$TARGET_DIR/$2"
  if [[ -f "$destination" ]]; then
    mkdir -p "$BACKUP_DIR/$(dirname "$relative")"
    cp -p "$destination" "$BACKUP_DIR/$relative"
  fi
  mkdir -p "$(dirname "$destination")"
  cp -f "$source" "$destination"
}

copy_with_backup "$PATCH_DIR/app/src.py" "app/src.py"
copy_with_backup "$PATCH_DIR/app/templates/src/form.html" "app/templates/src/form.html"
copy_with_backup "$PATCH_DIR/CHANGES.md" "CHANGES.md"

PYTHON="$TARGET_DIR/venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then PYTHON="$(command -v python3 || command -v python)"; fi
"$PYTHON" -m compileall -q "$TARGET_DIR/app"
if systemctl list-unit-files --type=service 2>/dev/null | grep -q '^global-cms.service'; then
  systemctl restart global-cms.service
fi
echo "SRC company-number patch applied."
echo "Backup saved to: $BACKUP_DIR"
