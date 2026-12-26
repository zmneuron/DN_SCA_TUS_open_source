#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
repo=/root/work/DN_SCA_TUS_full_network_rebuild
commit=3d945b3928fa2b995f8cb4d877cf72c10fa6e84f
[[ "$(git -C "$repo" rev-parse --verify '3d945b39^{commit}')" == "$commit" ]]
mkdir -p pinned
git -C "$repo" archive "$commit" src/dn_sca_tus/full_network/{measurements,conditional,clamp,cohort,custody,file_access,spec,scalar_control,current_math,backend/neural}.py | tar -x -C pinned
