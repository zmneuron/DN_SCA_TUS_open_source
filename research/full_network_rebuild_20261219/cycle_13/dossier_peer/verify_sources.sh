#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
repo=/root/work/DN_SCA_TUS_full_network_rebuild
commit=95470755ace4da969eff6d593588e892b03bad81
test "$(git -C "$repo" rev-parse --verify "$commit^{commit}")" = "$commit"
while IFS= read -r source; do
    git -C "$repo" cat-file blob "$commit:$source" | cmp --silent - "tree/$source"
done < exports.txt
printf 'COMMIT %s\nVERIFIED_EXPORTED_FILES %s\n' "$commit" "$(wc -l <exports.txt)"
