#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
PYTHON="${SMARTBIN_PYTHON:-$ROOT/history/.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then PYTHON="$(command -v python3)"; fi
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ is required for the optional host-only laptop mode"'
cd "$ROOT/history"
mkdir -p "$ROOT/.runtime/laptop"
REPORT="$(mktemp "$ROOT/.runtime/laptop/launch-XXXXXX")"
"$PYTHON" -m twin_history.scale run --profile laptop > "$REPORT"
DB="$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1]))["database"])' "$REPORT")"
printf 'Offline laptop API: http://127.0.0.1:4323/api/samples\nNo Docker services are started. Stop this foreground API with Ctrl+C.\n'
exec "$PYTHON" -m twin_history --db "$DB" serve --no-collect --port 4323
