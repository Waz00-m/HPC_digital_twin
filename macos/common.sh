#!/bin/bash
# Helpers compatible with the Bash 3.2 shipped by macOS.
set -euo pipefail
MACOS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ROOT="$(cd "$MACOS_DIR/.." && pwd -P)"
RUNTIME="$ROOT/.runtime/mac"
COMPOSE_FILE="$MACOS_DIR/python-compose.yml"
UDP_COMPOSE_FILE="$MACOS_DIR/udp-compose.yml"
INPUT_STATE="$RUNTIME/telemetry.conf"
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
  local options=(--project-name "$PROJECT" -f "$COMPOSE_FILE")
  if [ -f "$ROOT/.env" ]; then options+=(--env-file "$ROOT/.env"); fi
  if [ -n "${SMARTBIN_MAC_UDP_PORT:-}" ]; then options+=(-f "$UDP_COMPOSE_FILE"); fi
  (cd "$MACOS_DIR" && docker_cli compose "${options[@]}" "$@")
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

usage_inputs() {
  cat <<'EOF'
  --udp-port PORT       Enable the hardware listener on this UDP port
  --udp-bind MAC_IP     Publish UDP on this Mac address (default 127.0.0.1)
  --udp-gateway IP      Optionally allow the sender IP seen by Docker
  --no-udp             Remove the UDP listener
  --udp-only           Receive only UDP
  --mqtt-host HOST     Receive from an existing MQTT broker
  --mqtt-port PORT     Select the existing broker's port (default 1883)
  --local-mqtt         Use the bundled broker on 127.0.0.1:1884
  --developer          Start the password-protected local developer simulator
  --no-developer       Stop the developer simulator
  --no-logs-window     Skip opening the telemetry Terminal window
  --no-open            Skip opening the dashboard and telemetry Terminal

Transport settings are saved for later launches. Keep broker credentials and
SMARTBIN_DEVELOPER_PASSWORD in your environment or a private .env in the repository root.
For a hardware gateway, use this Mac's LAN IP and the UDP destination port configured on the gateway.
For a custom JSON format, save SMARTBIN_UDP_BIN_FIELD, SMARTBIN_UDP_WEIGHT_FIELD
and SMARTBIN_UDP_WEIGHT_UNIT (g or kg) in the same .env.
Set --udp-gateway only after checking the sender address in the collector logs.
Docker Desktop may forward packets from a different address.
EOF
}

load_inputs() {
  local key value
  MQTT_MODE=local
  MQTT_SERVER=
  MQTT_SERVER_PORT=
  UDP_PORT=
  UDP_BIND=127.0.0.1
  UDP_GATEWAY=
  DEVELOPER=0
  SHOW_LOGS=1
  OPEN_TOOLS=1
  if [ -f "$INPUT_STATE" ]; then
    while IFS='=' read -r key value; do
      case "$key" in
        mqtt_mode) MQTT_MODE="$value" ;;
        mqtt_server) MQTT_SERVER="$value" ;;
        mqtt_port) MQTT_SERVER_PORT="$value" ;;
        udp_port) UDP_PORT="$value" ;;
        udp_bind) UDP_BIND="$value" ;;
        udp_gateway) UDP_GATEWAY="$value" ;;
        developer) DEVELOPER="$value" ;;
      esac
    done < "$INPUT_STATE"
  fi
}

valid_port() {
  [[ "$1" =~ ^[0-9]{1,5}$ ]] && [ "$((10#$1))" -ge 1 ] && [ "$((10#$1))" -le 65535 ]
}

valid_ipv4() {
  local a b c d n
  [[ "$1" =~ ^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || return 1
  IFS=. read -r a b c d <<< "$1"
  for n in "$a" "$b" "$c" "$d"; do
    if [[ "$n" != 0 && "$n" == 0* ]] || [ "$n" -gt 255 ]; then return 1; fi
  done
}

configure_inputs() {
  load_inputs
  local developer_requested=0
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --udp-port|--udp-bind|--udp-gateway|--mqtt-host|--mqtt-port)
        [ "$#" -gt 1 ] && [[ "$2" != --* ]] || die "$1 needs a value."
        case "$1" in
          --udp-port) UDP_PORT="$2" ;;
          --udp-bind) UDP_BIND="$2" ;;
          --udp-gateway) UDP_GATEWAY="$2" ;;
          --mqtt-host) MQTT_MODE=external; MQTT_SERVER="$2" ;;
          --mqtt-port) MQTT_SERVER_PORT="$2" ;;
        esac
        shift
        ;;
      --no-udp) UDP_PORT=; UDP_BIND=127.0.0.1; UDP_GATEWAY= ;;
      --udp-only) MQTT_MODE=disabled; MQTT_SERVER=; MQTT_SERVER_PORT= ;;
      --local-mqtt) MQTT_MODE=local; MQTT_SERVER=; MQTT_SERVER_PORT= ;;
      --developer) DEVELOPER=1; developer_requested=1 ;;
      --no-developer) DEVELOPER=0; developer_requested=0 ;;
      --no-logs-window) SHOW_LOGS=0 ;;
      --no-open) OPEN_TOOLS=0; SHOW_LOGS=0 ;;
      *) die "Unknown option: $1. Use --help for options." ;;
    esac
    shift
  done
  case "$MQTT_MODE" in
    local)
      [ -z "$MQTT_SERVER_PORT" ] || die 'Use --mqtt-host to select a custom MQTT port.'
      ;;
    external)
      [[ "$MQTT_SERVER" =~ ^[a-zA-Z0-9:._-]+$ ]] || die 'Use an MQTT hostname or IP address.'
      if [ -n "$MQTT_SERVER_PORT" ]; then valid_port "$MQTT_SERVER_PORT" || die 'The MQTT port is invalid.'; fi
      ;;
    disabled)
      [ -n "$UDP_PORT" ] || die 'UDP-only mode needs --udp-port.'
      [ -z "$MQTT_SERVER_PORT" ] || die 'UDP-only mode does not use an MQTT port.'
      ;;
    *) die 'The saved MQTT mode is invalid.' ;;
  esac
  if [ -n "$UDP_PORT" ]; then
    valid_port "$UDP_PORT" || die 'The UDP port is invalid.'
    UDP_PORT="$((10#$UDP_PORT))"
    valid_ipv4 "$UDP_BIND" || die 'Use an IPv4 address for --udp-bind.'
    if [ -n "$UDP_GATEWAY" ]; then valid_ipv4 "$UDP_GATEWAY" || die 'Use an IPv4 address for --udp-gateway.'; fi
  elif [ "$UDP_BIND" != 127.0.0.1 ] || [ -n "$UDP_GATEWAY" ]; then
    die 'UDP bind and gateway settings need --udp-port.'
  fi
  if [ "$MQTT_MODE" != local ] || [ -n "$UDP_PORT" ]; then
    [ "$developer_requested" -eq 0 ] || die 'Use the developer simulator with local demo MQTT only.'
    DEVELOPER=0
  fi
  export_transport
}

export_transport() {
  export SMARTBIN_MAC_MQTT_HOST=mqtt SMARTBIN_MAC_MQTT_PORT=1883 SMARTBIN_MAC_MQTT_ENABLED=1
  if [ "$MQTT_MODE" = external ]; then
    export SMARTBIN_MAC_MQTT_HOST="$MQTT_SERVER" SMARTBIN_MAC_MQTT_PORT="$MQTT_SERVER_PORT"
  elif [ "$MQTT_MODE" = disabled ]; then
    export SMARTBIN_MAC_MQTT_ENABLED=0
  fi
  export SMARTBIN_MAC_UDP_PORT="$UDP_PORT" SMARTBIN_MAC_UDP_BIND="$UDP_BIND" SMARTBIN_MAC_UDP_GATEWAY="$UDP_GATEWAY"
}

save_inputs() {
  local temporary
  temporary="$(mktemp "$RUNTIME/telemetry.XXXXXX")"
  printf 'mqtt_mode=%s\nmqtt_server=%s\nmqtt_port=%s\nudp_port=%s\nudp_bind=%s\nudp_gateway=%s\ndeveloper=%s\n' \
    "$MQTT_MODE" "$MQTT_SERVER" "$MQTT_SERVER_PORT" "$UDP_PORT" "$UDP_BIND" "$UDP_GATEWAY" "$DEVELOPER" > "$temporary"
  mv "$temporary" "$INPUT_STATE"
}

runtime_fingerprint() (
  cd "$ROOT"
  local paths
  case "$1" in
    backend) paths=(backend macos/Dockerfile dashboard/public/warehouse-seed.mjs deploy/laptop/warehouse-config.mjs) ;;
    node) paths=(dashboard simulator simulation shared mqtt macos package.json) ;;
    *) return 1 ;;
  esac
  LC_ALL=C find "${paths[@]}" \
    \( -name .data -o -name .venv -o -name node_modules -o -name __pycache__ -o -name .runtime -o -name .cache \) -prune -o \
    -type f \( -name 'Dockerfile' -o -name '*.mjs' -o -name '*.js' -o -name '*.html' -o -name '*.css' -o -name '*.svg' \
    -o -name '*.json' -o -name '*.py' -o -name '*.txt' -o -name 'bins.yaml' \) -print |
    LC_ALL=C sort |
    while IFS= read -r path; do /usr/bin/shasum -a 256 "$path"; done |
    /usr/bin/shasum -a 256 | awk '{print $1}'
)

set_build_fingerprints() {
  SMARTBIN_MAC_BACKEND_FINGERPRINT="$(runtime_fingerprint backend)"
  SMARTBIN_MAC_NODE_FINGERPRINT="$(runtime_fingerprint node)"
  export SMARTBIN_MAC_BACKEND_FINGERPRINT SMARTBIN_MAC_NODE_FINGERPRINT
}

images_current() {
  local platform tag expected actual
  platform="$(engine_platform)"
  for tag in backend node; do
    case "$tag" in backend) expected="$SMARTBIN_MAC_BACKEND_FINGERPRINT" ;; node) expected="$SMARTBIN_MAC_NODE_FINGERPRINT" ;; esac
    actual="$(docker_cli image inspect --format '{{index .Config.Labels "smartbin.source-fingerprint"}} {{.Os}}/{{.Architecture}}' "smartbin-industrial-$tag:local" 2>/dev/null || true)"
    [ "$actual" = "$expected $platform" ] || return 1
  done
}

start_services() {
  local services=(backend dashboard) simulator
  if [ "$MQTT_MODE" = local ]; then services=(mqtt "${services[@]}"); fi
  if [ -n "$UDP_PORT" ]; then
    say "Publishing UDP at $UDP_BIND:$UDP_PORT"
    printf 'If the older receiver uses this address and port, confirm the gateway settings before redirecting its packets to SmartBin.\n'
  fi
  if [ "$DEVELOPER" = 1 ]; then
    services+=(simulator)
  else
    simulator="$(dc --profile developer ps --status running --quiet simulator)"
    if [ -n "$simulator" ]; then dc --profile developer stop simulator; fi
  fi
  dc up -d --no-build "${services[@]}"
}

wait_services() {
  say 'Waiting for the collector and industrial dashboard'
  local deadline=$((SECONDS + 180))
  until /usr/bin/curl --fail --silent --max-time 4 http://127.0.0.1:4324/health >/dev/null &&
        /usr/bin/curl --fail --silent --max-time 8 'http://127.0.0.1:4321/api/industrial/inventory?warehouses=1&warehouse=1' >/dev/null &&
        { [ "$DEVELOPER" != 1 ] || /usr/bin/curl --fail --silent --max-time 4 http://127.0.0.1:4318/health >/dev/null; }; do
    [ "$SECONDS" -lt "$deadline" ] || {
      dc --profile developer ps --all || true
      dc --profile developer logs --tail 60 backend dashboard simulator mqtt || true
      die 'The industrial demo did not become ready. Recent service logs are shown above.'
    }
    sleep 2
  done
}

telemetry_window_running() {
  local pid=''
  [ -f "$RUNTIME/telemetry.pid" ] || return 1
  read -r pid < "$RUNTIME/telemetry.pid" || return 1
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  ps -p "$pid" -o command= 2>/dev/null | grep -Fq "$MACOS_DIR/logs.sh --follow backend"
}

show_ingestion() {
  dc exec -T backend python -c '
import json
import urllib.request

health = json.load(urllib.request.urlopen("http://127.0.0.1:4324/health", timeout=4))
mqtt, udp = (health["ingestion"][name] for name in ("mqtt", "udp"))
if mqtt["enabled"]:
    print("MQTT: " + ("connected to " if mqtt["connected"] else "waiting for ") + str(mqtt["host"]) + ":" + str(mqtt["port"]))
if udp["enabled"]:
    print("UDP: " + ("listening" if udp["listening"] else "unavailable") + " · " + str(udp.get("accepted", 0)) + " accepted")
    if udp.get("error"):
        print(udp["error"])
' || printf 'Collector input status unavailable. Check the telemetry log.\n'
}

open_tools() {
  if [ "$OPEN_TOOLS" = 1 ]; then open 'http://127.0.0.1:4321/industrial-start' || true; fi
  if [ "$SHOW_LOGS" = 1 ] && ! telemetry_window_running; then
    open -a Terminal "$ROOT/Telemetry-Mac.command" || true
  fi
  printf '\nIndustrial dashboard: http://127.0.0.1:4321/industrial-start\nPython API:           http://127.0.0.1:4324/api/fleet\n'
  if [ "$DEVELOPER" = 1 ]; then printf 'Developer simulator:  http://127.0.0.1:4318/\n'; fi
  if [ -n "$UDP_PORT" ]; then
    printf 'Configured UDP:       %s:%s\n' "$UDP_BIND" "$UDP_PORT"
  fi
  show_ingestion
  printf 'Follow telemetry:     bash macos/logs.sh --follow backend\n'
}
