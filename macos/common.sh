#!/bin/bash
# Helpers compatible with the Bash 3.2 shipped by macOS.
set -euo pipefail
MACOS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ROOT="$(cd "$MACOS_DIR/.." && pwd -P)"
RUNTIME="$ROOT/.runtime/mac"
COMPOSE_FILE="$MACOS_DIR/python-compose.yml"
PROJECT=smartbin-python
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '\n== %s ==\n' "$*"; }
require_mac() {
  [ "$(uname -s)" = Darwin ] || die 'These launchers run on macOS. Use the Windows launcher on Windows.'
  [ "$(id -u)" -ne 0 ] || die 'Run this as your normal Mac account, not with sudo.'
}
source "$MACOS_DIR/docker.sh"
dc() {
  require_local_engine
  require_project_owner
  docker_cli compose --project-name "$PROJECT" -f "$COMPOSE_FILE" "$@"
}
wait_docker() {
  discover_docker_cli || die 'Docker CLI is unavailable. Run Install-Mac.command, or finish installing Docker Desktop.'
  require_local_engine
  if ! docker_cli info >/dev/null 2>&1; then
    DOCKER_APP="$(find_docker_app || true)"
    [ -n "$DOCKER_APP" ] || die 'Docker Desktop is installed but stopped. Start Docker Desktop and rerun.'
    open -a "$DOCKER_APP"
    say 'Complete Docker Desktop first-run screens and macOS prompts'
    local deadline=$((SECONDS + 900))
    until docker_cli info >/dev/null 2>&1; do
      [ "$SECONDS" -lt "$deadline" ] || die 'Docker did not become ready. Finish Docker Desktop setup, then rerun.'
      sleep 5
    done
  fi
  docker_cli compose version >/dev/null 2>&1 || die 'Docker Compose v2 or newer is required.'
  require_project_owner
}
resources() {
  local memory cpus
  memory="$(docker_cli info --format '{{.MemTotal}}')"
  cpus="$(docker_cli info --format '{{.NCPU}}')"
  [ "$memory" -ge 2500000000 ] || die 'Allocate at least 3 GB memory to Docker Desktop in Settings > Resources.'
  [ "$cpus" -ge 2 ] || die 'Allocate at least 2 CPU cores to Docker Desktop.'
}
wait_services() {
  say 'Waiting for the Python API, dashboard and simulator'
  local deadline=$((SECONDS + 180))
  until /usr/bin/curl --fail --silent --max-time 4 http://127.0.0.1:4324/health >/dev/null &&
        /usr/bin/curl --fail --silent --max-time 8 'http://127.0.0.1:4321/api/industrial/inventory?warehouses=1&warehouse=1' >/dev/null &&
        /usr/bin/curl --fail --silent --max-time 4 http://127.0.0.1:4318/api/state >/dev/null; do
    [ "$SECONDS" -lt "$deadline" ] || {
      dc ps --all || true
      dc logs --tail 60 backend dashboard simulator mqtt || true
      die 'The industrial demo did not become ready. Recent service logs are shown above.'
    }
    sleep 2
  done
}
open_tools() {
  open 'http://127.0.0.1:4321/industrial-start'
  open 'http://127.0.0.1:4318/'
  printf '\nIndustrial dashboard: http://127.0.0.1:4321/industrial-start\nSimulator:            http://127.0.0.1:4318/\nPython API:           http://127.0.0.1:4324/api/fleet\n'
}
