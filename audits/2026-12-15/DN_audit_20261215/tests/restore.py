"""Prepare a fresh, isolated copy of only the inputs needed for the principal audit.
Local files only. Never modify a source or populate an existing working tree.
"""
import argparse,csv,os,shutil,sys,hashlib
from pathlib import Path
from sources import digest
A=Path(__file__).resolve().parents[1]
def require(x,why):
    if not x:raise RuntimeError(str(why))
def relative(s):
    p=Path(s)
    require(not p.is_absolute() and '..' not in p.parts and len(p.parts)>0,p)
    return p
def expected():
    with (A/'record/snapshot_sources.tsv').open(encoding='utf-8') as f:
        for r in csv.DictReader(f,delimiter='\t'):
            yield relative(r['repository_source']),Path('snapshot')/relative(r['audit_input_relative_to_snapshot']),r['sha256']
    for label in ['disease','legacy','acoustic','pc_calibration']:
        for q in (A/'tests'/label/'inputs.sha256').read_text().splitlines():
            h,k=q.split('  ',1)
            yield relative(k),Path('tests')/label/'input'/relative(k),h
def needed():
    for p in ['reproduce.sh','tests/reproduce.py','tests/sources.py','tests/restore.py','tests/prehistory/baselines.py','tests/prehistory/crosscheck.py','tests/disease/audit.py','tests/disease/membership.py','tests/legacy/audit.py','tests/acoustic/audit.py','record/author_github.json','record/kwave_github.json','record/snapshot_sources.tsv','record/V0.log','record/packages.json','tests/acoustic_peer/roles/addendum_repro.md']:
        yield relative(p)
    for label in ['disease','legacy','acoustic','pc_calibration']:
        yield Path('tests')/label/'inputs.sha256'
    for pattern in ['record/registration.txt','record/*sha256.txt','record/*.md','roles/*.md','tests/main/*.py','tests/main/results/*','tests/prehistory/derived/*','tests/disease/derived/*','tests/legacy/derived/*','tests/acoustic/derived/*','tests/robustness/*.py','tests/robustness/derived/*','tests/pc_calibration/audit.py','tests/pc_calibration/derived/*']:
        for p in sorted(A.glob(pattern)):
            if p.is_file():yield p.relative_to(A)
def copy_file(source,dst,h):
    require(not source.is_symlink() and source.is_file(),source)
    dst.parent.mkdir(exist_ok=True,parents=True)
    with source.open('rb') as f,dst.open('xb') as w:
        d=hashlib.sha256()
        for block in iter(lambda:f.read(4<<20),b''):
            d.update(block);w.write(block)
    require(d.hexdigest()==h,'source digest mismatch '+str(source))
    dst.chmod(0o700 if dst.name=='reproduce.sh' else 0o600)
def main():
    par=argparse.ArgumentParser(description=__doc__)
    par.add_argument('--repo',type=Path,required=True)
    par.add_argument('--out',type=Path,required=True,help='new path outside both the repository and the review package')
    opt=par.parse_args();repo=opt.repo.resolve(strict=True);out=opt.out.resolve()
    require(not out.exists() and out.parent.is_dir(),'a new destination with existing parent is required')
    require(not out.is_relative_to(repo) and not out.is_relative_to(A),'write only to a new, separate directory')
    files=list(expected());require(len({x[1] for x in files})==len(files),'duplicate name')
    require(len(files)==7949,len(files))
    size=0
    for r,t,h in files:
        src=repo/r
        require(src.is_file() and not src.is_symlink() and src.resolve().is_relative_to(repo),src)
        size+=src.stat().st_size
    require(shutil.disk_usage(out.parent).free>size+100_000_000,'insufficient space')
    out.mkdir(mode=0o700)
    print('Copying',len(files),'inputs, bytes',size,'to',out,flush=True)
    for rel in set(needed()):copy_file(A/rel,out/rel,digest(A/rel))
    for i,(r,t,h) in enumerate(files,1):
        copy_file(repo/r,out/t,h)
        if i%2000==0:print('verified on read',i,flush=True)
    # These bytes were independently checked at audit time. They are duplicated
    # locally for offline execution and do not constitute a new download.
    for idx in [1,2]:
        name=f'elife-91483-fig{idx}-data1.xlsx'
        source=out/'snapshot/ataxia/raw/source_data'/name
        copy_file(source,out/'literature/main'/name,digest(source))
    print('Ready for offline replay. The eLife checks use matching archive bytes.')
if __name__=='__main__':main()
