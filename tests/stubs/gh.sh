#!/usr/bin/env bash
# Param CALLS: file that receives every call as one line of JSON
# Param ANSWERS: file with one JSON object; its keys are METHOD and path, a call without a key is refused
set -euo pipefail

[[ "${1:-}" == api ]]
shift

method=GET
path=""
filter=.
silent=0
body=null
kind=""
while (($# > 0)); do
	case "$1" in
	--method) method="$2" && shift 2 ;;
	--jq) filter="$2" && shift 2 ;;
	--input) body="$(cat)" && shift 2 ;;
	-f) body="$(jq -c --arg name "${2%%=*}" --arg value "${2#*=}" '(. // {}) + {($name): $value}' <<<"${body}")" && shift 2 ;;
	-H) [[ "$2" == "Accept: application/vnd.github+json" ]] || kind=" as ${2#Accept: }" && shift 2 ;;
	--silent) silent=1 && shift ;;
	*) path="$1" && shift ;;
	esac
done

path+="${kind}"
jq -nc --arg method "${method}" --arg path "${path}" --argjson body "${body}" \
	'{method: $method, path: $path, body: $body}' >>"${CALLS:?}"
if ! jq -e --arg key "${method} ${path}" 'has($key)' "${ANSWERS:?}" >/dev/null; then
	echo "gh: refused ${method} ${path} (HTTP 403)" >&2
	exit 1
fi
((silent == 1)) || jq -j --arg key "${method} ${path}" ".[\$key] | ${filter}" "${ANSWERS}"
