#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
py=/root/.cache/dn-sca-tus-arm64/bin/python
name="${1:-cases}"
[[ "$name" =~ ^[a-zA-Z0-9_-]+$ && ! -e "$name" ]]
mkdir "$name"
for phase in prepare check fresh; do
    "$py" -B -I prediction.py "$name" "$phase"
done
"$py" -B -I pairing.py "$name"
"$py" -B -I summarize.py "$name"
