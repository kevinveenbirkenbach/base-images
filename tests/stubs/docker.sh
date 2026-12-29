#!/usr/bin/env bash
# Param CALLS: file that receives every call
# Param NO_DIGEST: 1 answers an inspection without a digest, 0 with one
set -euo pipefail

echo "$*" >>"${CALLS:?}"

case "$*" in
"buildx inspect "*) [[ -e "${CALLS}.builder" ]] ;;
"buildx create "*) touch "${CALLS}.builder" ;;
"buildx imagetools inspect ghcr.io/"*) exit 1 ;;
"buildx imagetools inspect "*)
	[[ ! -v BUILDX_BUILDER || -e "${CALLS}.builder" ]]
	if [[ "${NO_DIGEST:?}" == 0 ]]; then
		digest="$(sha256sum "${CALLS}" | cut -d ' ' -f 1)"
		echo "$4 ${digest}" >>"${CALLS}.digests"
		echo "sha256:${digest}"
	fi
	;;
*"cat /etc/debian_version") echo "13.8" ;;
*"dpkg-query -W") echo "package 1.0" ;;
esac
