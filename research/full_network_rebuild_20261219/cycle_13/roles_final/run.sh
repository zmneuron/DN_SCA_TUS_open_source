#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
py=/root/.cache/dn-sca-tus-arm64/bin/python
name="${1:-cases}"
[[ "$name" =~ ^[A-Za-z0-9_-]+$ && ! -e "$name" ]]
mkdir "$name"
for old in old_2d1ac473 old_ce811240; do
  for stage in prepare mismatch restore spent; do
    "$py" -B -I final_check.py "$name" "$old" "$stage"
  done
done
"$py" -B -I final_check.py "$name" tree current
"$py" -B -I final_check.py "$name" tree summary
"$py" -B -I inspect_results.py "$name"
