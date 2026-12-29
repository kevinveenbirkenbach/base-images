#!/usr/bin/env bash
# Param BUILD_HOME: home folder of the user the command runs as
set -euo pipefail

shift 3
HOME="${BUILD_HOME:?}" exec "$@"
