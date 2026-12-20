from pathlib import Path
import sys,json,hashlib
root=Path(__file__).resolve().parent/sys.argv[1]
def read(name):
    return json.loads((root/name).read_bytes())
def save(name,data):
    (root/name).write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")
legacy=read("legacy/check.json")
fresh=read("fresh/fresh.json")
pairs=read("pair/pair_checks.json")
fail=[r for r in legacy+fresh if r["result"]!="ok"]
assert all(r["opens"]==[] and not r["marker_after"] and r["manual_iterator_reads"]==0 for r in fail)
assert all(r["result"]=="development and holdout ephys differ in preparation" for r in fail)
assert all(not r["ledger_exists"] for r in fail if r in fresh)
assert all(not r.get("biological_validation") for r in legacy+fresh)
save("failed_predictions.json",fail)
checked=[]
for name in ("fresh/cross_bytes_ordinary","fresh/cross_bytes_conditional","legacy/legacy_artifact_ordinary","legacy/legacy_artifact_conditional"):
    file=root/name/"train-spontaneous.csv"
    declared=hashlib.sha256(file.read_bytes()).hexdigest()
    if name.endswith("ordinary"):
        role="model_sha256"
        declaration=read(name+"/ledger/held_out.freeze.json")
    else:
        role="parameters_sha256"
        declaration=json.loads(next((root/name/"licensed").glob("*/inputs.plan.json")).read_bytes())
    assert declaration[role]==declared and declaration["uses"]==[{"action":"fit","sample_ids":["matched"]}]
    assert declaration["measurement"]["settings"]["preparation"]=="in_vivo"
    assert "terminal_slice" in file.read_text()
    checked.append(dict(case=name,role=role,digest=declared,algorithm_and_registered_source_identical=True,
                   declared_training_samples=declaration["uses"],holdout_preparation="in_vivo",other_training_preparation="terminal_slice"))
save("confirmed_role_overlap.json",checked)
primary=next(x["receipt"] for x in pairs if x["case"]=="fully_matched")
res=dict(commit="d811bc693d41b112778ab8c58954b2613ea5122c",legacy_commit="95470755ace4da969eff6d593588e892b03bad81",
   synthetic_only=True,network_runs=0,biological_validation=False,
   legacy_explicit_cross_preparation_stopped=sum(r["result"]!="ok" for r in legacy),
   current_explicit_cross_preparation_stopped=sum(r["result"]!="ok" for r in fresh),
   fresh_matched_scored=sum("mae" in r and r["case"].startswith("control_") for r in fresh),
   legacy_matched_scored=sum(r["operation"]=="clean_open" and "mae" in r for r in legacy),
   unprotected_cross_preparation_algorithm_role_cases=len(checked),
   free_synthetic_outcome_iterators_consumed=sum(r["manual_iterator_reads"] for r in legacy+fresh),
   paired_checks=len(pairs),pair_rejected=sum(bool(x["error"]) for x in pairs),
   pairing_project_files_opened=sum(r["file_opens"] for r in pairs),
   internally_consistent_false_metadata_accepted=sum(x["case"].endswith("_new_pin") and not x["error"] for x in pairs),
   baseline_pair=primary,blank_status=read("pair/empty_receipt.json")["status"])
assert [res[k] for k in ("legacy_explicit_cross_preparation_stopped","current_explicit_cross_preparation_stopped",
          "fresh_matched_scored","legacy_matched_scored","unprotected_cross_preparation_algorithm_role_cases",
          "free_synthetic_outcome_iterators_consumed","paired_checks","pair_rejected","internally_consistent_false_metadata_accepted")]==[8,28,4,2,4,3,46,42,2]
save("results.json",res)
print(json.dumps(res,indent=2,sort_keys=True))
