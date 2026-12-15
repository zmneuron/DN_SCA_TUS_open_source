#!/usr/bin/env bash
# Read-only. Write results only to an unused, external path.
set -euo pipefail
: "${AUDIT_REPO:?Original project root is required}"
: "${AUDIT_LOG_DIR:?New directory outside the project}"
export GIT_OPTIONAL_LOCKS=0
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
R="$(cd "$AUDIT_REPO" && pwd -P)"
D="$(realpath -m "$AUDIT_LOG_DIR")"
if [[ "$D" == "$R" || "$D" == "$R/"* || -e "$D" ]]; then exit 5; fi
mkdir -m 700 "$D"
cd "$R"
date -Iseconds >"$D/start.txt"
git rev-parse HEAD HEAD^{tree} >"$D/version.txt"
diff -u <(awk 'NR==2 || NR==3 {print $1}' "$ROOT/record/version_before.txt") "$D/version.txt" >"$D/diff_head.txt"
git --no-optional-locks status --short --untracked-files=all >"$D/status.txt"
diff -u "$ROOT/record/status_before.txt" "$D/status.txt" >"$D/diff_status.txt"
sha256sum --quiet -c "$ROOT/record/untracked_before.sha256" >"$D/untracked.log" 2>&1
sha256sum "$ROOT/record/untracked_before.sha256" >"$D/untracked_manifest.sha256"
awk '/  SHA256SUMS$/ {print}' "$ROOT/record/version_before.txt" | sha256sum -c - >"$D/check_root_manifest.log"
wc -l SHA256SUMS >"$D/count.txt"
sha256sum --quiet -c SHA256SUMS >"$D/rootcheck.log" 2>&1
git --no-optional-locks status --short --branch --untracked-files=all >"$D/branch_status.txt"
diff -u "$ROOT/record/status_before.txt" <(tail -n +2 "$D/branch_status.txt") >"$D/diff_status_end.txt"
git rev-parse HEAD HEAD^{tree} | diff -u "$D/version.txt" - >"$D/diff_head_end.txt"
ps -eo pid,comm,args | awk '$2 ~ /^(python[0-9.]*|mpirun|mpiexec|nest|[kK][wW]ave)/ && ($0 ~ /DN_SCA_TUS_open_source|closed_loop_precise|dn_sca_tus|run_batch_tus|nest.Simulate|kspaceFirstOrder|model.run|spindle_length/) {print $1, $2}' >"$D/process_match.txt"
date -Iseconds >"$D/end.txt"
echo 'HEAD and tree identical. Git status identical. Untracked bytes and root entries verified.' >"$D/summary.txt"
