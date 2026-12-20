from pathlib import Path
import json, csv, hashlib
p=Path(__file__).parent/'probe'
path=p/'s20261219.json'
f=json.loads(path.read_text())
r=f['direct']
r['seed']=7
r['tus_route']='off_focus'
r['biological_validation']=True
r['exposure_delivery']['exposure'].update(duty_cycle=0.1,carrier_frequency_khz=1,stop_ms=2499)
r['exposure_delivery']['pressure_calibrated']=True
r['exposure_delivery']['integrated_peak_sum_nS_per_cell']=0.0
r['exposure_delivery']['first_arrival_tick']=2
path.write_text(json.dumps(f))
path=p/'checks.json'
f=json.loads(path.read_text()); f['passed']=False; f['failures']=['synthetic regression']; path.write_text(json.dumps(f))
for name in ['pairs','populations']:
 path=p/(name+'.csv')
 rows=list(csv.DictReader(path.open()))
 rows[0]['stop']='2999'
 if name=='pairs':
  rows[0].update(same_drive=1,same_terminal=1)
 else: rows[0].update(route='off_focus',target='IO_L',cv2=99,n_cv2=0)
 with path.open('w') as fp:
  writer=csv.DictWriter(fp,fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
path=p/'sha256.json'
f=json.loads(path.read_text())
for name in f: f[name].update(sha256=hashlib.sha256((p/name).read_bytes()).hexdigest(),bytes=(p/name).stat().st_size)
path.write_text(json.dumps(f))
