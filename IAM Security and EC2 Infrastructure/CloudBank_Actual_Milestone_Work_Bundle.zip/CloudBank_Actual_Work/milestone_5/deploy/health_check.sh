#!/usr/bin/env bash
set -euo pipefail
URL="${1:-http://127.0.0.1/health}"
curl --fail --silent --show-error --max-time 10 "$URL"
printf '\n'
