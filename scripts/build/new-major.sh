#!/usr/bin/env bash
# Report every distribution whose upstream published the major above the pin in
# distros.sh, and optionally open one pull request per distribution that raises
# the pin and starts its tests.
#
# Usage:
#   new-major.sh [--open-pr]
#
# --open-pr needs a clean checkout of main and GITHUB_REPOSITORY as OWNER/NAME;
# `gh` needs the right to write contents and pull requests and to start workflows.
#
# Exit: 0 when the check ran, whether or not a new major exists; 2 when a
# registry answered something other than "tag exists" or "tag does not exist".
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=scripts/build/distros.sh
source "${SCRIPT_DIR}/distros.sh"

OPEN_PR=0
case "${1:-}" in
"") ;;
--open-pr) OPEN_PR=1 ;;
*)
	echo "ERROR: unknown argument '$1'" >&2
	exit 2
	;;
esac

registry_has() {
	local ref="$1" repo tag code
	case "${ref}" in
	quay.io/*)
		repo="${ref#quay.io/}"
		tag="${repo##*:}"
		repo="${repo%:*}"
		curl -fsS "https://quay.io/api/v1/repository/${repo}/tag/?specificTag=${tag}&onlyActiveTags=true" |
			jq -e '.tags | length > 0' >/dev/null
		;;
	*)
		repo="${ref%:*}"
		tag="${ref##*:}"
		code="$(curl -sS -o /dev/null -w '%{http_code}' \
			"https://hub.docker.com/v2/repositories/library/${repo}/tags/${tag}")"
		case "${code}" in
		200) return 0 ;;
		404) return 1 ;;
		*)
			echo "ERROR: Docker Hub answered ${code} for ${ref}" >&2
			exit 2
			;;
		esac
		;;
	esac
}

api() {
	local path="$1"
	shift
	gh api "repos/${GITHUB_REPOSITORY:?}/${path}" "$@"
}

raised_commit() {
	local current="$1" next="$2" title="$3" file=scripts/build/distros.sh base mode tree
	base="$(git rev-parse HEAD)"
	mode="$(git ls-tree HEAD "${file}" | cut -d ' ' -f 1)"
	tree="$(
		sed "s|:=${current}}|:=${next}}|" "${SCRIPT_DIR}/distros.sh" |
			jq -Rs --arg base "${base}" --arg path "${file}" --arg mode "${mode}" \
				'{base_tree: $base, tree: [{path: $path, mode: $mode, type: "blob", content: .}]}' |
			api git/trees --method POST --input - --jq .sha
	)"
	jq -n --arg message "${title}" --arg tree "${tree}" --arg parent "${base}" \
		'{message: $message, tree: $tree, parents: [$parent]}' |
		api git/commits --method POST --input - --jq .sha
}

open_pr() {
	local distro="$1" current="$2" next="$3" branch title pulls runs commit
	branch="bump/${distro}-${next##*:}"
	title="chore(${distro}): pin ${next}"

	pulls="$(api "pulls?state=all&head=${GITHUB_REPOSITORY%%/*}:${branch}" --jq '[.[].state] | unique | join(" ")')"
	if [[ -z "${pulls}" ]]; then
		if ! git ls-remote --exit-code --heads origin "${branch}" >/dev/null 2>&1; then
			commit="$(raised_commit "${current}" "${next}" "${title}")"
			api git/refs --method POST -f "ref=refs/heads/${branch}" -f "sha=${commit}" --silent
		fi
		api pulls --method POST --jq .html_url -f base=main -f "head=${branch}" -f "title=${title}" \
			-f "body=Upstream published \`${next}\`; the pin is \`${current}\`. Merging moves every consumer of \`base-${distro}:latest\` to the new major. It merges itself once every test is green."
	elif [[ "${pulls}" != *open* ]]; then
		echo "[new-major] the pull request of ${branch} is closed, no second one."
		return 0
	fi

	runs="$(api "actions/workflows/ci.yml/runs?event=workflow_dispatch&branch=${branch}" --jq .total_count)"
	if ((runs == 0)); then
		api actions/workflows/ci.yml/dispatches --method POST -f "ref=${branch}" --silent
		echo "[new-major] started the tests of ${branch}."
	fi
}

for distro in debian ubuntu fedora centos; do
	var="$(pin_var_of "${distro}")"
	current="${!var}"
	next="$(next_major_image "${distro}")"
	if registry_has "${next}"; then
		echo "[new-major] ${distro}: ${current} -> ${next}"
		if held_back "${next}"; then
			echo "[new-major] ${next} waits for a person, HELD_BACK in distros.sh names it."
		elif ((OPEN_PR == 1)); then
			open_pr "${distro}" "${current}" "${next}"
		fi
	else
		echo "[new-major] ${distro}: ${current} is the newest major"
	fi
done
