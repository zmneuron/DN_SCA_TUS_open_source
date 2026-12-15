#!/bin/bash
set -eu
cd "$(dirname "$0")"
sha256sum -c prereg.sha256
origin=/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length
destination=$PWD/inputs
mkdir "$destination"
cd "$origin"
cp --parents nominal_target/record/{raw_manifest.json,run.json} nominal_target/record/{base,fine}_18*/{native,nominal}_*/{trace.npz,trial.json} task/{base,fine}/x64*/{metrics.json,run.json} "$destination"
cd "$destination"
find . -type f -print0 | sort -z | xargs -0 sha256sum > ../inputs.sha256
