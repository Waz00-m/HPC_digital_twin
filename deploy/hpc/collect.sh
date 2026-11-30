#!/bin/bash
set -euo pipefail
ROOT="${SMARTBIN_ROOT:-$(cd "$(dirname "$0")/../.." && pwd -P)}"
: "${TWIN_HISTORY_DB:?Set TWIN_HISTORY_DB to a node-local live database path}"
: "${DITTO_URL:?Set DITTO_URL to the approved Ditto HTTPS origin or a local tunnel origin}"
export TWIN_MAX_THINGS="${TWIN_MAX_THINGS:-25000}"
export TWIN_SAMPLE_SECONDS="${TWIN_SAMPLE_SECONDS:-30}"
cd "$ROOT/history"
# Run on an approved service host, not an HPC login node without permission.
exec "${SMARTBIN_PYTHON:-python3}" -m twin_history serve --port "${SMARTBIN_HISTORY_PORT:-4322}"
