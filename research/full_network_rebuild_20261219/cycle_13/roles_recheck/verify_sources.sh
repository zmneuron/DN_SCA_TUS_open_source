#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
repo=/root/work/DN_SCA_TUS_full_network_rebuild
commit=ce8112409475bbaaa57b04b1d21d4ae08442c7f3
archive=/tmp/dn_input_roles13.PwgQgltl
test "$(git -C "$repo" rev-parse --verify "$commit^{commit}")" = "$commit"
while IFS= read -r source; do
    git -C "$repo" cat-file blob "$commit:$source" | cmp --silent - "tree/$source"
done < exports.txt
printf 'CURRENT_COMMIT %s\nVERIFIED_CURRENT_FILES %s\n' "$commit" "$(wc -l <exports.txt)"
while IFS= read -r source; do
    cmp --silent "legacy/$source" "$archive/tree/$source"
done < legacy_exports.txt
printf 'LEGACY_BASE 2d1ac473c8cb4654a9c39eecf233f2d10b594cde\nVERIFIED_LEGACY_FILES %s\n' "$(wc -l <legacy_exports.txt)"
sed -n '20,116p;141,142p' "$archive/check_roles.py" | cmp --silent - <(sed -n '22,120p' recheck.py)
echo 'FIRST_ROUND_SYNTHETIC_FIXTURE_IDENTICAL yes'
