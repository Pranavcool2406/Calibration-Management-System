#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="${1:-$(pwd)}"
PATCH_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="$TARGET_DIR/.patch-backups/src-company-sequence-1.3.0-$STAMP"

if [[ ! -d "$TARGET_DIR/app" ]]; then
  echo "Application directory not found: $TARGET_DIR/app" >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR/app"
cp -p "$TARGET_DIR/app/src.py" "$BACKUP_DIR/app/src.py"
cp -f "$PATCH_DIR/app/src.py" "$TARGET_DIR/app/src.py"

if [[ -f "$TARGET_DIR/CHANGES.md" ]]; then
  cp -p "$TARGET_DIR/CHANGES.md" "$BACKUP_DIR/CHANGES.md"
fi
cp -f "$PATCH_DIR/CHANGES.md" "$TARGET_DIR/CHANGES.md"

PYTHON="$TARGET_DIR/venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || command -v python)"
fi
"$PYTHON" -m compileall -q "$TARGET_DIR/app"

if systemctl list-unit-files --type=service 2>/dev/null | grep -q '^global-cms.service'; then
  systemctl restart global-cms.service
fi

echo "Sequential SRC company numbering patch applied."
echo "Backup saved to: $BACKUP_DIR"
