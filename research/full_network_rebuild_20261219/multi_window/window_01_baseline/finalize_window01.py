#!/usr/bin/env python3
import json, hashlib, subprocess, sys
from pathlib import Path
OUT=Path(__file__).resolve().parent
def sha(p):
 h=hashlib.sha256();
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def main():
 phys=json.load(open(OUT/'physiology_readout_receipt.json')); arch=json.load(open(OUT/'architecture_probe_receipt.json')); ind=json.load(open(OUT/'independent_recalculation.json'))
 neg={
  'schema':'window01-negative-results/1','global_boundary':{'disease_profile':'SCA_unspecified','real_samples':0,'animal_count':0,'biological_validation':False},
  'negative_results':[
   {'item':'Golgi_L_in_degree','value':0,'status':'blocked_missing_connection_parameters'},
   {'item':'Golgi_L_dynamic_spikes','value':0,'scope':'8 synthetic 200 ms H/D runs','interpretation':'engineering negative only'},
   {'item':'M3','status':'not_implemented_in_current_source','interpretation':'requested model was not invented'},
   {'item':'Lat_E_embedded_input_resistance','value':'negative probe','interpretation':'network state contaminated, not a patch value'},
   {'item':'Golgi_tau_fit','value':None,'interpretation':'undefined because no acceptable single-exponential subthreshold fit'},
   {'item':'EPSC_IPSC_biological_measurement','value':False,'interpretation':'port aggregation only, no measured waveform'},
  ],
  'failed_runs':phys['failed_runs'],'independent_recalculation':ind['all_population_counts_match']}
 (OUT/'negative_results.json').write_text(json.dumps(neg,ensure_ascii=False,indent=2)+'\n')
 (OUT/'failed_model_M3.json').write_text(json.dumps(phys['model_hierarchy']['M3'],ensure_ascii=False,indent=2)+'\n')
 # Recompute file hashes after all result generation. Exclude the checksum file itself.
 files=[]
 for p in sorted(OUT.iterdir()):
  if p.is_file() and p.name!='sha256.json': files.append({'path':p.name,'sha256':sha(p),'bytes':p.stat().st_size})
 root={'schema':'window01-sha256/1','generated_by':'finalize_window01.py','global_boundary':neg['global_boundary'],'files':files}
 (OUT/'sha256.json').write_text(json.dumps(root,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'files':len(files),'sha256':sha(OUT/'sha256.json')}))
if __name__=='__main__':main()
