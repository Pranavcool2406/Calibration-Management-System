#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="${1:-$(pwd)}"
PATCH_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="$TARGET_DIR/.patch-backups/nabl-track-1.2.2-$STAMP"

if [[ ! -d "$TARGET_DIR/app" ]]; then
  echo "Application directory not found: $TARGET_DIR/app" >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR"

copy_with_backup() {
  local source="$1"
  local relative="$2"
  local destination="$TARGET_DIR/$relative"
  if [[ -f "$destination" ]]; then
    mkdir -p "$BACKUP_DIR/$(dirname "$relative")"
    cp -p "$destination" "$BACKUP_DIR/$relative"
  fi
  mkdir -p "$(dirname "$destination")"
  cp -f "$source" "$destination"
}

copy_with_backup "$PATCH_DIR/app/models.py" "app/models.py"
copy_with_backup "$PATCH_DIR/app/nabl_track.py" "app/nabl_track.py"
copy_with_backup "$PATCH_DIR/app/src.py" "app/src.py"
copy_with_backup "$PATCH_DIR/app/__init__.py" "app/__init__.py"
copy_with_backup "$PATCH_DIR/app/templates/nabl_track/index.html" "app/templates/nabl_track/index.html"
copy_with_backup "$PATCH_DIR/app/templates/components/_sidebar.html" "app/templates/components/_sidebar.html"
copy_with_backup "$PATCH_DIR/CHANGES.md" "CHANGES.md"

if [[ -f "$PATCH_DIR/NABL FORMAT FOR SOFTWARE ONLY.xlsx" ]]; then
  copy_with_backup "$PATCH_DIR/NABL FORMAT FOR SOFTWARE ONLY.xlsx" "NABL FORMAT FOR SOFTWARE ONLY.xlsx"
fi

PYTHON="$TARGET_DIR/venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || command -v python)"
fi
"$PYTHON" -m compileall -q "$TARGET_DIR/app"

if systemctl list-unit-files --type=service 2>/dev/null | grep -q '^global-cms.service'; then
  systemctl restart global-cms.service
  systemctl --no-pager --full status global-cms.service || true
fi

echo "NABL Track 1.2.2 patch applied."
echo "Backup saved to: $BACKUP_DIR"
