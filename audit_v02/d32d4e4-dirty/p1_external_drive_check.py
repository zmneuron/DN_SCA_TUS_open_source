from __future__ import annotations
import json, sys
from pathlib import Path
ROOT=Path('/tmp/dn_sca_tus_audit_v02_20261230_1547/DN_SCA_TUS').resolve()
sys.path.insert(0,str(ROOT/'src'))
from dn_sca_tus.config import load_yaml
h=load_yaml(ROOT/'configs/healthy.yaml')
rows={}
for name,spec in h['cells'].items():
    merged=dict(h['cell_defaults']); merged.update(spec)
    rin=float(merged['rin_mohm']); el=float(merged['e_leak_mv']); th=float(merged['threshold_mv'])
    gl=1000.0/rin
    irh=gl*(th-el)
    dc=float(h['inputs']['background_dc_pa'][name])
    rows[name]={'gL_nS':gl,'rheobase_proxy_pa':irh,'background_dc_pa':dc,'dc_minus_rheobase_pa':dc-irh,'dc_above_proxy':dc>irh}
out=Path(__file__).with_name('p1_external_drive_check.json')
out.write_text(json.dumps(rows,indent=2,sort_keys=True),encoding='utf-8')
print(json.dumps({'output':str(out),'all_above':all(v['dc_above_proxy'] for v in rows.values()),'rows':rows},indent=2))
