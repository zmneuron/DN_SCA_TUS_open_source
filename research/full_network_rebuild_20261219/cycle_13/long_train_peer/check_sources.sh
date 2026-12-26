#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
repo=/root/work/DN_SCA_TUS_full_network_rebuild
commit=3d945b3928fa2b995f8cb4d877cf72c10fa6e84f
[[ "$(git -C "$repo" rev-parse --verify '3d945b39^{commit}')" == "$commit" ]]
printf 'commit %s\n' "$commit"
while read -r file; do
    git -C "$repo" show "$commit:${file#pinned/}" | cmp - "$file"
    sha256sum "$file"
done < <(find pinned -type f | LC_ALL=C sort)
