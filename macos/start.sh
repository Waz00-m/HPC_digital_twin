#!/bin/bash
set -euo pipefail
if [ "${1:-}" = --help ]; then printf 'Run on a Mac: ./Start-Mac.command\nStarts the Python backend, MQTT broker, dashboard and simulator. Stored readings and drafts are preserved.\n'; exit 0; fi
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
require_mac
[ -f "$COMPOSE_FILE" ] || die 'Run Install-Mac.command once before using Start-Mac.command.'
wait_docker
resources
say 'Starting the Python SmartBin services; stored data is preserved'
dc up -d --no-build
wait_services
open_tools
