#!/usr/bin/env bash
# Param CALLS: file that receives every build
# Param IMAGES: folder that holds the images "built" and "published"
set -euo pipefail

case "$*" in
"buildx build "*) echo "$*" >>"${CALLS:?}" ;;
"buildx imagetools inspect "*Digest*) printf 'sha256:%064d\n' 0 ;;
*"cat /etc/debian_version") echo "13.8" ;;
*" /etc/os-release"*) echo "44" ;;
"run "*)
	image=built
	[[ "$*" != *" ghcr.io/"* ]] || image=published
	[[ -d "${IMAGES:?}/${image}" ]]
	program="${*: -1}"
	bash -c "${program//\/build\//${IMAGES}/${image}/}"
	;;
esac
