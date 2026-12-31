#!/usr/bin/env bash
# Param $1: image reference, such as base-debian:local
# Param $2: platform to run it under, such as linux/arm64; the one of the host without it
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${1:?usage: contract.sh <image-ref> [platform]}"
PLATFORM="${2:-}"

run_args=(--rm)
if [[ -n "${PLATFORM}" ]]; then
	run_args+=(--platform "${PLATFORM}")
	bash "${SCRIPT_DIR}/../build/binfmt.sh" "${PLATFORM}"
fi

echo "[contract] ${IMAGE} ${PLATFORM}"

inside="$(<"${SCRIPT_DIR}/contract-inside.sh")"
docker run "${run_args[@]}" "${IMAGE}" bash -lc "${inside}"
