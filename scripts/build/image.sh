#!/usr/bin/env bash
# Param --distro: arch, debian, ubuntu, fedora or centos
# Param --load: build for one platform into the local docker daemon
# Param --platform: the platform of --load, the one of the host without it
# Param LOAD_TAG: the tag of --load, base-<distro>:local without it
# Param --publish: push every declared platform, unless the published image is the same
# Param --registry: where --publish pushes to, ghcr.io without it
# Param --owner: the namespace --publish pushes to
# Param --no-cache: build without the layer cache
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

# shellcheck source=scripts/build/distros.sh
source "${SCRIPT_DIR}/distros.sh"

DISTRO=""
MODE="check"
ONE_PLATFORM=""
REGISTRY="ghcr.io"
OWNER=""
NO_CACHE=0

while [[ $# -gt 0 ]]; do
	case "$1" in
	--distro)
		DISTRO="${2:-}"
		shift 2
		;;
	--load)
		MODE="load"
		shift
		;;
	--platform)
		ONE_PLATFORM="${2:-}"
		shift 2
		;;
	--publish)
		MODE="publish"
		shift
		;;
	--registry)
		REGISTRY="${2:-}"
		shift 2
		;;
	--owner)
		OWNER="${2:-}"
		shift 2
		;;
	--no-cache)
		NO_CACHE=1
		shift
		;;
	*)
		echo "ERROR: unknown argument '$1'" >&2
		exit 2
		;;
	esac
done

: "${DISTRO:?--distro is required}"

BASE_AMD64="$(resolve_base_image "${DISTRO}" amd64)"
BASE_ARM64="$(resolve_base_image "${DISTRO}" arm64)"
build_args=(
	--build-arg "BASE_IMAGE_AMD64=${BASE_AMD64%@*}"
	--build-arg "BASE_IMAGE_ARM64=${BASE_ARM64%@*}"
)
((NO_CACHE == 1)) && build_args+=(--no-cache)
PLATFORMS="$(resolve_platforms "${DISTRO}")"

if [[ -n "${ONE_PLATFORM}" ]]; then
	bash "${SCRIPT_DIR}/binfmt.sh" "${ONE_PLATFORM}"
else
	bash "${SCRIPT_DIR}/binfmt.sh" "${PLATFORMS}"
fi

BUILDER="${BUILDX_BUILDER:-base-images}"
if ! docker buildx inspect "${BUILDER}" >/dev/null 2>&1; then
	echo "[build] creating buildx builder '${BUILDER}', the default one builds no manifest list"
	docker buildx create --name "${BUILDER}" --driver docker-container >/dev/null
fi
build_args+=(--builder "${BUILDER}")

digest_of_base() {
	local ref="$1" digest
	digest="$(docker buildx imagetools inspect "${ref}" --format '{{.Manifest.Digest}}')"
	if [[ ! "${digest}" =~ ^sha256:[0-9a-f]{64}$ ]]; then
		echo "ERROR: the registry names no digest for '${ref}', got '${digest}'" >&2
		return 1
	fi
	echo "${digest#sha256:}"
}

DIGEST_AMD64="$(digest_of_base "${BASE_AMD64}")"
if [[ "${BASE_ARM64}" == "${BASE_AMD64}" ]]; then
	DIGEST_ARM64="${DIGEST_AMD64}"
else
	DIGEST_ARM64="$(digest_of_base "${BASE_ARM64}")"
fi
build_args+=(
	--build-arg "BASE_DIGEST_AMD64=${DIGEST_AMD64}"
	--build-arg "BASE_DIGEST_ARM64=${DIGEST_ARM64}"
)

exit_no_version() {
	echo "[build] ❌ $1 declares a release but its image reports '$2', not a dotted number." >&2
	echo "[build]    Either the upstream base changed, or $1 rolls and belongs in is_rolling()." >&2
	exit 1
}

echo "------------------------------------------------------------"
echo "[build] distro    = ${DISTRO}"
echo "[build] amd64     = ${BASE_AMD64%@*}@sha256:${DIGEST_AMD64}"
echo "[build] arm64     = ${BASE_ARM64%@*}@sha256:${DIGEST_ARM64}"
echo "[build] platforms = ${PLATFORMS}"
echo "[build] mode      = ${MODE}"
echo "------------------------------------------------------------"

case "${MODE}" in
publish)
	: "${OWNER:?--publish requires --owner}"

	tag_base="${REGISTRY}/${OWNER}/base-${DISTRO}"
	tags=(-t "${tag_base}:latest")

	if ! is_rolling "${DISTRO}"; then
		docker buildx build \
			-t "base-${DISTRO}:version-probe" \
			"${build_args[@]}" \
			--load \
			"${REPO_ROOT}"

		version="$(
			docker run --rm "base-${DISTRO}:version-probe" \
				bash -lc "$(full_version_cmd "${DISTRO}")"
		)"
		[[ "${version}" =~ ^[0-9]+(\.[0-9]+)*$ ]] ||
			exit_no_version "${DISTRO}" "${version}"

		content="$(content_cmd "${DISTRO}")"
		built="$(docker run --rm "base-${DISTRO}:version-probe" bash -lc "${content}" | sha256sum)"
		if published="$(docker run --rm --pull always "${tag_base}:latest" bash -lc "${content}" 2>/dev/null | sha256sum)" &&
			[[ "${built}" == "${published}" ]] &&
			docker buildx imagetools inspect "${tag_base}:${version}" >/dev/null 2>&1; then
			echo "[build] ${DISTRO} unchanged since the published ${version}, nothing to push."
			exit 0
		fi

		while read -r prefix; do
			tags+=(-t "${tag_base}:${prefix}")
		done < <(version_prefixes "${version}")
		stamp="$(date -u +%s)"
		tags+=(-t "${tag_base}:${version}.${stamp}")
		echo "[build] release   = ${version} -> :${version}.${stamp} and its prefixes"
	else
		echo "[build] release   = rolling, latest only"
	fi

	docker buildx build \
		--platform "${PLATFORMS}" \
		"${tags[@]}" \
		"${build_args[@]}" \
		--push \
		"${REPO_ROOT}"
	;;
load)
	platform_args=()
	[[ -n "${ONE_PLATFORM}" ]] && platform_args+=(--platform "${ONE_PLATFORM}")

	docker buildx build \
		-t "${LOAD_TAG:-base-${DISTRO}:local}" \
		"${platform_args[@]}" \
		"${build_args[@]}" \
		--load \
		"${REPO_ROOT}"
	;;
check)
	docker buildx build \
		--platform "${PLATFORMS}" \
		"${build_args[@]}" \
		"${REPO_ROOT}"
	;;
esac

echo "[build] ${DISTRO} done."
