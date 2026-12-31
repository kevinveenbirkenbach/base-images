#!/usr/bin/env bash
set -euo pipefail

fail() {
	echo "[contract] ❌ $*" >&2
	exit 1
}

promised=(git curl gpg rsync python3)
left_out=(captree pebble)
if command -v pacman >/dev/null; then
	promised+=(yay)
fi

for binary in "${promised[@]}"; do
	command -v "${binary}" >/dev/null || fail "missing: ${binary}"
	"${binary}" --version >/dev/null 2>&1 || fail "not runnable: ${binary}"
done

command -v cc >/dev/null || command -v gcc >/dev/null || fail "missing: cc/gcc"

for binary in "${left_out[@]}"; do
	if command -v "${binary}" >/dev/null; then
		fail "left out on purpose, but there: ${binary}"
	fi
done
if command -v pacman >/dev/null && ! grep -qx usr/bin/captree <<<"$(pacman-conf NoExtract)"; then
	fail "the next update of its package brings captree back"
fi

folder="$(mktemp -d)"
python3 -m venv "${folder}/venv" >/dev/null || fail "python3 -m venv does not work"
"${folder}/venv/bin/python" -m pip --version >/dev/null || fail "pip missing inside a fresh venv"

curl -sSf https://github.com >/dev/null || fail "TLS to github.com fails: trust store unusable"

echo "[contract] ✅ $(. /etc/os-release && echo "${PRETTY_NAME}") on $(uname -m)"
