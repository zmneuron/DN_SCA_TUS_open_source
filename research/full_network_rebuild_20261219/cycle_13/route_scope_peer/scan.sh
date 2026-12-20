#!/usr/bin/env bash
set -euo pipefail
repo=/root/work/DN_SCA_TUS_full_network_rebuild
ref=ab52ae36e03c229b002e9c0297e48062f7861b08
r=research/full_network_rebuild_20261219
t=scripts/research
mkdir "$1"
out=$1
git -C "$repo" grep -n -E 'Lat_I_local_L|同一靶群|等峰|等面积|面积匹配|匹配面积|双匹配|匹配两项|全群峰|等电导|时间重心|分窗面积|双窗|三项匹配|面积系数|等总量|等总峰|等强度|等强|不同靶|时间质心|时间结构|同群|换位|匹配峰|同面积|时序匹配|匹配时序|equal.area|double.match|matching.*area|match.*peak|phase.shift|intensity.match' "$ref" -- "$r/*.md" "$r/**/*.md" "$t/*network*.py" "$t/*route*.py" | sed "s|$ref:$r/||;s|$ref:$t/||" > "$out/prior_search.txt"
git -C "$repo" grep -n -i -E 'CFA_L23E_R|无反馈|不可达|没有回|无回路|不能回|反向通路|最短时延|无路径|无投射|无法到达|全程与窗口|全程与观察|160\.5|等重心|位置.*强度' "$ref" -- "$r/*.md" "$r/**/*.md" | sed "s|$ref:$r/||" | cut -c 1-330 > "$out/prior_graph.txt"
git -C "$repo" grep -nE 'AcousticExposure\(|ExposureSchedule\(|tus_route_override|run_route_controls\(' "$ref" -- "$t/*.py"| sed "s|$ref:$t/||" | cut -c 1-200 > "$out/exposure_calls_2.txt"
