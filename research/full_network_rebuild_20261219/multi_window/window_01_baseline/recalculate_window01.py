#!/usr/bin/env python3
"""Independent event-file recalculation for the window-one smoke."""
import json, math
from hashlib import sha256
from pathlib import Path
import numpy as np
OUT=Path(__file__).resolve().parent
POP=('MF_L','Granule_L','Golgi_L','Basket_L','Stellate_L','PC_L','Lat_E_L','Lat_I_local_L','Lat_I_NO_L','IO_L','IPN_L','RF_BS','VL_R','TRN_R','CFA_L23E_R','CFA_L5ET_R','CFA_L6CT_R','CFA_I_R','SpIN','MN','Ia','Skin')
counts=[100,1000,50,36,36,360,225,37,112,112,12,16,64,16,64,32,32,32,64,128,32,16]
starts=np.r_[0,np.cumsum(counts)]
def sha(p):
 h=sha256(); h.update(Path(p).read_bytes()); return h.hexdigest()
def train_metrics(ts, gids, gid):
 t=np.sort(ts[gids==gid]); n=len(t); rate=n/(max(float(ts.max()) if len(ts) else 200.,200.)/1000.)
 if n<3:return {'spike_count':n,'rate_hz':rate,'isi_cv':None,'cv2':None,'long_pause_fraction':None}
 isi=np.diff(t); cv=float(np.std(isi,ddof=1)/np.mean(isi)) if len(isi)>1 else None
 cv2=float(np.mean(2*np.abs(np.diff(isi))/(isi[1:]+isi[:-1]))) if len(isi)>2 else None
 return {'spike_count':n,'rate_hz':rate,'isi_cv':cv,'cv2':cv2,'long_pause_fraction':float(np.mean(isi>=100.))}
def main():
 q=json.load(open(OUT/'physiology_readout_receipt.json')); rows=[]; diffs=[]
 for p in sorted(OUT.glob('*.events.npz')):
  rid=p.stem.replace('.events','');
  with np.load(p) as z: ts=z['spike_times'].astype(float); gids=z['spike_ids'].astype(int)
  rec=next(x for x in q['runs'] if x.get('raw_events_path')==p.name)
  expected=rec['population_spike_counts']; calc={}; max_abs=0.
  for name,a,b in zip(POP,starts[:-1],starts[1:]):
   mask=(gids>=a)&(gids<b); calc[name]=int(mask.sum()); max_abs=max(max_abs,abs(calc[name]-int(expected[name])))
  rows.append({'run':rid,'events_sha256':sha(p),'n_events':int(len(ts)),'counts':calc,'max_count_difference':int(max_abs)})
  if max_abs: diffs.append(rid)
 # Second independent population rate check uses event count / declared 200 ms.
 for row in rows: row['lat_e_rate_hz']=row['counts']['Lat_E_L']/0.2
 out={'schema':'window01-independent-recalculation/1','source_receipt':'physiology_readout_receipt.json',
      'files_checked':len(rows),'rows':rows,'all_population_counts_match':not diffs,
      'mismatched_runs':diffs,'biological_validation':False,
      'note':'recalculation uses only saved event npz and fixed manifest roster; it does not create animal samples'}
 (OUT/'independent_recalculation.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'files_checked':len(rows),'all_population_counts_match':not diffs}))
if __name__=='__main__':main()
