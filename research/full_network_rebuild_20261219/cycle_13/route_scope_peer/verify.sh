#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
py=/root/.cache/dn-sca-tus-arm64/bin/python
sha256sum -c precommit.sha256
sha256sum -c addendum.sha256
sha256sum -c history_addendum.sha256
sha256sum -c review.sha256
repo=/root/work/DN_SCA_TUS_full_network_rebuild
ref=ab52ae36e03c229b002e9c0297e48062f7861b08
digest="$(git -C "$repo" show "$ref:research/full_network_rebuild_20261219/cycle_04/routes_01/protocol.json" | sha256sum)"
test "${digest%% *}" = 9fc859c4908da994b23c0ad580abb6d3167547d40019cf88555141700137a632
echo "Frozen historical protocol hash verified"
diff -qr run_01 run_02
cmp run_01.log run_02.log
for file in normalization history; do
    cmp "$file.csv" "${file}_02.csv"
    cmp "$file.log" "${file}_02.log"
done
d=$(mktemp -d "$PWD/replay_XXXXXXXX")
bash scan.sh "$d/search"
diff -qr search_01 "$d/search"
"$py" -B review.py "$d/new" >"$d/new.log"
diff -qr run_01 "$d/new"
cmp run_01.log "$d/new.log"
for file in normalization history; do
    "$py" -B "$file.py" "$d/new" "$d/$file.csv" > "$d/$file.log"
    cmp "$file.csv" "$d/$file.csv"
    cmp "$file.log" "$d/$file.log"
done
echo "All algebra, source and file comparisons passed"
echo "Replay folder $d"
