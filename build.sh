#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
WORKFLOW_DIR="$ROOT_DIR/workflow"
OUT_FILE="$ROOT_DIR/DevTools.alfredworkflow"

# Validate info.plist syntax on macOS
if command -v plutil >/dev/null 2>&1; then
  plutil -lint "$WORKFLOW_DIR/info.plist"
fi

chmod +x "$WORKFLOW_DIR/devtools.py"

rm -f "$OUT_FILE"
(
  cd "$WORKFLOW_DIR"
  zip -r "$OUT_FILE" . -x "*.DS_Store" -x "__pycache__/*" -x "*.pyc"
)

echo "Built $OUT_FILE"
