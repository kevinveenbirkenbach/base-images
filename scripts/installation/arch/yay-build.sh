#!/usr/bin/env bash
set -euo pipefail

MODULE="golang.org/x/net"
MODULE_VERSION="v0.64.0"
MODULE_SUM="h1:53ifrhEzp+ONK30skBCpjs0ucZyn/eIpWUhqQQjrFNM="
MODULE_GOMOD_SUM="h1:gOcQcV4PHo2QhD63hJ2d6hB5KrznRWNqYXmFsfIVSWc="

MAX_TIME=300
SLEEP_INTERVAL=20

WORK_DIR="$(mktemp -d ~/yay-build.XXXXXX)"
trap 'rm -rf "${WORK_DIR}"' EXIT
export GOCACHE="${WORK_DIR}/go-build"
export GOPATH="${WORK_DIR}/gopath"

clone_with_retry() {
  local elapsed=0

  while true; do
    rm -rf yay
    if git clone https://aur.archlinux.org/yay.git yay; then
      echo "[yay-build] yay repository cloned successfully."
      return 0
    fi

    echo "[yay-build] git clone failed (likely 504). Retrying in ${SLEEP_INTERVAL}s..."
    sleep "${SLEEP_INTERVAL}"
    elapsed=$((elapsed + SLEEP_INTERVAL))

    if (( elapsed >= MAX_TIME )); then
      echo "[yay-build] ERROR: Aborted after 5 minutes of retry attempts."
      return 1
    fi
  done
}

raise_module() {
  local required
  required="$(sed 's/^require //' go.mod | awk -v module="${MODULE}" '$1 == module { print $2 }')"
  if [[ -z "${required}" ]]; then
    echo "[yay-build] yay does not require ${MODULE}."
    return 0
  fi

  if printf '%s\n' "${MODULE_VERSION}" "${required}" | sort -V -C; then
    echo "[yay-build] yay already requires ${MODULE} ${required}."
    return 0
  fi

  echo "[yay-build] Raising ${MODULE} from ${required} to ${MODULE_VERSION}."
  go mod edit -require="${MODULE}@${MODULE_VERSION}"
  printf '%s\n' \
    "${MODULE} ${MODULE_VERSION} ${MODULE_SUM}" \
    "${MODULE} ${MODULE_VERSION}/go.mod ${MODULE_GOMOD_SUM}" >>go.sum
}

cd "${WORK_DIR}"
clone_with_retry
cd yay
makepkg --nobuild --syncdeps --noconfirm
(
  cd src/yay-*/
  raise_module
)
makepkg --noextract --install --noconfirm
