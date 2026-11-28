#!/usr/bin/env bash
set -e

echo "========================================================"
echo "         🌐 AI Nexus - Cross-Platform AI Hub"
echo "========================================================"

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

PYTHON_BIN="python3"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

"$PYTHON_BIN" run.py "$@"
