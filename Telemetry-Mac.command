#!/bin/bash
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd -P)"
exec /bin/bash "$ROOT/macos/logs.sh" --follow backend
