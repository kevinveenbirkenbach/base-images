#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[arch/dependencies] Installing Arch build dependencies..."

if [[ "$(pacman --sync --help 2>&1)" == *--disable-sandbox* ]] &&
  ! grep -q '^DisableSandbox' /etc/pacman.conf; then
  echo "[arch/dependencies] Disabling the pacman download sandbox for this build."
  sed -i '/^\[options\]/a DisableSandbox' /etc/pacman.conf
fi

echo "[arch/dependencies] Leaving out captree, nothing that builds on this image uses it."
printf '\n[options]\nNoExtract = usr/bin/captree\n' >>/etc/pacman.conf
rm -f /usr/bin/captree

pacman -Syu --noconfirm

if ! pacman-key --list-sigs &>/dev/null; then
    echo "[arch/dependencies] Initializing pacman keyring..."
    pacman-key --init
    pacman-key --populate archlinux
fi

pacman -S --noconfirm --needed \
  base-devel \
  git \
  gnupg \
  rsync \
  curl \
  ca-certificates \
  python \
  python-pip \
  xz

pacman -Scc --noconfirm

AUR_SETUP="${SCRIPT_DIR}/aur-builder-setup.sh"

if [[ ! -x "${AUR_SETUP}" ]]; then
  echo "[arch/dependencies] ERROR: AUR builder setup script not found or not executable: ${AUR_SETUP}"
  exit 1
fi

echo "[arch/dependencies] Running AUR builder setup..."
bash "${AUR_SETUP}"

echo "[arch/dependencies] Done."
