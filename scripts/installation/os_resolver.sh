#!/usr/bin/env bash
set -euo pipefail

osr_detect_raw_id() {
  if [[ -f /etc/os-release ]]; then
    . /etc/os-release
    echo "${ID:?/etc/os-release names no ID}"
  else
    echo "unknown"
  fi
}

osr_detect_id_like() {
  if [[ -f /etc/os-release ]]; then
    . /etc/os-release
    echo "${ID_LIKE:-}"
  else
    echo ""
  fi
}

osr_normalize_id() {
  local raw="${1:?raw id required}"
  local like="${2:-}"

  case "${raw}" in
    manjaro) echo "arch"; return 0 ;;
  esac

  case "${raw}" in
    arch|debian|ubuntu|fedora|centos) echo "${raw}"; return 0 ;;
  esac

  if [[ " ${like} " == *" arch "* ]]; then
    echo "arch"; return 0
  fi
  if [[ " ${like} " == *" debian "* ]]; then
    echo "debian"; return 0
  fi
  if [[ " ${like} " == *" fedora "* ]]; then
    echo "fedora"; return 0
  fi
  if [[ " ${like} " == *" rhel "* || " ${like} " == *" centos "* ]]; then
    echo "centos"; return 0
  fi

  echo "${raw}"
}

osr_get_os_id() {
  local raw like
  raw="$(osr_detect_raw_id)"
  like="$(osr_detect_id_like)"
  osr_normalize_id "${raw}" "${like}"
}

osr_is_supported() {
  local id="${1:?id required}"
  case "${id}" in
    arch|debian|ubuntu|fedora|centos) return 0 ;;
    *) return 1 ;;
  esac
}

osr_script_path_for() {
  local script_dir="${1:?script_dir required}"
  local os_id="${2:?os_id required}"
  local kind="${3:?kind required}"

  echo "${script_dir}/${os_id}/${kind}.sh"
}
