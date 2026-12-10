#!/bin/bash
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
if [ "${1:-}" = --help ]; then
  printf 'Usage: ./Start-Mac.command [options]\nStarts missing services and keeps running services with the same settings.\n'
  usage_inputs
  exit 0
fi
require_mac
[ -f "$COMPOSE_FILE" ] || die 'Run Install-Mac.command once before using Start-Mac.command.'
configure_inputs "$@"
wait_docker
resources
set_build_fingerprints
images_current || die 'The SmartBin images are missing or out of date. Run Install-Mac.command once.'
say 'Checking the SmartBin services'
start_services
wait_services
save_inputs
open_tools
