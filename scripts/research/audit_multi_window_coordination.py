#!/usr/bin/env python3
"""Coordinator-side read-only audit of three isolated window handoffs."""
from __future__ import annotations
import argparse, hashlib, json, subprocess
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MW=ROOT/'research/full_network_rebuild_20261219/multi_window'
HAND=MW/'handoff'
MANIFEST=ROOT/'src/dn_sca_tus/full_network/manifest_v2.json'
REQUIRED={
 'window_01_baseline':['baseline_audit.md','baseline_parameter_matrix.md','architecture_probe_receipt.json','physiology_readout_receipt.json','golgi_reconstruction_plan.md','sha256.json'],
 'window_02_sca':['sca_subtype_review.md','competing_mechanism_matrix.md','mechanism_exchange_receipt.json','identifiability_counterexample.md','sca_parameter_evidence_matrix.md','sha256.json'],
 'window_03_tus':['tus_literature_evidence.md','bidirectional_transfer_matrix.md','route_identifiability_receipt.json','acoustic_calibration_requirements.md','sha256.json'],
}
HANDOFF={'window_01_baseline':'window_01_to_main.md','window_02_sca':'window_02_to_main.md','window_03_tus':'window_03_to_main.md'}

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def resolve_entry(window, key):
 p=Path(key)
 if p.is_absolute(): return p
 if key.startswith(('research/','src/','docs/','scripts/','tests/')):
  return ROOT/p
 return MW/window/p

def verify_window(window):
 d=MW/window; checks={}; errors=[]
 for rel in REQUIRED[window]:
  p=d/rel; checks[f'required:{rel}']=p.is_file()
  if not p.is_file(): errors.append(f'missing {p}')
 h=json.loads((d/'sha256.json').read_text())
 entries=h.get('files',{})
 for key,val in entries.items():
  if isinstance(val,dict): expected=val.get('sha256')
  else: expected=val
  p=resolve_entry(window,key)
  ok=p.is_file() and digest(p)==expected
  checks[f'hash:{key}']=ok
  if not ok: errors.append(f'hash mismatch {p}')
 hp=HANDOFF[window]
 p=HAND/hp
 checks['handoff_present']=p.is_file()
 if not p.is_file(): errors.append(f'missing {p}')
 checks['handoff_boundary']=False
 if p.is_file():
  txt=p.read_text()
  checks['handoff_boundary']=all(x in txt for x in ['SCA_unspecified','real_samples=0','animal_count=0','biological_validation=false'])
  if not checks['handoff_boundary']: errors.append(f'boundary missing {p}')
 return checks, errors

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--output',type=Path,default=MW/'coordination_audit_01'); args=ap.parse_args()
 out=args.output; out.mkdir(parents=True,exist_ok=True)
 msha=digest(MANIFEST)
 report={'schema':'multi-window-coordination-audit/1','generated_at_utc':datetime.now(timezone.utc).isoformat(),'worktree':str(ROOT),'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'manifest_sha256':msha,'windows':{},'global_boundary':{'disease_profile':'SCA_unspecified','real_samples':0,'animal_count':0,'biological_validation':False},'original_repo_read_only':True,'original_repo_path':'/root/work/DN_SCA_TUS_open_source'}
 all_ok=True
 for w in REQUIRED:
  checks,errors=verify_window(w); report['windows'][w]={'checks':checks,'errors':errors,'passed':not errors}; all_ok &= not errors
 # Key boundary/receipt checks
 for w,filename in [('window_01_baseline','architecture_probe_receipt.json'),('window_01_baseline','physiology_readout_receipt.json'),('window_02_sca','mechanism_exchange_receipt.json'),('window_03_tus','route_identifiability_receipt.json')]:
  d=json.loads((MW/w/filename).read_text())
  boundary={k:d.get(k) for k in ('disease_profile','disease_label','real_samples','animal_count','biological_validation') if k in d}
  report['windows'][w].setdefault('receipts',[]).append({'file':filename,'boundary':boundary})
 # Historical stale fraction mismatch is explicitly retained.
 frac=MW/'window_03_tus'/'fraction_consistency_audit'/'receipt.json'
 if frac.is_file():
  fd=json.loads(frac.read_text()); report['historical_fraction_mismatch']={'mismatch_count':sum(x.get('mismatch_count',0) for x in fd.get('historical_receipts',[])),'decision':fd.get('decision'),'current_smoke':fd.get('current_smoke')}
 report['passed']=all_ok
 (out/'receipt.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
 files=[p for p in out.rglob('*') if p.is_file() and p.name!='sha256.json']
 (out/'sha256.json').write_text(json.dumps({'schema':'multi-window-coordination-sha256/1','files':{str(p.relative_to(out)):digest(p) for p in sorted(files)}},indent=2,ensure_ascii=False)+'\n')
 print(json.dumps({'passed':all_ok,'manifest_sha256':msha,'output':str(out),'window_status':{k:v['passed'] for k,v in report['windows'].items()},'historical_fraction_mismatch':report.get('historical_fraction_mismatch')},ensure_ascii=False,indent=2))
 if not all_ok: raise SystemExit(1)
if __name__=='__main__': main()
