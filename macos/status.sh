#!/bin/bash
set -euo pipefail
if [ "${1:-}" = --help ]; then printf 'Run on a Mac: ./Status-Mac.command\nShows Python, dashboard, simulator and MQTT state.\n'; exit 0; fi
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
require_mac
[ -f "$COMPOSE_FILE" ] || die 'No Python SmartBin installation was found. Run Install-Mac.command.'
wait_docker
load_inputs
export_transport
dc --profile developer ps --all
printf '\nPython API health:\n'
/usr/bin/curl --fail --silent --show-error --max-time 5 http://127.0.0.1:4324/health || true
printf '\n\nFleet API summary:\n'
/usr/bin/curl --fail --silent --show-error --max-time 5 http://127.0.0.1:4324/api/fleet |
  dc exec -T backend python -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps({"bins":len(d["bins"]),"readings":sum(b["hasReading"] for b in d["bins"]),"statuses":{s:sum(b["status"]==s for b in d["bins"]) for s in ("normal","attention","over-capacity","awaiting-reading")},"mqtt":d["transport"]},indent=2))'
