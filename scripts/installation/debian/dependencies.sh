#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[debian/dependencies] Installing Debian build dependencies..."

bash "${SCRIPT_DIR}/../apt.sh"

echo "[debian/dependencies] Done."
