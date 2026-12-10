#!/bin/bash
set -euo pipefail
if [ "${1:-}" = --help ]; then printf 'Run on a Mac: ./Stop-Mac.command\nStops only the Python SmartBin stack and preserves SQLite, MQTT and dashboard drafts.\n'; exit 0; fi
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
require_mac
[ -f "$COMPOSE_FILE" ] || die 'No Python SmartBin installation was found.'
wait_docker
load_inputs
export_transport
dc --profile developer stop
printf '\nPython SmartBin services stopped. Readings, MQTT state and drafts are preserved.\n'
