from pathlib import Path
import json,sys
folder=Path(__file__).resolve().parent/sys.argv[1]
ops=json.loads((folder/"operations.json").read_text())
res=json.loads((folder/"results.json").read_text())
def sel(term):
    return [r for r in ops if term in r["operation"]]
def count(term):
    return len(sel(term))
pre=sel("wrong-version preflight")
assert res["monitored_operations"]==len(ops)
assert res["distinct_untouched_plans"]==len(set((r["version"],r["case"]) for r in pre))
assert res["preflight_mismatch_attempts"]==len(pre)
assert res["reads_during_mismatch"]==sum(len(r["opens"]) for r in pre)
assert res["permits_consumed_by_mismatch"]==sum(r["after"]["inputs.opened.json"] for r in pre)
assert res["clean_legacy_resume_once"]==sum(r["after"]["inputs.issued.json"] for r in sel("first reading, valid"))
bad=sel("first reading, invalid data")
assert res["previously_unopened_malformed_legacy_data_spent_on_first_read"]==sum(r["stage"]=="restore" and r["after"]["inputs.failed.json"] for r in bad)
assert res["current_bad_data_spent_on_first_read"]==sum(r["stage"]=="current" and r["after"]["inputs.failed.json"] for r in bad)
assert res["prior_failures_retained"]==sum(r["before"]["inputs.failed.json"] and r["after"]["inputs.failed.json"] for r in sel("restored-code retry after prior failure"))
assert res["blocked_retry_checks"]==count("retry")
assert res["retry_reads"]==sum(len(r["opens"]) for r in sel("retry"))
assert res["D_TUS_explicit_fit_blocked"]==all(r["error"] for r in sel("explicit train D_TUS fit")) and count("explicit train D_TUS fit")==1
assert res["D_TUS_old_pre_issue_blocked"]==all(r["error"] for r in sel("old forbidden before version mismatch")) and count("old forbidden before version mismatch")==1
assert res["D_TUS_old_sealed_before_unblind_blocked"]==all(r["error"] for r in sel("forbidden legacy sealed unblind")) and count("forbidden legacy sealed unblind")==1
assert res["D_TUS_forbidden_conditionals"]==count("conditional ")
assert res["D_TUS_forbidden_ordinary"]==count("ordinary ")
assert res["D_sham_explicit_training_declaration_scored_splits"]==sum(r["error"] is None for r in sel("D_sham declared fit then"))
neg=[r for r in ops if r["error"]]
with (folder/"negative_cases.json").open("x") as f:
    json.dump(neg,f,sort_keys=True,indent=2)
    f.write("\n")
print("COUNTS_VERIFIED_FROM_OPERATIONS",len(ops),"OBSERVED_REJECTIONS",len(neg))
