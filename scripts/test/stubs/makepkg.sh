#!/usr/bin/env bash
# Param REQUIRED_VERSION: what the unpacked go.mod asks for
# Param INSTALLED: folder that receives go.mod and go.sum of what is installed
# Param BUILD_FAILS: 1 breaks the build, 0 lets it pass
set -euo pipefail

install=0
syncdeps=0
unpack=1
compile=1
for option in "$@"; do
	case "${option}" in
	-si) install=1 syncdeps=1 ;;
	--install) install=1 ;;
	--syncdeps) syncdeps=1 ;;
	--noextract) unpack=0 ;;
	--nobuild) compile=0 ;;
	--noconfirm) ;;
	*) exit 2 ;;
	esac
done
source_dir="src/yay-1.2.3"

unpack() {
	mkdir -p "${source_dir}"
	cat >"${source_dir}/go.mod" <<MODULE
module github.com/Jguer/yay/v1

go 1.21

require (
	github.com/example/other v1.0.0
	golang.org/x/net ${REQUIRED_VERSION:?}
)
MODULE
	echo "golang.org/x/net ${REQUIRED_VERSION} h1:stub=" >"${source_dir}/go.sum"
}

build() {
	mkdir -p "src/gopath/pkg/mod" "$(go env GOCACHE)/00"
	[[ -e dependencies && "${BUILD_FAILS:?}" == 0 ]] || exit 4
}

((syncdeps == 0)) || touch dependencies
((unpack == 0)) || unpack
((compile == 0)) || build
((install == 0)) || cp "${source_dir}/go.mod" "${source_dir}/go.sum" "${INSTALLED:?}/"
