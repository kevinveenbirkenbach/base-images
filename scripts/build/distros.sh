#!/usr/bin/env bash
set -euo pipefail

: "${BASE_IMAGE_ARCH_AMD64:=archlinux:latest}"
: "${BASE_IMAGE_ARCH_ARM64:=menci/archlinuxarm:base}"
: "${BASE_IMAGE_DEBIAN:=debian:13-slim}"
: "${BASE_IMAGE_UBUNTU:=ubuntu:26.04}"
: "${BASE_IMAGE_FEDORA:=fedora:44}"
: "${BASE_IMAGE_CENTOS:=quay.io/centos/centos:stream10}"
# Param HELD_BACK: new majors that wait for a person, separated by blanks; without
# it the list of this repository counts, fedora:45 until OpenZFS ships fc45
if [[ -z "${HELD_BACK:-}" ]]; then
	HELD_BACK="fedora:45"
fi

pin_var_of() {
	local distro="$1"
	case "${distro}" in
	debian) echo BASE_IMAGE_DEBIAN ;;
	ubuntu) echo BASE_IMAGE_UBUNTU ;;
	fedora) echo BASE_IMAGE_FEDORA ;;
	centos) echo BASE_IMAGE_CENTOS ;;
	*)
		echo "ERROR: unknown distro '${distro}'" >&2
		exit 1
		;;
	esac
}

next_major_image() {
	local distro="$1" pin
	case "${distro}" in
	debian)
		pin="${BASE_IMAGE_DEBIAN#debian:}"
		echo "debian:$((${pin%%-*} + 1))-slim"
		;;
	ubuntu)
		pin="${BASE_IMAGE_UBUNTU#ubuntu:}"
		echo "ubuntu:$((10#${pin%%.*} + 2)).04"
		;;
	fedora)
		pin="${BASE_IMAGE_FEDORA#fedora:}"
		echo "fedora:$((pin + 1))"
		;;
	centos)
		pin="${BASE_IMAGE_CENTOS##*:stream}"
		echo "quay.io/centos/centos:stream$((pin + 1))"
		;;
	*)
		echo "ERROR: unknown distro '${distro}'" >&2
		exit 1
		;;
	esac
}

# Param $1: the reference of a new major
held_back() {
	[[ " ${HELD_BACK} " == *" $1 "* ]]
}

resolve_base_image() {
	local distro="$1" arch="$2"
	case "${distro}:${arch}" in
	arch:amd64) echo "${BASE_IMAGE_ARCH_AMD64}" ;;
	arch:arm64) echo "${BASE_IMAGE_ARCH_ARM64}" ;;
	debian:*) echo "${BASE_IMAGE_DEBIAN}" ;;
	ubuntu:*) echo "${BASE_IMAGE_UBUNTU}" ;;
	fedora:*) echo "${BASE_IMAGE_FEDORA}" ;;
	centos:*) echo "${BASE_IMAGE_CENTOS}" ;;
	*)
		echo "ERROR: unknown distro '${distro}' or architecture '${arch}'" >&2
		exit 1
		;;
	esac
}

is_rolling() {
	local distro="$1"
	case "${distro}" in
	arch) return 0 ;;
	debian | ubuntu | fedora | centos) return 1 ;;
	*)
		echo "ERROR: unknown distro '${distro}'" >&2
		exit 1
		;;
	esac
}

full_version_cmd() {
	local distro="$1"
	case "${distro}" in
	debian) echo 'cat /etc/debian_version' ;;
	ubuntu) echo "grep ^VERSION= /etc/os-release | cut -d = -f 2 | cut -d ' ' -f 1 | tr -d '\"'" ;;
	fedora | centos) echo "grep ^VERSION_ID= /etc/os-release | cut -d = -f 2 | tr -d '\"'" ;;
	*)
		echo "ERROR: unknown distro '${distro}'" >&2
		exit 1
		;;
	esac
}

content_cmd() {
	local distro="$1" recipe
	recipe="cat /build/scripts/installation/*.sh /build/scripts/installation/${distro}/*.sh"
	case "${distro}" in
	debian | ubuntu) echo "${recipe}; dpkg-query -W" ;;
	fedora | centos) echo "${recipe}; rpm -qa | sort" ;;
	*)
		echo "ERROR: unknown distro '${distro}'" >&2
		exit 1
		;;
	esac
}

version_prefixes() {
	local -a parts
	IFS=. read -ra parts <<<"$1"
	local acc="${parts[0]}" i
	echo "${acc}"
	for ((i = 1; i < ${#parts[@]}; i++)); do
		acc+=".${parts[i]}"
		echo "${acc}"
	done
}

resolve_platforms() {
	local distro="$1"
	case "${distro}" in
	arch | debian | ubuntu | fedora | centos) echo "linux/amd64,linux/arm64" ;;
	*)
		echo "ERROR: unknown distro '${distro}'" >&2
		exit 1
		;;
	esac
}
