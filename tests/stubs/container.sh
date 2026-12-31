#!/usr/bin/env bash
set -euo pipefail

[[ "$1" == run && "${*: -2:1}" == -lc ]]
exec bash -c "${*: -1}"
