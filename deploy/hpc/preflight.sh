#!/bin/bash
set -euo pipefail
ROOT="${SMARTBIN_ROOT:-$(cd "$(dirname "$0")/../.." && pwd -P)}"
cd "$ROOT/history"
exec "${SMARTBIN_PYTHON:-python3}" -m twin_history.scale doctor
