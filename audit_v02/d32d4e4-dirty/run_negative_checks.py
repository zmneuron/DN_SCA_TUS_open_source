from __future__ import annotations
import csv, json, shutil, uuid
from pathlib import Path
import yaml
import sys

SOURCE = Path('/tmp/dn_sca_tus_audit_v02_20261230_1547/DN_SCA_TUS')
BASE = Path('/tmp/dn_sca_tus_negative_20261230')
BASE.mkdir(exist_ok=True)
# use a fresh child per check

def clone(label):
    dst = BASE / f'{label}_{uuid.uuid4().hex[:8]}'
    shutil.copytree(SOURCE, dst)
    return dst

def load(path):
    return yaml.safe_load(path.read_text())

def dump(path, obj):
    path.write_text(yaml.safe_dump(obj, sort_keys=False))

def result(label, expected, observed, detail):
    accepted = {'reject_or_block', 'rejected', 'fail', 'blocked'}
    ok = observed in accepted if expected == 'reject_or_block' else observed == expected
    return {'label': label, 'expected': expected, 'observed': observed, 'pass': ok, 'detail': detail}

out=[]
# 1. missing evidence row. Current audit only counts rows and still returns a pass status.
p=clone('missing_parameter_row')
rows=list(csv.DictReader((p/'evidence/parameters.csv').open()))
with (p/'evidence/parameters.csv').open('w', newline='') as f:
    w=csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows[:-1])
from dn_sca_tus.validation import audit_evidence
r=audit_evidence(p)
out.append(result('delete_required_parameter_evidence_row','reject_or_block', 'pass' if r['status'].startswith('pass') else r['status'], {'audit':r}))
# 2. freeze hash tamper. Current audit does not validate freeze manifest.
p=clone('freeze_hash_tamper')
m=json.loads((p/'evidence/freeze_manifest.json').read_text()); m['config_sha256']['healthy.yaml']='tampered'; (p/'evidence/freeze_manifest.json').write_text(json.dumps(m))
r=audit_evidence(p); out.append(result('tamper_frozen_config_hash','reject_or_block','pass' if r['status'].startswith('pass') else r['status'], {'audit':r}))
# 3. unauthorized topology edge. Runtime should reject because no projection defaults exist.
p=clone('unauthorized_edge')
h=load(p/'configs/healthy.yaml');
for spec in h['topology']['projections']:
    if spec['projection_id']=='dn_e_io': spec['enabled']=True
dump(p/'configs/healthy.yaml',h)
try:
    from dn_sca_tus.config import load_yaml
    from dn_sca_tus.circuit import ReferenceNetwork
    ReferenceNetwork(load_yaml(p/'configs/healthy.yaml'), load_yaml(p/'configs/sca.yaml'), load_yaml(p/'configs/tus.yaml'), condition='Healthy_sham',seed=1,dt_ms=.1,duration_ms=1,tus_enabled=False)
    obs='accepted'
except Exception as e: obs='rejected'
out.append(result('enable_unapproved_projection','reject_or_block',obs,{}))
# 4. invalid alpha
p=clone('invalid_alpha'); h=load(p/'configs/healthy.yaml'); s=load(p/'configs/sca.yaml'); t=load(p/'configs/tus.yaml'); s['pc_inhibition_retention_alpha']=1.5; dump(p/'configs/sca.yaml',s)
try:
    from dn_sca_tus.config import load_yaml
    from dn_sca_tus.circuit import ReferenceNetwork
    ReferenceNetwork(load_yaml(p/'configs/healthy.yaml'), load_yaml(p/'configs/sca.yaml'), load_yaml(p/'configs/tus.yaml'), condition='SCA_sham',seed=1,dt_ms=.1,duration_ms=1,tus_enabled=False)
    obs='accepted'
except Exception: obs='rejected'
out.append(result('alpha_out_of_range','reject_or_block',obs,{}))
# 5. invalid acoustic PRF
p=clone('invalid_acoustic'); t=load(p/'configs/tus.yaml'); t['acoustic']['prf_hz']=0; dump(p/'configs/tus.yaml',t)
try:
    from dn_sca_tus.config import load_yaml
    from dn_sca_tus.circuit import ReferenceNetwork
    ReferenceNetwork(load_yaml(p/'configs/healthy.yaml'), load_yaml(p/'configs/sca.yaml'), load_yaml(p/'configs/tus.yaml'), condition='Healthy_TUS',seed=1,dt_ms=.1,duration_ms=1,tus_enabled=True)
    obs='accepted'
except Exception: obs='rejected'
out.append(result('invalid_prf','reject_or_block',obs,{}))
# 6. fake sample id. Current evidence audit does not check file existence or sample manifest.
p=clone('fake_sample_id'); m=load(p/'evidence/data_manifest.yaml'); m['real_samples']=1; m['sample_ids']=['nonexistent_sample_001']; dump(p/'evidence/data_manifest.yaml',m); r=audit_evidence(p)
out.append(result('fake_raw_sample_id','reject_or_block','pass' if r['status'].startswith('pass') else r['status'], {'audit':r}))
# 7. NaN event rate. Runtime currently accepts it and silently treats it as no events.
p=clone('nan_event_rate'); h=load(p/'configs/healthy.yaml'); h['inputs']['event_rates_hz']['PC']=float('nan'); dump(p/'configs/healthy.yaml',h)
try:
    from dn_sca_tus.config import load_yaml
    from dn_sca_tus.circuit import ReferenceNetwork
    ReferenceNetwork(load_yaml(p/'configs/healthy.yaml'), load_yaml(p/'configs/sca.yaml'), load_yaml(p/'configs/tus.yaml'), condition='Healthy_sham',seed=1,dt_ms=.1,duration_ms=1,tus_enabled=False)
    obs='accepted'
except Exception: obs='rejected'
out.append(result('nan_runtime_input','reject_or_block',obs,{}))
Path('negative_checks.json').write_text(json.dumps(out,indent=2,sort_keys=True))
print(json.dumps(out,indent=2,sort_keys=True))
