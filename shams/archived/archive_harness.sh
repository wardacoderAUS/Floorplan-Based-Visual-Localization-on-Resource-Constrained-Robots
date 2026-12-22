#!/usr/bin/env bash
# archive_harness.sh - keep a complete copy of the harness before a new try changes it.
#
#   usage:  bash archived/archive_harness.sh <name>            (from shams)
#   e.g.:   bash archived/archive_harness.sh harness-second-try
#
# Copies the WHOLE harness/ folder as it is in the last commit (code, scripts, report, literature
# review, experiments with every result and log) to archived/<name>/harness/, and writes a list of
# checksums. It stops if something is not committed or if the name is already used. Afterwards, write
# archived/<name>/README.md: see README.md in this folder for what it must answer.
set -eu
cd "$(dirname "$0")/.."                                   # shams/
NAME=${1:?"give the archived try a name, e.g. harness-second-try"}
[ -e "archived/$NAME" ] && { echo "archived/$NAME exists already: nothing is overwritten"; exit 1; }
[ -z "$(git status --porcelain -- harness)" ] || { echo "harness/ has changes that are not committed: commit them first"; git status --short -- harness; exit 1; }
mkdir -p "archived/$NAME"
git archive HEAD harness | tar -x -C "archived/$NAME"
bash archived/make_manifest.sh "$NAME"
echo "archived/$NAME/harness is a complete copy of commit $(git rev-parse --short HEAD). Now write archived/$NAME/README.md"
