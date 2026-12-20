#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
py=/root/.cache/dn-sca-tus-arm64/bin/python
name="${1:-cases}"
[[ "$name" =~ ^[a-zA-Z0-9_-]+$ && ! -e "$name" ]]
mkdir "$name"
for phase in prepare check fresh; do
    "$py" -B -I prediction.py "$name" "$phase"
done
"$py" -B -I summarize.py "$name"
