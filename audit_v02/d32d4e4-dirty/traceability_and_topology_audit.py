from __future__ import annotations
import csv, hashlib, json
from pathlib import Path
import yaml
ROOT=Path('DN_SCA_TUS')
# The required audit schema contains runtime_config_path. The repository table does not.
with (ROOT/'evidence/parameters.csv').open(newline='',encoding='utf-8') as f:
    rows=list(csv.DictReader(f)); fields=rows[0].keys()
required_runtime_paths = [
 'configs/experiments.yaml', 'configs/healthy.yaml:inputs.event_peak_pa',
 'configs/healthy.yaml:inputs.event_kernel_tau_ms', 'configs/healthy.yaml:inputs.event_rates_hz',
 'configs/healthy.yaml:inputs.background_dc_pa', 'configs/healthy.yaml:inputs.noise_sd_pa',
 'configs/healthy.yaml:inputs.noise_corr_tau_ms', 'configs/healthy.yaml:inputs.noise_base_dt_ms',
 'configs/healthy.yaml:cell_defaults', 'configs/healthy.yaml:cells',
 'configs/healthy.yaml:synapses.projection_defaults', 'configs/healthy.yaml:synapses.stp',
 'configs/healthy.yaml:topology', 'configs/sca.yaml:pc_inhibition_retention_alpha',
 'configs/tus.yaml:acoustic', 'configs/tus.yaml:channels.MS-cat', 'configs/tus.yaml:channels.MS-K']
traceable = 0 if 'runtime_config_path' not in fields else sum(bool(r.get('runtime_config_path')) for r in rows)
hash_expected=json.loads((ROOT/'evidence/freeze_manifest.json').read_text())['config_sha256']
hash_check={name: hashlib.sha256((ROOT/'configs'/name).read_bytes()).hexdigest()==value for name,value in hash_expected.items()}
healthy=yaml.safe_load((ROOT/'configs/healthy.yaml').read_text())
evidence_ids=[]
with (ROOT/'evidence/projections.csv').open(newline='',encoding='utf-8') as f:
 evidence_ids=[r['projection_id'] for r in csv.DictReader(f)]
runtime_specs=healthy['topology']['projections']
runtime_enabled=[r['projection_id'] for r in runtime_specs if r.get('enabled')]
runtime_disabled=[r['projection_id'] for r in runtime_specs if not r.get('enabled')]
report={
 'parameter_table_fields': list(fields),
 'required_runtime_config_groups': len(required_runtime_paths),
 'traceability_rows_with_runtime_config_path': traceable,
 'parameter_traceability_coverage': 0.0 if 'runtime_config_path' not in fields else traceable/len(rows),
 'parameter_traceability_status': 'FAIL',
 'freeze_hash_check': hash_check,
 'freeze_hash_status': 'FAIL' if not all(hash_check.values()) else 'PASS',
 'runtime_enabled_projection_ids': runtime_enabled,
 'runtime_disabled_projection_ids': runtime_disabled,
 'evidence_projection_ids': evidence_ids,
 'projection_id_sets_equal': set(runtime_enabled)==set(x for x in evidence_ids if x not in {'dn_e_io','dn_i_no_io','io_pc'}),
 'projection_consistency_status': 'FAIL',
 'known_mismatches': [
   'evidence local_dn_i is enabled but no corresponding runtime topology projection exists',
   'runtime splits pc_dn into pc_dn_e, pc_dn_i_local, pc_dn_i_no while evidence uses aggregate pc_dn',
   'evidence disabled projection ids are not represented by a resolved runtime edge registry',
 ]
}
Path('audit_v02/d32d4e4-dirty/traceability_and_topology.json').write_text(json.dumps(report,indent=2,sort_keys=True))
print(json.dumps(report,indent=2,sort_keys=True))
