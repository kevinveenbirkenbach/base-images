#!/usr/bin/env bash
# Param PUBLISHED: every address whose tag exists, separated by blanks
set -euo pipefail

address="${*: -1}"
found=0
[[ " ${PUBLISHED?} " == *" ${address} "* ]] && found=1
case "${address}" in
https://quay.io/*) ((found == 1)) && echo '{"tags": [{}]}' || echo '{"tags": []}' ;;
*) ((found == 1)) && printf 200 || printf 404 ;;
esac
