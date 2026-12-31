#!/usr/bin/env bash
# Param $1: the distribution, such as debian
# Param $2: the repository without a tag, such as ghcr.io/kevinveenbirkenbach/base-debian
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=scripts/build/distros.sh
source "${SCRIPT_DIR}/../build/distros.sh"

DISTRO="${1:?usage: manifest.sh <distro> <repository-ref>}"
REPO="${2:?usage: manifest.sh <distro> <repository-ref>}"

platforms_of() {
	docker buildx imagetools inspect "$1" --raw |
		jq -r '.manifests[]
			| select(.platform.os != "unknown")
			| "\(.platform.os)/\(.platform.architecture)"' |
		sort -u | tr '\n' ' '
}

digest_of() {
	docker buildx imagetools inspect "$1" --format '{{json .Manifest.Digest}}'
}

expected="$(resolve_platforms "${DISTRO}" | tr ',' '\n' | sort | tr '\n' ' ')"
actual="$(platforms_of "${REPO}:latest")"

echo "[manifest] ${REPO}:latest"
echo "[manifest] declared: ${expected}"
echo "[manifest] found:    ${actual}"

if [[ "${expected}" != "${actual}" ]]; then
	echo "[manifest] ❌ ${DISTRO}: latest does not carry the declared platforms." >&2
	echo "[manifest]    A consumer on a missing platform pulls this tag and fails at exec." >&2
	exit 1
fi

if is_rolling "${DISTRO}"; then
	echo "[manifest] ✅ ${DISTRO} (rolling: latest only)"
	exit 0
fi

version="$(
	docker run --rm --pull always "${REPO}:latest" bash -lc "$(full_version_cmd "${DISTRO}")"
)"
latest_digest="$(digest_of "${REPO}:latest")"

while read -r prefix; do
	if [[ "${latest_digest}" != "$(digest_of "${REPO}:${prefix}")" ]]; then
		echo "[manifest] ❌ ${DISTRO}: latest and :${prefix} point at different images." >&2
		echo "[manifest]    Whoever pinned ${prefix} stopped receiving what latest gets." >&2
		exit 1
	fi
done < <(version_prefixes "${version}")

echo "[manifest] ✅ ${DISTRO} (latest == every prefix of ${version}, ${expected})"
