"""Offline replay of the principal investigator's archival audit only. No model jobs."""
import sys,hashlib,csv,subprocess,json,argparse,os,tempfile,time
from importlib import metadata
from pathlib import Path
from datetime import datetime,timezone
from sources import A,digest
if not __debug__:raise RuntimeError('assertions are required')
def ts():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def check(condition,reason):
    if not condition:raise RuntimeError(reason)
def verify_original_registrations():
    for k in ('registration.txt','first_round.sha256.txt','round2.sha256.txt','addenda.sha256.txt','addendum_acoustic.sha256.txt','supplement.sha256.txt'):
        rows=[s.split('  ',1) for s in (A/'record'/k).read_text().splitlines() if '  ' in s and len(s.split('  ',1)[0])==64]
        check(len(rows)>0,k)
        for h,rel in rows:check(digest(A/rel)==h,rel)
        print('registered',k,len(rows),flush=True)
def verify_inputs():
    with (A/'record/snapshot_sources.tsv').open() as stream:
        rows=list(csv.DictReader(stream,delimiter='\t'))
    listed={r['audit_input_relative_to_snapshot'] for r in rows}
    inp=A/'snapshot'
    check({str(p.relative_to(inp)) for p in inp.rglob('*') if p.is_file()}==listed,'input set differs')
    for r in rows:
        p=inp/r['audit_input_relative_to_snapshot']
        check(not p.is_symlink() and p.stat().st_size==int(r['bytes']) and digest(p)==r['sha256'],str(p))
    for n in [1,2]:
        filename=f'elife-91483-fig{n}-data1.xlsx'
        check(digest(A/'literature/main'/filename)==digest(inp/'ataxia/raw/source_data'/filename),'eLife mismatch')
    print('input digests match',len(rows),flush=True)
    for label in ['disease','legacy','acoustic','pc_calibration']:
        extra=A/'tests'/label
        extra_files=(extra/'inputs.sha256').read_text().splitlines()
        inp=extra/'input'
        check({str(p.relative_to(inp)) for p in inp.rglob('*') if p.is_file()}=={line.split('  ',1)[1] for line in extra_files},label+' roster')
        for line in extra_files:
            expected,rel=line.split('  ',1)
            check(not (inp/rel).is_symlink() and digest(inp/rel)==expected,rel)
        print('additional input digests match',label,len(extra_files),flush=True)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fast',action='store_true',help='omit full input verification')
    parser.add_argument('--only-receipts',action='store_true',help='verify frozen record hashes, no raw files needed')
    args=parser.parse_args()
    print('start',ts(),sys.version.splitlines()[0],flush=True);verify_original_registrations()
    if args.only_receipts:return
    check((A/'snapshot').is_dir(),'missing private snapshot - use the full local audit directory')
    if not args.fast:verify_inputs()
    out=Path(tempfile.mkdtemp(prefix='dn_audit_replay_'))
    print('new output',out,flush=True)
    env={pkg:metadata.version(pkg) for pkg in ['numpy','pandas','h5py','openpyxl','PyYAML','scipy']}
    print('packages',env,flush=True)
    (out/'env.json').write_text(json.dumps(env,indent=2)+'\n')
    reference=A/'tests/main/results'
    dest=out/'results';dest.mkdir()
    stages=['landing','route','replay','observations','history','tus','assign','old','verify_paths']
    v0=A/'snapshot/spindle_length/nominal_target/verify_closeout.py'
    for name in ['V0']+stages:
        start=time.monotonic(); path=out/(name+'.log')
        argv=[sys.executable,'-B',str(v0)] if name=='V0' else [sys.executable,'-B',str(A/'tests/main'/(name+'.py')),str(dest)]
        with path.open('xb') as log:
            status=subprocess.run(argv,cwd=A,stdout=log,stderr=subprocess.STDOUT,check=False)
        print(ts(),name,'exit',status.returncode,'seconds',round(time.monotonic()-start,3),flush=True)
        if status.returncode:
            print(path.read_text()[-1200:]);raise SystemExit(status.returncode)
        if name=='V0':check(path.read_bytes()==(A/'record/V0.log').read_bytes(),'original verifier report differs')
    compare={p.name for p in reference.iterdir() if p.is_file()}
    check(compare=={p.name for p in dest.iterdir() if p.is_file()},'different output roster')
    bad=[]
    with (out/'comparison.tsv').open('x') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['file','reference','replay','identical'])
        for k in sorted(compare):
            x=digest(reference/k);y=digest(dest/k);w.writerow([k,x,y,x==y])
            if x!=y:bad.append(k)
    print('byte identical',len(compare)-len(bad),'/',len(compare),'differences',bad,flush=True)
    check(not bad,'Differences are retained for diagnosis, see '+str(out/'comparison.tsv'))
    for name,programs in [('prehistory',['baselines','crosscheck']),('disease',['audit','membership']),('legacy',['audit']),('acoustic',['audit']),('robustness',['margins','annotations','thresholds']),('pc_calibration',['audit'])]:
        target=out/name; source=A/'tests'/name/'derived'
        for py in programs:
            with (out/(name+'_'+py+'.log')).open('xb') as log:
                extra=[]
                if (name,py) in [('prehistory','baselines'),('legacy','audit'),('robustness','thresholds')]:
                    extra=[str(dest)]
                elif name=='robustness':
                    extra=[str(out/'disease')]
                status=subprocess.run([sys.executable,'-B',str(A/'tests'/name/(py+'.py')),str(target)]+extra,cwd=A,stdout=log,stderr=subprocess.STDOUT)
            print(ts(),name,py,'exit',status.returncode,flush=True)
            if status.returncode:raise SystemExit(status.returncode)
        roster={p.name for p in source.iterdir() if p.is_file()}
        check(roster=={p.name for p in target.iterdir() if p.is_file()},'file set differs in '+name)
        with (out/'comparison.tsv').open('a') as f:
            w=csv.writer(f,delimiter='\t',lineterminator='\n')
            for k in sorted(roster):
                x=digest(source/k);y=digest(target/k)
                w.writerow([name+'/'+k,x,y,x==y])
                if x!=y:bad.append(name+'/'+k)
        print(name,'output files',len(roster),'differences',bad,flush=True)
        check(not bad,'See '+str(out/'comparison.tsv'))
    print('end',ts(),'No model jobs, parameter searches or new validation data.',flush=True)
if __name__=='__main__':main()
