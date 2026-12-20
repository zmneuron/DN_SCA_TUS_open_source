"""Independent CSV and dossier review of metadata only. No research data and no simulation."""
from pathlib import Path
import sys,hashlib,csv,json,io
from copy import deepcopy
from dataclasses import asdict,replace
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/"tree/src"))
from dn_sca_tus import full_network as fn
from dn_sca_tus.full_network import measurements as m,conditional as cond
assert Path(m.__file__).resolve().is_relative_to(BASE/"tree/src")
name=sys.argv[1]
assert Path(name).name==name and name not in (".","..")
OUT=BASE/name
OUT.mkdir(exist_ok=False)
SRC=OUT/"metadata_only"
SRC.mkdir()
# This independent reference is copied from the preregistration, not derived from program constants.
PLAN={
 "capacitance":("passive_intrinsic","","pF","C_pF","passive"),
 "input_resistance":("passive_intrinsic","","MOhm","effective_resistance","passive"),
 "time_constant":("passive_intrinsic","","ms","effective_tau","passive"),
 "threshold":("spike_threshold","","mV","Vth_mV","threshold"),
 "fi_curve":("fi_response","","pA_Hz","intrinsic_response","fi"),
 "epsc":("synaptic_current","EPSC","pA","excitatory_waveform","exc"),
 "ipsc":("synaptic_current","IPSC","pA","inhibitory_waveform","inh")}
ANIMALS=("animal_id","litter_id","split","condition","batch_id","aliases_json","evidence_label")
SAMPLES=("sample_id","animal_id","modality","preparation","source_sha256","identity_status","evidence_label","unit_id","component","original_sha256")
assert tuple(m.ANIMAL_HEADER)==ANIMALS and tuple(m.SAMPLE_HEADER)==SAMPLES
def sha(b):
    return hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
def encoded(x):
    return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def doc(path,x):
    path.write_bytes(encoded(x))
    return sha(encoded(x))
def tab(path,cols,rows):
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
def person(a,split,condition):
    return dict(animal_id=a,litter_id="L-"+a,split=split,condition=condition,batch_id="mock-batch",
                aliases_json=json.dumps(["alias-"+a]),evidence_label="synthetic")
animals=[person("A","train","D_sham"),person("B","held_out","D_sham"),person("C","train","H_sham"),
         person("D","train","D_sham"),person("U","train","D_TUS")]
names={x["animal_id"]:x for x in animals}
def source(s,owner,unit,modality,component="",protocol="declared protocol for a synthetic illustration",prep="terminal_slice"):
    record=dict(sample_id=s,animal_id=owner,unit_id=unit,modality=modality,component=component,identity_status="confirmed",
                preparation=prep,evidence_label="synthetic")
    desc=dict(declaration=record,split=names[owner]["split"],condition=names[owner]["condition"],
              protocol=protocol,synthetic_metadata_only=True,contains_measurement_values=False)
    first=dict(kind="mock-source-description",**desc)
    d1=doc(SRC/(s+".source.json"),first)
    second=dict(kind="mock-export-description",original_sha256=d1,**desc)
    d2=doc(SRC/(s+".export.json"),second)
    return {**record,"source_sha256":d2,"original_sha256":d1}
s0=[
 source("passive","A","unit-a","passive_intrinsic",protocol="passive membrane properties only"),
 source("threshold","A","UNIT-A","spike_threshold",protocol="active depolarizing current steps with action potential onset by voltage derivative"),
 source("fi","A","ｕｎｉｔ－ａ","fi_response",protocol="paired command current and firing frequency columns"),
 source("exc","A","unit-b","synaptic_current","EPSC"),
 source("inh","A","Unit-B","synaptic_current","IPSC"),
 source("held_spikes","B","unit-h","spontaneous"),
 source("held_exc","B","unit-e","synaptic_current","EPSC"),
 source("other_exc","C","unit-b","synaptic_current","EPSC"),
 source("second_thr","D","unit-a","spike_threshold"),
 source("treatment_exc","U","unit-b","synaptic_current","EPSC"),
 source("train_spikes","A","unit-prior","spontaneous")]
records={s["sample_id"]:s for s in s0}
inventory=dict(label="synthetic metadata inventory, no waveform and no measured values",rows=s0,people=animals)
inventory_sha=doc(SRC/"inventory.json",inventory)
def subject(a):
    return dict(animal_id=a,age=None,age_unit=None,disease_stage=None)
def row(k,which=None):
    modality,component,unit,constraint,sid=PLAN[k]
    if which is not None:
        sid=which
    rec=records[sid]
    return dict(animal_id=rec["animal_id"],sample_id=sid,measurement=k,unit=unit,constraint=constraint,source_sha256=rec["source_sha256"])
d0=dict(schema="lcn-subtype-intake/1",evidence_label="synthetic",registry_sha256=None,
        source_locator="../metadata_only/inventory.json",source_sha256=inventory_sha,
        species="Mus musculus",subtype=None,model_line="mock-line",genotype="mock-genotype",
        genetic_background="simulation-only",genotype_method="mock-document",preparation="terminal_slice",
        nucleus="Lat",laterality="left",cell_class="glutamatergic",identity_method="mock-marker",
        training_subjects=[subject("A")],input_measurements=[row(k) for k in PLAN],holdout_animal_ids=["B"])
policy=m.SpikePolicy("terminal_slice","Lat","left","glutamatergic","cell_attached",33,35,0,1000,sha("mock-detector"),20000)
# Synthetic measurement contract values describe the proposed acquisition clock, not observations.
traces=[];watch=False
def hook(event,args):
    if watch and event=="open" and isinstance(args[0],str) and str(SRC)+"/" in args[0]:
        traces.append(args[0])
sys.addaudithook(hook)
out=[]
def review(case,kind,*,d=None,samples=None,p=policy,expect="accepted",stats=None):
    global watch
    d=deepcopy(d0 if d is None else d)
    seq=deepcopy(s0 if samples is None else samples)
    dest=OUT/case
    dest.mkdir()
    tab(dest/"animals.csv",ANIMALS,animals)
    tab(dest/"samples.csv",SAMPLES,seq)
    path=dest/"intake.json"
    report=dict(case=case,kind=kind,expected=expect)
    reg=rv=None
    traces.clear()
    try:
        watch=True
        phase="load_registry"
        reg=m.load_registry(dest/"animals.csv",dest/"samples.csv",evidence_label="synthetic")
        report["registry_sha256"]=reg.sha256
        if not d["registry_sha256"]:
            d["registry_sha256"]=reg.sha256
        doc(path,d)
        phase="load_subtype_intake"
        rv=fn.load_subtype_intake(path,registry=reg)
        rc=rv.receipt()
        assert rc["status"]=="synthetic_interface_only" and rc["scope"]=="declared_metadata_only"
        assert not any(rc[k] for k in ("automatic_activation","biological_validation","measurement_values_verified",
                                    "original_payloads_verified","holdout_outcomes_read","animal_effect_estimated"))
        assert rc["runtime_profile"]=="SCA_unspecified" and rc["disease_status"]=="unparameterized_neutral"
        report["receipt"]=rc
        counters=tuple(rc[k] for k in ("measurement_rows","training_samples","training_units","training_subjects","holdout_ids"))
        if stats is not None:
            assert counters==stats,(case,counters,stats)
        phase="validate_roster"
        p.validate_roster(reg)
        report["same_registry_roster_ok"]=True
        report["observed"]="accepted"
    except ValueError as error:
        report["observed"]=phase
        report["reason"]=str(error)
    finally:
        watch=False
        report["metadata_source_opens"]=len(traces)
        assert not traces
        report["as_expected"]=report["observed"]==expect
        doc(dest/"record.json",report)
        out.append(report)
    return reg,rv
def drow(k,**changes):
    d=deepcopy(d0)
    for entry in d["input_measurements"]:
        if entry["measurement"]==k:
            entry.update(changes)
    return d
def substitute(k,sid):
    d=deepcopy(d0)
    d["input_measurements"]=[row(k,sid) if x["measurement"]==k else x for x in d["input_measurements"]]
    return d
def changed(sid,**changes):
    return [{**entry,**changes} if entry["sample_id"]==sid else entry for entry in s0]
def bad(case,*,d=None,samples=None,phase="load_subtype_intake"):
    return review(case,"negative",d=d,samples=samples,expect=phase)
# Primary interoperability and true denominator controls.
reg,approved=review("complete","positive",stats=(7,5,2,1,1))
for k in PLAN:
    review("single_"+k,"positive",d={**d0,"input_measurements":[row(k)]},stats=(1,1,1,1,1))
review("two_currents","positive",d={**d0,"input_measurements":[row("epsc"),row("ipsc")]},stats=(2,2,1,1,1))
review("two_owners_same_local_unit","positive",d={**d0,"training_subjects":[subject("A"),subject("D")],
       "input_measurements":[*d0["input_measurements"],row("threshold","second_thr")]},stats=(8,6,3,2,1))
alias_case=drow("capacitance",animal_id="Alias-a",sample_id="PASSIVE")
alias_case["training_subjects"]=[subject("ALIAS-A")]
alias_case["holdout_animal_ids"]=["alias-b"]
review("canonical_alias","positive",d=alias_case,stats=(7,5,2,1,1))
# Each unit/constraint/modality/source is intentionally checked against an independent reference.
for k,(modality,component,unit,constraint,sid) in PLAN.items():
    bad("unit_"+k,d=drow(k,unit="pA/Hz" if k=="fi_curve" else "V"))
    bad("constraint_"+k,d=drow(k,constraint="passive_slope"))
    bad("modality_"+k,samples=changed(sid,modality="synaptic_events" if component else "spontaneous"))
    bad("origin_"+k,d=drow(k,source_sha256=records["train_spikes"]["source_sha256"]))
    bad("wrong_owner_"+k,d=drow(k,animal_id="D"))
    bad("technical_repeat_"+k,d={**d0,"input_measurements":[*d0["input_measurements"],
            {**row(k),"sample_id":sid.upper(),"animal_id":"alias-A"}]})
for k,sid,wrong in (("epsc","exc","IPSC"),("ipsc","inh","EPSC")):
    bad("receptor_swapped_"+k,samples=changed(sid,component=wrong),phase="load_registry")
    bad("receptor_distinct_unit_"+k,samples=changed(sid,component=wrong,unit_id="unit-special"))
    bad("receptor_missing_"+k,samples=changed(sid,component=""))
bad("shared_current_original",samples=changed("inh",original_sha256=records["exc"]["original_sha256"]),phase="load_registry")
bad("shared_current_export",samples=changed("inh",source_sha256=records["exc"]["source_sha256"]),phase="load_registry")
bad("duplicate_independent_unit",samples=changed("second_thr",animal_id="alias-A"),phase="load_registry")
bad("generic_intrinsic",samples=changed("passive",modality="intrinsic"),phase="load_registry")
bad("threshold_passive_protocol",d=substitute("threshold","passive"))
bad("threshold_fi_protocol",d=substitute("threshold","fi"))
bad("threshold_spontaneous",d=substitute("threshold","train_spikes"))
bad("outcome_measurement",d=drow("threshold",measurement="firing_rate_hz"))
bad("outcome_used_as_current",d=substitute("epsc","held_spikes"))
bad("identity_unconfirmed",samples=changed("threshold",identity_status="unconfirmed"))
bad("mixed_in_vivo",samples=changed("fi",preparation="in_vivo"))
bad("mismatched_ex_vivo_dossier",d={**d0,"preparation":"ex_vivo"})
bad("mixed_held",d=substitute("epsc","held_exc"))
bad("mixed_H_sham",d=substitute("epsc","other_exc"))
bad("mixed_D_TUS",d=substitute("epsc","treatment_exc"))
bad("train_as_held",d={**d0,"holdout_animal_ids":["alias-A"]})
bad("held_as_train",d={**d0,"training_subjects":[subject("B")]})
bad("wrong_subject",d={**d0,"training_subjects":[subject("D")]})
bad("undeclared_sibling_owner",d={**d0,"input_measurements":[*d0["input_measurements"],row("threshold","second_thr")]})
bad("duplicate_train_alias",d={**d0,"training_subjects":[subject("A"),subject("alias-A")]})
bad("duplicate_holdout_alias",d={**d0,"holdout_animal_ids":["B","alias-B"]})
bad("wrong_registry_hash",d={**d0,"registry_sha256":sha("independent")})
bad("missing_source",d={**d0,"source_sha256":None,"source_locator":None})
for sid in ("held_spikes","held_exc","treatment_exc"):
    for field in ("source_sha256","original_sha256"):
        bad("reserved_top_"+sid+"_"+field,d={**d0,"source_sha256":records[sid][field].upper()})
swapped=[{**s,"component":{"EPSC":"IPSC","IPSC":"EPSC"}[s["component"]]} if s["sample_id"] in ("exc","inh") else s for s in s0]
bad("both_components_reversed",samples=swapped)
bad("fi_curve_as_slope",d=drow("fi_curve",unit="Hz/pA"))
# These are separate probes of unverified collection/ownership declarations, not eligibility failures.
def crossed(first,second):
    swap={first:second,second:first}
    return [{**s,**{k:records[swap[s["sample_id"]]][k] for k in ("original_sha256","source_sha256")}}
             if s["sample_id"] in swap else s for s in s0]
review("cross_owner_same_component","boundary",d=drow("epsc",source_sha256=records["other_exc"]["source_sha256"]),
          samples=crossed("exc","other_exc"),stats=(7,5,2,1,1))
swapboth=drow("epsc",source_sha256=records["inh"]["source_sha256"])
next(x for x in swapboth["input_measurements"] if x["measurement"]=="ipsc")["source_sha256"]=records["exc"]["source_sha256"]
review("cross_current_payloads","boundary",d=swapboth,samples=crossed("exc","inh"),stats=(7,5,2,1,1))
review("same_source_new_unit","boundary",samples=changed("fi",unit_id="unit-a-protocol-fi"),stats=(7,5,3,1,1))
review("wrong_top_digest","boundary",d={**d0,"source_sha256":sha("nonexistent inventory")},stats=(7,5,2,1,1))
review("unrelated_top_record","boundary",d={**d0,"source_sha256":records["other_exc"]["source_sha256"],
       "source_locator":"../metadata_only/other_exc.export.json"},stats=(7,5,2,1,1))
review("incompatible_roster_policy","boundary",p=replace(policy,laterality="right",cell_class="gabaergic"),stats=(7,5,2,1,1))
review("held_unit_failed","boundary",samples=changed("held_spikes",identity_status="failed"),stats=(7,5,2,1,1))
review("missing_held_recording","boundary",samples=[s for s in s0 if s["sample_id"]!="held_spikes"],
       expect="validate_roster",stats=(7,5,2,1,1))
_,missing=review("listed_subject_without_measurements","boundary",d={**d0,"training_subjects":[subject("A"),subject("D")]},
               stats=(7,5,2,2,1))
assert "measurement_for_each_subject" in missing.receipt()["missing"]
new=source("threshold_passive_only","A","unit-a","spike_threshold",protocol="passive membrane only, no active firing protocol and no onset criterion")
replacement=[new if s["sample_id"]=="threshold" else s for s in s0]
alternate=dict(inventory,rows=replacement)
alt_sha=doc(SRC/"alternate_inventory.json",alternate)
alt=drow("threshold",sample_id=new["sample_id"],source_sha256=new["source_sha256"])
alt.update(source_sha256=alt_sha,source_locator="../metadata_only/alternate_inventory.json")
review("threshold_no_active_method","boundary",d=alt,samples=replacement,stats=(7,5,2,1,1))
# Cross-interface boundary. Every row, backing metadata file and summary hash agree.
# Ask whether a D_sham roster with a different holding preparation is rejected by either API.
record_in_vivo=source("held_in_vivo","B","unit-h","spontaneous",protocol="declared extracellular in-vivo recording",prep="in_vivo")
cross_prep=[s for s in s0 if s["animal_id"]!="B"]+[record_in_vivo]
cross_sha=doc(SRC/"cross_prep_inventory.json",dict(inventory,rows=cross_prep))
cross_d={**d0,"source_locator":"../metadata_only/cross_prep_inventory.json","source_sha256":cross_sha}
independent_policy=replace(policy,preparation="in_vivo",recording_mode="extracellular")
review("cross_prep_two_nominally_valid_protocols","boundary",d=cross_d,samples=cross_prep,
       p=independent_policy,stats=(7,5,2,1,1))
bad("cross_prep_with_shared_policy",d=cross_d,samples=cross_prep,phase="validate_roster")
doc(OUT/"cross_prep_two_nominally_valid_protocols"/"roster_policy.json",asdict(independent_policy))
doc(OUT/"cross_prep_with_shared_policy"/"roster_policy.json",asdict(policy))
# Non-payload compatibility checks.
template=fn.load_subtype_intake(BASE/"tree/models/full_network/subtype_intake.template.json").receipt()
assert template["status"]=="pending_metadata" and template["training_samples"]==0 and template["measurement_rows"]==0
assert template["runtime_profile"]=="SCA_unspecified" and not template["automatic_activation"]
doc(OUT/"pending_template_receipt.json",template)
passive=cond.Channel("passive",("capacitance","input_resistance","tau"),1000,sampling_rate_hz=10000)
assert passive.pair==("passive_intrinsic",None)
assert dict(passive.units)=={"capacitance":"pF","input_resistance":"MOhm","tau":"ms"}
assert m.MEASUREMENTS["time_constant"].passive_feature=="tau"
def refuse_api(name,fn):
    try:
        fn()
    except ValueError as e:
        return dict(check=name,error=str(e))
    raise AssertionError("unexpected acceptance "+name)
api=[]
api.append(refuse_api("threshold_as_passive_feature",lambda:cond.Channel("passive",("threshold",),1000,sampling_rate_hz=10000)))
api.append(refuse_api("fi_as_passive_feature",lambda:cond.Channel("passive",("fi_curve",),1000,sampling_rate_hz=10000)))
manifest=fn.build_default_manifest()
# Constructor only. No run methods, no neural backend, no simulation.
api.append(refuse_api("review_as_profile",lambda:fn.FullNetworkRunner(manifest,disease_profiles={"SCA_unspecified":approved})))
api.append(refuse_api("receipt_as_profile",lambda:fn.FullNetworkRunner(manifest,disease_profiles={"SCA_unspecified":approved.receipt()})))
assert fn.FullNetworkRunner(manifest)._profile is None
doc(OUT/"rejected_api.json",api)
# Independent metadata-only reconciliation. Only performed AFTER the production calls.
def reconcile(tag):
    slug=OUT/tag
    intake=json.loads((slug/"intake.json").read_bytes())
    top=(slug/intake["source_locator"]).read_bytes()
    inv=json.loads(top)
    listed={r["sample_id"]:r for r in inv.get("rows",[])}
    with (slug/"samples.csv").open(encoding="utf-8") as f:
        table={s["sample_id"]:s for s in csv.DictReader(f)}
    unique={x["sample_id"] for x in intake["input_measurements"]}
    different={}
    for s in sorted(unique):
        if s not in listed:
            different[s]=["not in declared inventory"]
        else:
            x=[k for k in SAMPLES if listed[s][k]!=table[s][k]]
            if x:
                different[s]=x
    origins={sha(p.read_bytes()):json.loads(p.read_bytes()) for p in SRC.glob("*.export.json")}
    before=[]
    for s in sorted(unique):
        payload=origins[table[s]["source_sha256"]]
        declaration=payload["declaration"]
        for attr in ("animal_id","component","unit_id","sample_id"):
            if declaration[attr]!=table[s][attr]:
                before.append([s,attr,table[s][attr],declaration[attr]])
        if declaration["modality"]=="spike_threshold" and "no active" in payload["protocol"]:
            before.append([s,"active_firing_declared",False,payload["protocol"]])
    return dict(case=tag,top_digest_matches_locator=sha(top)==intake["source_sha256"],inventory_disagreements=different,
                inconsistencies_in_export_metadata=before)
reviews=[reconcile(tag) for tag in ("complete","cross_owner_same_component","cross_current_payloads",
   "same_source_new_unit","wrong_top_digest","unrelated_top_record","threshold_no_active_method")]
assert not reviews[0]["inventory_disagreements"] and not reviews[0]["inconsistencies_in_export_metadata"]
assert all((not x["top_digest_matches_locator"] or x["inventory_disagreements"] or x["inconsistencies_in_export_metadata"]) for x in reviews[1:])
x=reconcile("cross_prep_two_nominally_valid_protocols")
assert x["top_digest_matches_locator"] and not x["inventory_disagreements"] and not x["inconsistencies_in_export_metadata"]
x.update(dossier_prep=cross_d["preparation"],roster_prep=independent_policy.preparation)
reviews.append(x)
doc(OUT/"source_reconciliation.json",reviews)
doc(OUT/"all_checks.json",out)
doc(OUT/"failures_preserved.json",[r for r in out if r["observed"]!="accepted"])
totals={kind:sum(r["kind"]==kind for r in out) for kind in ("positive","negative","boundary")}
summary=dict(commit="95470755ace4da969eff6d593588e892b03bad81",source="synthetic metadata only",
             checks=totals,unexpected=[r["case"] for r in out if not r["as_expected"]],
             main_receipt=approved.receipt(),registry_sha256=reg.sha256,
             passive_feature_units=dict(passive.units),pending_template=template["status"],
             rejected_api=len(api),negative_rejected=sum(r["kind"]=="negative" and r["observed"]!="accepted" for r in out),
             boundary_accepted=[r["case"] for r in out if r["kind"]=="boundary" and r["observed"]=="accepted"],
             same_registry_roster_failure=[r["case"] for r in out if r["observed"]=="validate_roster"],
             source_payloads_opened_by_production=sum(r["metadata_source_opens"] for r in out),
             network_runs=0,biological_validation=False)
doc(OUT/"summary.json",summary)
print(json.dumps(summary,indent=2,ensure_ascii=False))
assert not summary["unexpected"]
