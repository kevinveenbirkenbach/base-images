#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[ubuntu/dependencies] Installing Ubuntu build dependencies..."

bash "${SCRIPT_DIR}/../apt.sh" tzdata lsb-release make

echo "[ubuntu/dependencies] Leaving out pebble, nothing that builds on this image uses it."
rm -f /usr/bin/pebble

echo "[ubuntu/dependencies] Done."
