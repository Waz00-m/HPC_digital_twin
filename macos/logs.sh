#!/bin/bash
set -euo pipefail
if [ "${1:-}" = --help ]; then printf 'Usage: bash macos/logs.sh [backend|dashboard|simulator|mqtt]\nPrints recent Python demo service logs.\n'; exit 0; fi
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
require_mac
[ -f "$COMPOSE_FILE" ] || die 'Run Install-Mac.command first.'
if [ "$#" -eq 0 ]; then
  dc logs --tail 100 backend dashboard simulator mqtt
else
  case "$1" in backend|dashboard|simulator|mqtt) dc logs --tail 100 "$1" ;; *) die 'Choose backend, dashboard, simulator or mqtt.' ;; esac
fi
