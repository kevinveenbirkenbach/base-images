#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SANDBOX="$(mktemp -d)"
trap 'rm -rf "${SANDBOX}"' EXIT

mkdir "${SANDBOX}/bin"
install -m 0755 "${REPO_ROOT}/scripts/test/stubs/docker.sh" "${SANDBOX}/bin/docker"

debian=debian:1-slim
passed=0
failed=0

run_image() {
	local name="$1" no_digest="$2"
	shift 2
	calls="${SANDBOX}/${name}"
	: >"${calls}"
	: >"${calls}.digests"
	code=0
	env PATH="${SANDBOX}/bin:${PATH}" CALLS="${calls}" NO_DIGEST="${no_digest}" \
		BASE_IMAGE_DEBIAN="${debian}" BASE_IMAGE_ARCH_AMD64=arch/one:latest BASE_IMAGE_ARCH_ARM64=arch/two:base \
		bash "${REPO_ROOT}/scripts/build/image.sh" "$@" >"${calls}.log" 2>&1 || code=$?
}

check() {
	local name="$1" description="$2"
	shift 2
	if "$@"; then
		passed=$((passed + 1))
		echo "[image] ✅ ${name}: ${description}"
	else
		failed=$((failed + 1))
		echo "[image] ❌ ${name}: ${description}" >&2
		sed 's/^/    /' "${calls}" "${calls}.log" >&2
	fi
}

builds() {
	awk '/^buildx build / { count++ } END { print count + 0 }' "${calls}"
}

values_of() {
	local argument="$1"
	grep '^buildx build ' "${calls}" | grep -oE -- "--build-arg ${argument}=[^ ]*" | cut -d= -f2-
}

bases_of() {
	local arch="$1"
	paste -d ' ' <(values_of "BASE_IMAGE_${arch}") <(values_of "BASE_DIGEST_${arch}") |
		sed 's/ /@sha256:/' | sort -u
}

first_answer() {
	local ref="$1"
	awk -v ref="${ref}" '$1 == ref { print ref "@sha256:" $2; exit }' "${calls}.digests"
}

run_image publish 0 --distro debian --publish --owner someone
check publish "the image is published" test "${code}" -eq 0
check publish "the release is probed and then pushed" test "$(builds)" -eq 2
check publish "both builds use the one base the registry named first" \
	test "$(bases_of AMD64)" = "$(first_answer "${debian}")"
check publish "both platforms use the same base" test "$(bases_of ARM64)" = "$(bases_of AMD64)"

run_image arch 0 --distro arch --load
check arch "the image is built" test "${code}" -eq 0
check arch "amd64 uses the digest of its own upstream" \
	test "$(bases_of AMD64)" = "$(first_answer arch/one:latest)"
check arch "arm64 uses the digest of its own upstream" \
	test "$(bases_of ARM64)" = "$(first_answer arch/two:base)"

BUILDX_BUILDER=fresh run_image builder 0 --distro debian --load
check builder "a builder that does not exist yet is created first" test "${code}" -eq 0

debian="debian:1-slim@sha256:$(printf 'a%.0s' {1..64})"
run_image digest 0 --distro debian --load
check digest "a base given with a digest is passed on without a second one" \
	test "$(values_of BASE_IMAGE_AMD64)" = debian:1-slim

run_image unanswered 1 --distro debian --load
check unanswered "a registry without a digest fails the build" test "${code}" -ne 0
check unanswered "nothing is built on an unknown base" test "$(builds)" -eq 0

echo "${passed} passed, ${failed} failed"
((failed == 0))
