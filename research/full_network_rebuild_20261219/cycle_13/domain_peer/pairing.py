"""Independent canonical source inventory and blinded declaration checks. Synthetic descriptions only."""
import json,csv,hashlib,sys
from pathlib import Path
from copy import deepcopy
from dataclasses import asdict, replace
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"tree/src"))
import dn_sca_tus.full_network as api
from dn_sca_tus.full_network import measurements as m
from dn_sca_tus.full_network.file_access import SourceHandoff
assert Path(api.__file__).resolve().is_relative_to(ROOT/"tree/src")
job=sys.argv[1]
assert Path(job).name==job
OUT=ROOT/job/"pair"
OUT.mkdir()
SOURCES=OUT/"synthetic_descriptions"
SOURCES.mkdir()
def encode(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):
    return hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()
def save(path,x):
    path.write_bytes(x if isinstance(x,bytes) else encode(x))
def csvfile(path,header,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=header);writer.writeheader();writer.writerows(rows)
def person(a,split,condition="D_sham"):
    return dict(animal_id=a,litter_id="fam-"+a,split=split,condition=condition,batch_id="synthetic-lab",
                aliases_json=json.dumps(["alias-"+a]),evidence_label="synthetic")
people=[person("TRAIN","train"),person("TRAIN2","train"),person("TEST1","held_out"),
        person("TEST2","final_confirmatory"),person("H","held_out","H_sham")]
def sample(s,a,unit,mod,component="",status="confirmed",prep="terminal_slice"):
    values=dict(sample_id=s,animal_id=a,unit_id=unit,modality=mod,component=component,preparation=prep,
                identity_status=status,evidence_label="synthetic")
    raw=encode(dict(schema="fictional-header-only",**values,nucleus="Lat",side="left",cell="glutamatergic",measurements=None))
    export=encode(dict(schema="fictional-export-header",**values,original_sha256=digest(raw),measurements=None))
    save(SOURCES/(s+".header.json"),raw); save(SOURCES/(s+".description.json"),export)
    return dict(**values,original_sha256=digest(raw),source_sha256=digest(export))
training=[
    sample("passive","TRAIN","unit1","passive_intrinsic"),
    sample("threshold","TRAIN","unit1","spike_threshold"),
    sample("curve","TRAIN","unit1","fi_response"),
    sample("exc","TRAIN","unit2","synaptic_current","EPSC"),
    sample("inh","TRAIN","unit2","synaptic_current","IPSC")]
base_rows=training+[
    sample("extra","TRAIN2","unit3","spike_threshold"),
    sample("eval1","TEST1","unitA","spontaneous"),
    sample("eval2","TEST2","unitB","spontaneous",status="failed"),
    sample("eval3","TEST2","unitC","spontaneous",status="unconfirmed"),
    sample("outside","H","unitZ","spontaneous")]
target=m.SpikePolicy("terminal_slice","Lat","left","glutamatergic","cell_attached",32,36,0,1000,
                     digest("mock detector"),20000)
metrics=[("passive","capacitance","pF","C_pF"),("passive","time_constant","ms","effective_tau"),
         ("passive","input_resistance","MOhm","effective_resistance"),("threshold","threshold","mV","Vth_mV"),
         ("curve","fi_curve","pA_Hz","intrinsic_response"),("exc","epsc","pA","excitatory_waveform"),
         ("inh","ipsc","pA","inhibitory_waveform")]
def subject(a):
    return dict(animal_id=a,age=None,age_unit=None,disease_stage=None)
def registration(base,rows):
    base.mkdir()
    csvfile(base/"animals.csv",m.ANIMAL_HEADER,people)
    csvfile(base/"samples.csv",m.SAMPLE_HEADER,rows)
    return m.load_registry(base/"animals.csv",base/"samples.csv",evidence_label="synthetic")
def make_draft(reg,columns=metrics):
    measured=[]
    for sid,name,units,constraint in columns:
        src=reg.resolve(sid)
        measured.append(dict(animal_id=src.animal_id,sample_id=sid,source_sha256=src.source_sha256,
                             measurement=name,unit=units,constraint=constraint))
    return dict(schema="lcn-subtype-intake/1",evidence_label="synthetic",registry_sha256=reg.sha256,
        source_locator="mock-custodian-catalog/alpha",source_sha256=None,species="Mus musculus",subtype=None,
        model_line="mock-line",genotype="mock-genotype",genetic_background="mock-background",genotype_method="mock-check",
        preparation="terminal_slice",nucleus="Lat",laterality="left",cell_class="glutamatergic",identity_method="mock-marker",
        training_subjects=[subject("TRAIN")],input_measurements=measured,holdout_animal_ids=["TEST1","TEST2"])
def manual_inventory(reg,row,policy):
    # A separate construction from the registered sample table, without using the production helper.
    ids=sorted({item["sample_id"] for item in row["input_measurements"]})
    source=[]
    for sid in ids:
        record=next(x for x in reg.samples if x.sample_id==sid)
        owner=next(x for x in reg.cohort.animals if x.animal_id==record.animal_id)
        source.append(dict(**asdict(record),split=owner.split,condition=owner.condition))
    declaration=deepcopy(row)
    declaration.pop("source_sha256")
    held={a.animal_id:a.split for a in reg.cohort.animals if a.condition=="D_sham" and a.split in ("held_out","final_confirmatory")}
    return encode(dict(schema="lcn-subtype-source-inventory/1",declaration=declaration,
                       training_sources=source,policy_sha256=digest(encode(asdict(policy))),holdout_splits=held))
audited=False
opens=[]
def audit(ev,args):
    if audited and ev=="open" and isinstance(args[0],str) and args[0].startswith(str(OUT)):
        opens.append(args[0])
sys.addaudithook(audit)
log=[]
def run(title,func,want="pass"):
    global audited
    opens.clear(); audited=True
    try:
        data=func(); reason=None
    except ValueError as err:
        data=None; reason=str(err)
    finally:
        audited=False
    record=dict(case=title,expected=want,error=reason,file_opens=len(opens))
    if isinstance(data,dict):
        record["receipt"]=data
        assert not any(data[k] for k in ("selection_eligible","model_fit_verified","independent_origin_verified",
                "original_payloads_verified","recording_method_verified","automatic_activation","measurement_values_verified",
                "holdout_outcomes_read","animal_effect_estimated","biological_validation"))
        assert data["source_inventory_matched"] and data["spike_policy_matched"] and data["holdout_animals_estimable"] is None
    assert not opens
    log.append(record)
    assert (reason is None)==(want=="pass"),(title,reason)
    return data
def make(reg,row,p):
    return api.subtype_inventory_bytes(encode(row),registry=reg,policy=p)
def check(reg,d,p,body,pin=None):
    return api.check_subtype_pair(d if isinstance(d,bytes) else encode(d),registry=reg,policy=p,
              handoff=SourceHandoff(body,digest(body) if pin is None else pin))
base=OUT/"baseline"
reg=registration(base,base_rows)
draft=make_draft(reg)
body=manual_inventory(reg,draft,target)
assert run("synthetic_inventory_matches_independent_reconstruction",lambda:make(reg,draft,target))==body
pin=digest(body)
save(base/"inventory.json",body);save(base/"retained.sha256",pin.encode());save(base/"policy.json",asdict(target))
d={**draft,"source_sha256":pin}
save(base/"declaration.json",d)
pair=run("fully_matched",lambda:check(reg,d,target,body,pin))
assert [pair[k] for k in ("measurement_rows","training_samples","training_units","training_subjects",
        "holdout_ids","registered_holdout_records","holdout_records_without_confirmed_identity")]==[7,5,2,1,2,3,2]
assert b"eval1" not in body and b"spike_times_ms_json" not in body and b"parameters_sha256" not in body
declaration_only=api.load_subtype_intake(base/"declaration.json",registry=reg).receipt()
assert not declaration_only["source_inventory_matched"] and not declaration_only["spike_policy_matched"]
save(base/"plain_receipt.json",declaration_only)
# The original retained bytes and digest remain unchanged throughout all conflict checks.
def reject_change(tag,*,rows=None,updates=None,policy=target,columns=metrics):
    folder=OUT/tag
    registry=registration(folder,base_rows if rows is None else rows)
    row=make_draft(registry,columns);row.update(updates or {})
    current={**row,"source_sha256":pin}
    save(folder/"declaration.json",current);save(folder/"policy.json",asdict(policy))
    run(tag,lambda:check(registry,current,policy,body,pin),"reject")
    return registry,row
def update(sid,**fields):
    return [dict(s,**fields) if s["sample_id"]==sid else s for s in base_rows]
def swap(a,b,*keys):
    by={s["sample_id"]:s for s in base_rows}
    mapping={a:b,b:a}
    return [dict(s,**{k:by[mapping[s["sample_id"]]][k] for k in keys}) if s["sample_id"] in mapping else s for s in base_rows]
newreg,newdraft=reject_change("unit_renamed",rows=update("curve",unit_id="unit-expanded"))
reject_change("unit_merged",rows=update("exc",unit_id="unit1"))
reject_change("original_swap",rows=swap("inh","exc","original_sha256"))
reject_change("export_swap",rows=swap("inh","exc","source_sha256"))
reject_change("component_change",rows=swap("inh","exc","component"),columns=[*metrics[:5],
              ("inh","epsc","pA","excitatory_waveform"),("exc","ipsc","pA","inhibitory_waveform")])
reject_change("animal_ownership_swap",rows=swap("threshold","extra","animal_id"),
              updates={"training_subjects":[subject("TRAIN"),subject("TRAIN2")]})
reject_change("side_and_policy_changed",updates={"laterality":"right"},policy=replace(target,laterality="right"))
reject_change("protocol_changed",policy=replace(target,detector_sha256=digest("another detector")))
reject_change("locator_changed",updates={"source_locator":"mock-custodian-catalog/beta"})
reject_change("omitted_measurement",columns=metrics[:-1])
reject_change("unexpected_measurement",columns=[*metrics,("extra","threshold","mV","Vth_mV")],updates={"training_subjects":[subject("TRAIN"),subject("TRAIN2")]})
reject_change("unrepresented_extra_training_subject",updates={"training_subjects":[subject("TRAIN"),subject("TRAIN2")]})
reject_change("forgot_failed_D_sham",updates={"holdout_animal_ids":["TEST1"]})
reject_change("forgot_first_D_sham",updates={"holdout_animal_ids":["TEST2"]})
reject_change("other_condition_as_D_sham",updates={"holdout_animal_ids":["TEST1","TEST2","H"]})
reject_change("duplicate_alias",updates={"holdout_animal_ids":["TEST1","TEST2","alias-TEST1"]})
reject_change("spontaneous_record_missing",rows=[s for s in base_rows if s["sample_id"] not in ("eval2","eval3")])
for tag,field,x in [("bilateral","laterality","bilateral"),("other_side","laterality","right"),("absent_side","laterality",None),
                    ("different_nucleus","nucleus","Med"),("different_class","cell_class","gabaergic")]:
    reject_change(tag,updates={field:x})
    run("draft_"+tag,lambda:make(reg,{**draft,field:x},target),"reject")
# All declared training materials use terminal slice. Change holdout policy and every holdout record together.
changed=[dict(s,preparation="in_vivo") if s["modality"]=="spontaneous" else s for s in base_rows]
vp=replace(target,preparation="in_vivo",recording_mode="extracellular")
vr,vd=reject_change("different_preparation",rows=changed,policy=vp)
run("draft_different_preparation",lambda:make(vr,vd,vp),"reject")
for name,values in [("draft_missing_final",dict(holdout_animal_ids=["TEST1"])),("draft_unrepresented",dict(training_subjects=[subject("TRAIN"),subject("TRAIN2")])),
                    ("draft_nonempty_digest",dict(source_sha256=pin))]:
    run(name,lambda:make(reg,{**draft,**values},target),"reject")
run("wrong_retained_digest",lambda:check(reg,d,target,body,digest("x")),"reject")
run("wrong_declared_digest",lambda:check(reg,{**d,"source_sha256":digest("y")},target,body,pin),"reject")
run("duplicate_declaration_key",lambda:check(reg,b'{"laterality":"left",'+encode(d)[1:],target,body,pin),"reject")
for title,modified in (("duplicate_inventory_key",b'{"schema":"lcn-subtype-source-inventory/1",'+body[1:]),
                       ("noncanonical_inventory",body+b"\n"),("extra_inventory_field",encode({**json.loads(body),"dummy":[] } ))):
    run(title,lambda:check(reg,{**d,"source_sha256":digest(modified)},target,modified),"reject")
run("path_instead_of_bytes",lambda:check(reg,d,target,base/"inventory.json",pin),"reject")
# Consistent false statements may match when the submitter supplies a new inventory and a new pin.
def reissue(tag,reg,row,p):
    alt=make(reg,row,p)
    assert alt==manual_inventory(reg,row,p) and alt!=body
    temp=OUT/tag;temp.mkdir()
    d={**row,"source_sha256":digest(alt)}
    save(temp/"replacement_inventory.json",alt);save(temp/"declaration.json",d);save(temp/"policy.json",asdict(p))
    run(tag+"_old_pin",lambda:check(reg,d,p,alt,pin),"reject")
    return run(tag+"_new_pin",lambda:check(reg,d,p,alt))
artificial=reissue("consistent_wrong_unit",newreg,newdraft,target)
assert artificial["training_units"]==3 and json.loads((SOURCES/"curve.header.json").read_bytes())["unit_id"]=="unit1"
wrongside=reissue("consistent_wrong_side",reg,{**draft,"laterality":"right"},replace(target,laterality="right"))
assert json.loads((SOURCES/"threshold.header.json").read_bytes())["side"]=="left"
assert pin==digest((base/"inventory.json").read_bytes())
empty={k:None for k in draft}
empty.update(schema="lcn-subtype-intake/1",evidence_label="pending",training_subjects=[],holdout_animal_ids=[],input_measurements=[])
save(OUT/"empty.json",empty)
blank=api.load_subtype_intake(OUT/"empty.json").receipt()
assert blank["status"]=="pending_metadata" and not blank["source_inventory_matched"] and not blank["automatic_activation"]
save(OUT/"empty_receipt.json",blank)
run("empty_draft_not_certified",lambda:make(reg,empty,target),"reject")
save(OUT/"pair_checks.json",log)
save(OUT/"pair_failures.json",[r for r in log if r["error"]])
print("Pair checks",len(log),"rejects",sum(bool(r["error"]) for r in log))
