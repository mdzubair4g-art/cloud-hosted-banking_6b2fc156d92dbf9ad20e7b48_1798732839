#!/usr/bin/env bash
# Create a runtime-only source ZIP suitable for deploy_ec2.sh.
set -Eeuo pipefail
SOURCE_ROOT="${1:-}"
OUTPUT_ZIP="${2:-cloudbank-release.zip}"
if [[ -z "$SOURCE_ROOT" || ! -d "$SOURCE_ROOT" ]]; then
  echo "Usage: $0 /path/to/integrated-cloudbank-source [output.zip]" >&2
  exit 2
fi
command -v zip >/dev/null || { echo "zip is required" >&2; exit 3; }
OUTPUT_ZIP="$(realpath -m "$OUTPUT_ZIP")"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
mkdir -p "$TMP_DIR/cloudbank"
for item in app.py database.py requirements.txt services templates static; do
  [[ -e "$SOURCE_ROOT/$item" ]] || { echo "Missing runtime item: $item" >&2; exit 4; }
  cp -a "$SOURCE_ROOT/$item" "$TMP_DIR/cloudbank/"
done
(
  cd "$TMP_DIR/cloudbank"
  zip -qr "$(basename "$OUTPUT_ZIP")" .
)
mkdir -p "$(dirname "$OUTPUT_ZIP")"
cp "$TMP_DIR/cloudbank/$(basename "$OUTPUT_ZIP")" "$OUTPUT_ZIP"
echo "Created runtime bundle: $OUTPUT_ZIP"
