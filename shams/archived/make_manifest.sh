#!/usr/bin/env bash
# make_manifest.sh - list every file of an archived try with its SHA-256 checksum, or check the list.
#   bash archived/make_manifest.sh <name>            writes archived/<name>/MANIFEST.sha256   (from shams)
#   bash archived/make_manifest.sh <name> --check    is everything still there and unchanged?
set -eu
cd "$(dirname "$0")/${1:?"name of the archived try"}"
sum() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }   # Linux / macOS
if [ "${2:-}" = --check ]; then
  if sum -c MANIFEST.sha256 > /tmp/manifest-check.txt 2>&1; then echo "complete and unchanged: $(wc -l < MANIFEST.sha256 | tr -d ' ') files"
  else grep -v ': OK$' /tmp/manifest-check.txt; exit 1; fi
else
  find . -type f ! -name MANIFEST.sha256 | LC_ALL=C sort | while IFS= read -r f; do sum "$f"; done > MANIFEST.sha256
  echo "$(wc -l < MANIFEST.sha256 | tr -d ' ') files listed in $1/MANIFEST.sha256"
fi
