#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
repo=/root/work/DN_SCA_TUS_full_network_rebuild
commit=d811bc693d41b112778ab8c58954b2613ea5122c
archive=/tmp/dn_input_roles13_dossier.pk2JFTBD
test "$(git -C "$repo" rev-parse --verify "$commit^{commit}")" = "$commit"
while IFS= read -r source; do
   git -C "$repo" cat-file blob "$commit:$source" | cmp --silent - "tree/$source"
done < exports.txt
diff --brief --recursive old/src "$archive/tree/src"
printf 'CURRENT %s %s files\n' "$commit" "$(wc -l < exports.txt)"
printf 'LEGACY 95470755ace4da969eff6d593588e892b03bad81 %s files identical to previous archive\n' "$(find old/src -type f | wc -l)"
