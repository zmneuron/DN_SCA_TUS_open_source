#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
repo=/root/work/DN_SCA_TUS_full_network_rebuild
commit=1a310585e006d008b0147499acfc5f1feba7e4d0
archive=/tmp/dn_input_roles13_recheck.7XRF0S65
test "$(git -C "$repo" rev-parse --verify "$commit^{commit}")" = "$commit"
while IFS= read -r source; do
    git -C "$repo" cat-file blob "$commit:$source" | cmp --silent - "tree/$source"
done < exports.txt
printf 'CURRENT_COMMIT %s\nVERIFIED_CURRENT_FILES %s\n' "$commit" "$(wc -l <exports.txt)"
for sub in old_ce811240 old_2d1ac473; do
    prior=tree
    if [[ "$sub" == old_2d1ac473 ]]; then prior=legacy; fi
    diff --brief --recursive "$sub/src" "$archive/$prior/src"
    printf 'OLD_SOURCE_IDENTICAL %s %s files\n' "$sub" "$(find "$sub/src" -type f | wc -l)"
done
