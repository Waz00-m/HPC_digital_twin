#!/bin/bash
set -euo pipefail
if [ "${1:-}" = --help ]; then printf 'Run on a Mac: bash macos/publish-demo.sh\nPublishes one batch of clearly marked fictional aluminium plant readings over MQTT.\n'; exit 0; fi
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
require_mac
[ -f "$COMPOSE_FILE" ] || die 'Run Install-Mac.command once before publishing demo readings.'
wait_docker
[ -n "$(dc ps --status running --quiet nginx)" ] || die 'Start the demo first with Start-Mac.command.'
dc run --rm --no-deps -T dashboard node simulator/publish-aluminium-demo.mjs
