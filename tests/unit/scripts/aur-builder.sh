#!/usr/bin/env bash
set -euo pipefail

for tool in go jq; do
	command -v "${tool}" >/dev/null || {
		echo "[aur-builder] ❌ this test needs ${tool}" >&2
		exit 1
	}
done

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SANDBOX="$(mktemp -d)"
trap 'rm -rf "${SANDBOX}"' EXIT

cp -R "${REPO_ROOT}/scripts/installation" "${SANDBOX}/installation"
mkdir "${SANDBOX}/bin" "${SANDBOX}/host"
ln -s "$(type -P true)" "${SANDBOX}/host/yay"
PATH="${SANDBOX}/host:${PATH}"
for stub in git makepkg runuser; do
	install -m 0755 "${REPO_ROOT}/tests/stubs/${stub}.sh" "${SANDBOX}/bin/${stub}"
done
ln -s "$(type -P true)" "${SANDBOX}/bin/pacman"
ln -s "$(type -P true)" "${SANDBOX}/bin/sudo"

unprivileged=()
if ((EUID == 0)); then
	unprivileged=(setpriv --reuid=65534 --regid=65534 --clear-groups)
	chown -R 65534:65534 "${SANDBOX}"
fi
chmod -R u+rwX "${SANDBOX}"
for needed in awk bash cat chmod cp dirname getent go id mkdir mktemp rm sed sort touch; do
	found="$("${unprivileged[@]}" bash -c "type -P ${needed}")"
	ln -s "${found}" "${SANDBOX}/bin/${needed}"
done

passed=0
failed=0

run_setup() {
	local name="$1" required="$2" build_fails="$3"
	home="${SANDBOX}/${name}/home"
	installed="${SANDBOX}/${name}/installed"
	"${unprivileged[@]}" mkdir -p "${home}/.config/go/telemetry" "${installed}"
	echo off >"${home}/.config/go/telemetry/mode"
	code=0
	"${unprivileged[@]}" env PATH="${SANDBOX}/bin" BUILD_HOME="${home}" INSTALLED="${installed}" \
		REQUIRED_VERSION="${required}" BUILD_FAILS="${build_fails}" \
		bash "${SANDBOX}/installation/arch/aur-builder-setup.sh" >"${SANDBOX}/${name}/log" 2>&1 || code=$?
}

check() {
	local name="$1" description="$2"
	shift 2
	if "$@"; then
		passed=$((passed + 1))
		echo "[aur-builder] ✅ ${name}: ${description}"
	else
		failed=$((failed + 1))
		echo "[aur-builder] ❌ ${name}: ${description}" >&2
		sed 's/^/    /' "${SANDBOX}/${name}/log" >&2
	fi
}

required_version() {
	(cd "${installed}" && go mod edit -json) | jq -r '.Require[] | select(.Path == "golang.org/x/net") | .Version'
}

at_least() {
	local floor="$1" version="$2"
	printf '%s\n' "${floor}" "${version}" | sort -V -C
}

sums_cover() {
	local version="$1"
	grep -qE "^golang.org/x/net ${version} h1:" "${installed}/go.sum" &&
		grep -qE "^golang.org/x/net ${version}/go.mod h1:" "${installed}/go.sum"
}

is_clean() {
	local folder="$1" left
	left="$(find "${folder}" -mindepth 1 -maxdepth 2 -not -path "${folder}/.config*")"
	[[ -z "${left}" ]] || {
		echo "${left}" >&2
		return 1
	}
}

run_setup vulnerable v0.63.0 0
check vulnerable "the setup succeeds" test "${code}" -eq 0
check vulnerable "yay is built without the vulnerable module" at_least v0.64.0 "$(required_version)"
check vulnerable "the raised module comes with its two checksums" sums_cover "$(required_version)"
check vulnerable "sources and caches of the build are gone" is_clean "${home}"

run_setup newer v0.99.0 0
check newer "the setup succeeds" test "${code}" -eq 0
check newer "a newer module is not lowered" test "$(required_version)" = v0.99.0

run_setup broken v0.63.0 1
check broken "a failed build fails the setup" test "${code}" -ne 0
check broken "a failed build leaves no sources and caches behind" is_clean "${home}"

rm "${SANDBOX}/installation/arch/yay-build.sh"
run_setup incomplete v0.63.0 0
check incomplete "a missing build script fails the setup" test "${code}" -ne 0

echo "${passed} passed, ${failed} failed"
((failed == 0))
