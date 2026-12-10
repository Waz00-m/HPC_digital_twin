#!/bin/bash
set -euo pipefail
if [ "${1:-}" = --help ]; then printf 'Usage: bash macos/logs.sh [--follow] [backend|dashboard|simulator|mqtt]\n'; exit 0; fi
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
require_mac
[ -f "$COMPOSE_FILE" ] || die 'Run Install-Mac.command first.'
load_inputs
export_transport
options=(--tail 50)
if [ "${1:-}" = --follow ]; then
  options+=(--follow)
  shift
fi
case "${1:-}" in
  backend|dashboard|simulator|mqtt) services=("$1") ;;
  '') services=(backend dashboard mqtt) ;;
  *) die 'Choose backend, dashboard, simulator or mqtt.' ;;
esac
if [ "${1:-}" = backend ] && [ "${#options[@]}" -gt 2 ]; then
  mkdir -p "$RUNTIME"
  telemetry_window_running && exit 0
  printf '%s\n' "$$" > "$RUNTIME/telemetry.pid"
  trap 'rm -f "$RUNTIME/telemetry.pid"' EXIT
fi
dc --profile developer logs "${options[@]}" "${services[@]}"
