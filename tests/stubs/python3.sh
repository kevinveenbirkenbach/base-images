#!/usr/bin/env bash
set -euo pipefail

if [[ "$1 ${2:-}" == "-m venv" ]]; then
	mkdir -p "$3/bin"
	ln -s "$(type -P true)" "$3/bin/python"
fi
