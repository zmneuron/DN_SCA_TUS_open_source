"""Build and extract-test the lightweight audit. Excludes all raw inputs. No network."""
import argparse,hashlib,os,json,re,stat,subprocess,sys,tempfile,zipfile,csv
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from restore import needed,digest
if not __debug__:raise RuntimeError('Checks must be enabled')
A=Path(__file__).resolve().parents[1]
name='DN_audit_20261215'
def select():
    files=set(needed())
    def include(s):files.add(Path(s))
    for mask in ['*.md','*.html','独立科研审查报告.pdf','requirements-audit.txt','tests/*.py','tests/*.js','tests/*.css','tests/*.cjs','tests/check_source.sh','record/**/*','roles/*.md']:
        for p in A.glob(mask):
            if p.is_file():include(p.relative_to(A))
    for f in ['files.tsv','index.tsv','preflight.log','role2/index.tsv','role2/figures.tsv','role2/requests.jsonl','main/results.tsv','main/requests.log','main/official.log','main/trace_extra.log']:
        include('literature/'+f)
    for group in ['stat','math','redteam','cohort_peer','acoustic_peer']:
        for p in (A/'tests'/group).rglob('*'):
            if p.is_file() and not set(p.relative_to(A).parts).intersection({'input','inputs','src','__pycache__','live','events'}) and p.name!='notebook_extract.txt':include(p.relative_to(A))
    for group,names in {
        'repro':'readonly_source.txt gitlog.txt util.py provenance.py hash_checks.csv hash_summary.json endpoints.py full_trials.csv branches.csv observer.csv spindle.csv clocks.csv endpoint_summary.json movies.py base_decoded.csv base_video_check.json fine_decoded.csv fine_video_check.json runtime_checks.csv streams.py raw_streams.csv replay_checks.csv replay_refine.csv replay_summary.json figures_audit.py direction.csv figure_checks.json history.py parent_check.py parents.csv failures.md',
        'repro2':'extract.py sources.csv compare.py rederived_cells.csv rederived_runs.csv rederived_deltas.csv summary.csv article.py fig1_eq6.csv fig1_by_mouse.csv fig2_by_cell.csv crosscheck.py support.csv crosscheck.json exploratory_rate.csv signs.py signs_at_tolerance.csv exceptions.md crosscheck_sources.sha256'
    }.items():
        for f in (names+' complete.lock audit.sha256 rerun.sh').split():include('tests/'+group+'/'+f)
        for mask in ['protocol_*.md','protocol_*.lock','*.log']:
            for p in (A/'tests'/group).glob(mask):include(p.relative_to(A))
    for p in files:
        assert p.as_posix().isprintable() and '\\' not in str(p) and not p.is_absolute() and not {'..','input','inputs','src','live','snapshot','events','__pycache__'}.intersection(p.parts),p
        f=A/p
        assert f.is_file() and not f.is_symlink() and f.resolve()==f and f.stat().st_size<5_000_000,p
        assert f.suffix.lower() not in {'.h5','.hdf5','.h5ad','.png','.webp','.jpeg','.jpg','.gif','.mkv','.mp4','.xml','.gz','.zip','.so','.pyc','.xls','.xlsx','.npz','.npy','.wav','.flac'},p
    return sorted(files)
def make(dst,files):
    metadata=''.join(f'{digest(A/p)}  {p.as_posix()}\n' for p in files)
    with zipfile.ZipFile(dst,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
        for p in files+[Path('PACKAGE.sha256')]:
            info=zipfile.ZipInfo(name+'/'+str(p),date_time=(2026,12,15,0,0,0))
            info.create_system=3
            info.external_attr=(stat.S_IFREG|(0o750 if p.suffix=='.sh' else 0o640))<<16
            z.writestr(info,(A/p).read_bytes() if p.name!='PACKAGE.sha256' else metadata.encode('utf-8'),compress_type=zipfile.ZIP_DEFLATED,compresslevel=8)
    dst.chmod(0o600)
def verify(dst,files):
    with tempfile.TemporaryDirectory(prefix='dn_audit_extract_') as loc:
        with zipfile.ZipFile(dst) as z:
            assert z.testzip() is None and len(set(z.namelist()))==len(z.infolist())==len(files)+1
            for f in z.infolist():
                p=PurePosixPath(f.filename)
                assert p.parts[0]==name and not p.is_absolute() and not '..' in p.parts and '\\' not in f.filename and stat.S_ISREG(f.external_attr>>16)
            z.extractall(loc)
        copy=Path(loc)/name
        assert all(digest(copy/p)==digest(A/p) for p in files)
        def call(*args):
            return subprocess.run(list(args),cwd=copy,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','AUDIT_PYTHON':sys.executable},stdout=subprocess.PIPE,text=True,check=True).stdout
        assert not call('sha256sum','--quiet','-c','PACKAGE.sha256')
        receipts=call('bash','reproduce.sh','--only-receipts')
        assert len(re.findall('^registered ',receipts,re.M))==6
        check=json.loads(call(sys.executable,'-B','tests/verify_delivery.py'))
        rset=call(sys.executable,'-B','-c','import sys;sys.path.insert(0,"tests");from restore import needed;print("\\n".join(sorted(map(str,set(needed())))))').splitlines()
        assert rset==sorted(map(str,set(needed()))) and len(rset)==208
        assert check['links']['counts']['requires_full_archive']==81
        assert check['links']['counts']['local_links']==441
        assert check['inventory']['replay_rounds'][-1]==117
        assert not call('sha256sum','--quiet','-c','PACKAGE.sha256')
        result=dict(checked_utc=datetime.now(timezone.utc).isoformat(),zip=dst.name,zip_bytes=dst.stat().st_size,sha256=digest(dst),content_files=len(files),zip_entries=len(files)+1,checksums_verified_before_and_after=True,archive_paths_regular=True,verified_from_clean_extraction=True,suite_matches_full_directory=True,package_manifest_sha256=digest(copy/'PACKAGE.sha256'),receipts=receipts.strip().splitlines(),quick_verification=check)
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--release',action='store_true');opt=p.parse_args()
    files=select()
    if opt.release:
        archive=A/(name+'_light.zip')
        make(archive,files)
        v=verify(archive,files)
        with (A/'DELIVERY_QA.json').open('x') as f:json.dump(v,f,indent=2,ensure_ascii=False);f.write('\n')
        with (A/'DELIVERY.sha256').open('x') as f:
            for product in [archive,A/'独立科研审查报告.pdf',A/'全篇与证据.html',A/'独立科研审查报告.html',A/'DELIVERY_QA.json']:
                f.write(digest(product)+'  '+product.name+'\n')
    else:
        with tempfile.TemporaryDirectory(prefix='dn_audit_preflight_') as out:
            dst=Path(out)/(name+'_preflight.zip')
            make(dst,files);v=verify(dst,files)
    print(json.dumps(v,ensure_ascii=False,indent=2))
