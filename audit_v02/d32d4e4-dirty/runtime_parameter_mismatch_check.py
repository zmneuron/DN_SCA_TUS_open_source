from __future__ import annotations
import csv,json
from pathlib import Path
root=Path('/tmp/dn_sca_tus_audit_v02_20261230_1547/DN_SCA_TUS').resolve()
with (root/'evidence/parameters.csv').open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
actual={
 'syn_pc_dn_weight':0.04,
 'syn_mf_dn_e_weight':0.03,
 'tus_pressure_amplitude':100000.0,
 'tus_prf':1000.0,
 'tus_pulse_width':0.5,
}
out=[]
for pid,aval in actual.items():
  matches=[r for r in rows if r['parameter_id']==pid]
  if not matches:
    out.append({'parameter_id':pid,'status':'MISSING_RUNTIME_LEDGER_ROW','runtime_value':aval}); continue
  row=matches[0]; raw=row['value_or_range'];
  try: ev=float(raw)
  except Exception: ev=raw
  out.append({'parameter_id':pid,'runtime_value':aval,'ledger_value':ev,'status':'MATCH' if ev==aval else 'MISMATCH','ledger_source':row.get('source_doi_or_accession'),'ledger_grade':row.get('evidence_grade')})
p=root/'../audit_v02/d32d4e4-dirty/runtime_parameter_mismatch_check.json'
p=Path('/root/work/DN_SCA_TUS_open_source/audit_v02/d32d4e4-dirty/runtime_parameter_mismatch_check.json')
p.write_text(json.dumps(out,indent=2,sort_keys=True),encoding='utf-8'); print(json.dumps(out,indent=2))
