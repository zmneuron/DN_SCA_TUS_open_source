from pathlib import Path as P
import h5py,numpy as np,csv,hashlib,json
SNAP=P('../../snapshot')
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for block in iter(lambda:f.read(4194304),b''):h.update(block)
 return h.hexdigest()
def read(p):return json.loads(P(p).read_text())
def write(p,x):
 with open(p,'w') as f:
  w=csv.DictWriter(f,list(x[0]));w.writeheader();w.writerows(x)
def main():
 out=[]; P('events').mkdir(exist_ok=True)
 bind=[('sca','normal','normal'),('sca','sca','sca'),('hypothesis','mainline_normal','mainline.normal'),('hypothesis','research_sca_state_regularized_ataxia_v1','research.sca_state_regularized_ataxia_v1'),('hypothesis','research_sca_state_pause_prone_sca1_v1','research.sca_state_pause_prone_sca1_v1')]
 for batch,folder,cond in bind:
  sources=read('sca_state_open_data_audit.json' if batch=='sca' else 'state_hypothesis_audit.json')['source_hashes']
  files=sorted((SNAP/batch/folder).glob('*/data/repeats/*.h5'));assert len(files)==5
  for k,f in enumerate(files,1):
   relative=str(f.relative_to(SNAP/batch));target,=[v for p,v in sources.items() if p.endswith(relative)]
   key=f'{batch}_{folder}_{k}'
   root=f.parents[2]; wp=read(root/'worker_result.json')['results'][k-1]
   with h5py.File(root/'data/input_scaffold.hdf5','r') as base:
    n=sum(len(q['position']) for q in base['placement/dn_excitatory_glutamatergic'].values())
   with h5py.File(f,'r') as h:
    md=h['metadata'].attrs
    assert md['duration_ms']==1500 and md['run_index']==k and str(md['run_id']).endswith(f'run{k:03d}') and wp['output_h5'].endswith(relative)
    assert wp['seed_nest']==md['seed_nest'] and wp['seed_python']==md['seed_python'] and wp['run_index']==k
    name,=[z for z in h['recorders'] if 'dn_excitatory_glutamatergic' in z.lower() and 'spike_recorder' in z.lower()]
    q=h['recorders'][name]; s=q['senders'][:]; t=q['times'][:]
    assert len(s)==len(t) and np.isfinite(t).all()
    np.savez_compressed('events/'+key+'.npz',senders=s,times=t)
    order=np.lexsort((t,s))
    canon=hashlib.sha256(np.array(s[order],dtype='<i8').tobytes()+np.array(t[order],dtype='<f8').tobytes()).hexdigest()
    record=dict(batch=batch,condition=cond,k=k,key=key,file=relative,seed_python=md['seed_python'],seed_nest=md['seed_nest'],run_id=md['run_id'],spikes=len(s),ids=len(np.unique(s)),scaffold_n=n,window_ids=len(np.unique(s[(t>=200)&(t<1500)])),min_gid=s.min(),max_gid=s.max(),canonical_events=canon)
   record['sha256']=sha(f)
   record['hash_ok']=record['sha256']==target
   assert record['hash_ok']
   out.append(record);write('sources.csv',out)
   print(key,record['spikes'],record['ids'],record['window_ids'],record['canonical_events'][:10],flush=True)
 print('done',len(out))
if __name__=='__main__':main()
