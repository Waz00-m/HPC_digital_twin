#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
PYTHON="${FOUNDRY_PYTHON:-$ROOT/foundry-dashboard/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  printf 'Prepare the Linux Python environment offline first. See deploy/hpc/OFFLINE.md\n' >&2
  exit 1
fi
export STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
"$PYTHON" "$ROOT/deploy/hpc/offline_check.py" --check-runtime --require-linux
exec "$PYTHON" "$ROOT/alumina-dashboard/launch.py" --no-browser "$@"
