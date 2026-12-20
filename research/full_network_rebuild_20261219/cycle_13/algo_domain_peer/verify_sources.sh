#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
repo=/root/work/DN_SCA_TUS_full_network_rebuild
commit=dc532fc116c74965e1b10a6f9bb3c7c9bb8e8fff
archive=/tmp/dn_input_roles13_domain.6sMUkg3L
test "$(git -C "$repo" rev-parse --verify "$commit^{commit}")" = "$commit"
while IFS= read -r source; do
   git -C "$repo" cat-file blob "$commit:$source" | cmp --silent - "tree/$source"
done < exports.txt
diff --brief --recursive old/src "$archive/tree/src"
diff --brief --recursive old/src shadow/tree/src
cmp --silent previous_prediction.py.txt "$archive/prediction.py"
cmp --silent shadow/prediction.py "$archive/prediction.py"
printf 'CURRENT %s %s files\n' "$commit" "$(wc -l < exports.txt)"
printf 'LEGACY d811bc693d41b112778ab8c58954b2613ea5122c %s files identical to previous archive, mirrored for shadow test\n' "$(find old/src -type f | wc -l)"
printf 'Legacy script byte-identical to %s/prediction.py\n' "$archive"
sha256sum previous_prediction.py.txt prediction.py source_change.diff
