"""Write two audit indexes, or verify them in another folder."""
import csv,io,os,sys,hashlib
from pathlib import Path
from collections import defaultdict
from restore import expected,digest
A=Path(__file__).resolve().parents[1]
OUT=Path(sys.argv[1]);OUT.mkdir(exist_ok=True,parents=True)
def save(k,rows):
    with (OUT/k).open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n')
        w.writeheader();w.writerows(rows)
inputs=[]
for r,t,h in expected():
    p=A/t
    assert p.is_file() and not p.is_symlink()
    inputs.append(dict(section=t.parts[1],repo_path=r,audit_copy=t,bytes=p.stat().st_size,expected_sha256=h))
assert len(inputs)==7949
save('inputs.tsv',inputs)
print('copies',len(inputs),'sources',len({r['repo_path'] for r in inputs}),'unique SHA',len({r['expected_sha256'] for r in inputs}),'bytes',sum(r['bytes'] for r in inputs))
programs={}
for src in (A/'tests/main').glob('*.py'):
    import re
    for x in re.findall(r"""['"]([a-z0-9_]+)['"]""",src.read_text()):programs.setdefault(x,set()).add(src.stem)
results=[]
for section in ['main','prehistory','disease','legacy','acoustic','robustness','pc_calibration']:
    dest=A/'tests'/section/('results' if section=='main' else 'derived')
    for p in sorted(dest.iterdir()):
        if not p.is_file():continue
        n=''
        if p.suffix=='.csv':
            with p.open(encoding='utf-8-sig',newline='') as f:
                rows=csv.reader(f);next(rows); n=sum(1 for _ in rows)
        key=p.name if section=='main' else section+'/'+p.name
        results.append(dict(comparison_key=key,section=section,audit_output=p.relative_to(A),csv_data_rows=n,bytes=p.stat().st_size,sha256=digest(p)))
save('outputs.tsv',results)
print('outputs',len(results))
