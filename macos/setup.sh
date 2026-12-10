#!/bin/bash
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd -P)/common.sh"
if [ "${1:-}" = --help ]; then
  printf 'Usage: ./Install-Mac.command [options]\nInstalls missing components and starts the industrial dashboard. Readings are preserved.\n'
  usage_inputs
  exit 0
fi
require_mac
configure_inputs "$@"
mkdir -p "$RUNTIME" "$ROOT/backend/.data" "$ROOT/dashboard/.data"
trap 'code=$?; printf "\nSetup stopped. Fix the message above and rerun Install-Mac.command; existing data is preserved.\n" >&2; exit "$code"' ERR

say 'Checking this Mac'
printf 'macOS %s; %s\n' "$(sw_vers -productVersion)" "$(uname -m)"
ram="$(/usr/sbin/sysctl -n hw.memsize)"
[ "$ram" -ge 8000000000 ] || die 'This demo needs a Mac with at least 8 GB physical memory; 16 GB is recommended.'
free_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
[ "$free_kb" -ge 1000000 ] || die 'Free at least 1 GB of disk space before installing or building services.'

architecture="$(uname -m)"
if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then architecture=arm64; fi
case "$architecture" in arm64) docker_arch=arm64 ;; x86_64) docker_arch=amd64 ;; *) die 'Expected an Apple Silicon or Intel Mac.' ;; esac
installation="$(docker_install_state)"
case "$installation" in
  running) say 'Reusing the running local Docker engine' ;;
  installed-stopped) say 'Docker Desktop is already installed' ;;
  missing)
    [ "$free_kb" -ge 20000000 ] || die 'Free at least 20 GB for Docker Desktop and the initial service images, then rerun.'
    say "Downloading Docker Desktop for $architecture from Docker's official server"
    /usr/bin/curl --fail --location --retry 3 --connect-timeout 20 --max-time 3600 \
      "https://desktop.docker.com/mac/main/$docker_arch/Docker.dmg" -o "$RUNTIME/Docker.dmg.download"
    mv "$RUNTIME/Docker.dmg.download" "$RUNTIME/Docker.dmg"
    mountpoint="$RUNTIME/docker-installer"
    mkdir -p "$mountpoint"
    hdiutil attach -quiet -nobrowse -readonly -mountpoint "$mountpoint" "$RUNTIME/Docker.dmg"
    trap 'hdiutil detach -quiet "$mountpoint" >/dev/null 2>&1 || true' EXIT
    printf '\nThe official Docker installer now needs your Mac administrator password.\n'
    sudo "$mountpoint/Docker.app/Contents/MacOS/install" --user "$(id -un)"
    hdiutil detach -quiet "$mountpoint"
    trap - EXIT
    DOCKER_BIN=''
    ;;
  *) die 'Could not classify the local Docker installation.' ;;
esac

wait_docker
resources

# The earlier Mac demo used this project file for Ditto. Stop only that known
# project; retain its containers, named volumes, Thing history and files.
legacy_file="$RUNTIME/compose.json"
legacy_ids="$(docker_cli ps --quiet --filter 'label=com.docker.compose.project=smartbin-new')"
if [ -n "$legacy_ids" ] && [ -f "$legacy_file" ]; then
  legacy_first="$(printf '%s\n' "$legacy_ids" | head -n 1)"
  legacy_owner="$(docker_cli inspect --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}' "$legacy_first")"
  if [ "$legacy_owner" = "$legacy_file" ]; then
    say 'Stopping the previous Ditto stack; its stored data is preserved'
    docker_cli compose --project-name smartbin-new -f "$legacy_file" stop
  else
    die "The existing smartbin-new project belongs to $legacy_owner; it was left untouched."
  fi
fi

set_build_fingerprints
if images_current; then
  say 'SmartBin is already installed. Checking for stopped services.'
else
  ensure_app_image backend smartbin-industrial-backend:local "$SMARTBIN_MAC_BACKEND_FINGERPRINT"
  ensure_app_image dashboard smartbin-industrial-node:local "$SMARTBIN_MAC_NODE_FINGERPRINT"
fi
start_services
wait_services
save_inputs
dc --profile developer ps
printf '\nSetup complete. Future use: Start-Mac.command. Stop-Mac.command preserves your data.\n'
open_tools
