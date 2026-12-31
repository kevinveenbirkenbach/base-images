#!/usr/bin/env bash
# Param OWNER: the namespace in the registry
# Param REGISTRY: ghcr.io without it
# Param DISTROS: the distributions separated by blanks, all five without it
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

: "${OWNER:?OWNER must be set}"

REGISTRY="${REGISTRY:-ghcr.io}"
DISTROS="${DISTROS:-arch debian ubuntu fedora centos}"

failed=()
for distro in ${DISTROS}; do
	if bash "${SCRIPT_DIR}/image.sh" \
		--distro "${distro}" \
		--publish \
		--registry "${REGISTRY}" \
		--owner "${OWNER}"; then
		echo "✅ ${distro}"
	else
		echo "❌ ${distro}"
		failed+=("${distro}")
	fi
done

if ((${#failed[@]} > 0)); then
	echo "❌ Failed: ${failed[*]}"
	exit 1
fi

echo "🎉 Published ${DISTROS}"
