#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
sha256sum --check --quiet SHA256SUMS
work=$(mktemp -d "${CLOCK13_TMP:-/tmp}/clock13_replay.XXXXXXXX")
export TMPDIR="$work"
"/root/.cache/dn-sca-tus-arm64/bin/python" -B audit.py "$work/results" > "$work/run.log" 2>&1 || { cat "$work/run.log"; exit 1; }
diff -r -q results "$work/results"
diff -q evidence/full_01.log "$work/run.log"
printf 'Byte-identical results and run log. Replay retained under %s\n' "$work"
