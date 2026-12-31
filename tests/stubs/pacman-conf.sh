#!/usr/bin/env bash
# Param KEPT_OUT: every value of NoExtract, separated by blanks
set -euo pipefail

[[ "$1" == NoExtract ]]
read -ra values <<<"${KEPT_OUT?}"
printf '%s\n' "${values[@]}"
