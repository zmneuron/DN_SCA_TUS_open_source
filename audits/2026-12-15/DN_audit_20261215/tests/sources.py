"""Map each local audit input to its original file. Does not write to the repository."""
from pathlib import Path
from collections import Counter
from argparse import ArgumentParser
import hashlib,os,csv,sys
A=Path(__file__).resolve().parents[1]
P='healthy_mouse_closed_loop_precise/physiology_v2/adoption_round'
D=P+'/rigid_surface/release_swing/walking_unload/elapsed_release'
M={
    'spindle_length':D+'/spindle_length',
    'parent':D+'/results/batch',
    'parent49':D, 'loco':P+'/locoreach',
    'G2':'research/normal_physiology_v2',
    'ataxia':'research/open_data_v9_ataxia_cn_signatures',
    'sca':'results/sca_state_audit_v1',
    'hypothesis':'results/sca_state_hypothesis_v1',
    'tus':'results/open_data_dn_tus_hypothesis_v1/n10_paired',
    'tus_inputs':'research/open_data_v3/derived/open_data_hypothesis_v1_protocol_matrix_frozen_runtime',
    'pc_off':'results/pc_dn_source_silencing_v1',
    'old':'',
}
def src(p):
    k,*rel=p.parts
    if str(p)=="loco/calibration.json":return Path(P,"rigid_surface/cue_coordinates/calibration.json")
    if str(p)=="parent49/raw_manifest.json":return Path(D,"results/batch/raw_manifest.json")
    if k=='old' and rel[0]=='pc_v16':
        return Path('results/pc_dn_common_input_controls_v2_corrected',*rel[1:])
    return Path(M[k],*rel)
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for part in iter(lambda:f.read(4<<20),b''):h.update(part)
    return h.hexdigest()
def main():
    arg=ArgumentParser()
    arg.add_argument('--repo',type=Path,default=A.parent/'DN_SCA_TUS_open_source')
    arg.add_argument('--quick',action='store_true',help='report missing names or unequal sizes only')
    arg.add_argument('--write-index',action='store_true')
    args=arg.parse_args()
    root=args.repo.resolve()
    dirs=A/'snapshot'
    files=sorted(f.relative_to(dirs) for f in dirs.rglob('*') if f.is_file())
    if not files:raise RuntimeError('Missing isolated inputs')
    count=Counter(); errors=[]; table=[]; nbytes=0
    for p in files:
        a=dirs/p; b=root/src(p)
        if a.is_symlink() or not b.is_file() or b.stat().st_size!=a.stat().st_size:
            errors.append((str(p),str(src(p)),'absent, symlink or size differs'));continue
        if not args.quick:
            h=digest(a)
            if digest(b)!=h:errors.append((str(p),str(src(p)),'sha256 differs'));continue
            table.append((str(p),str(src(p)),a.stat().st_size,h))
        count[p.parts[0]]+=1; nbytes+=a.stat().st_size
    print('matched',sum(count.values()),'bytes',nbytes,'mode','size' if args.quick else 'sha256',dict(count),'failures',len(errors))
    for err in errors[:20]:print(*err,sep='\t')
    if errors:sys.exit(1)
    if args.write_index and not args.quick:
        with (A/'record/snapshot_sources.tsv').open('x',encoding='utf-8') as f:
            w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['audit_input_relative_to_snapshot','repository_source','bytes','sha256']);w.writerows(table)
if __name__=='__main__':main()
