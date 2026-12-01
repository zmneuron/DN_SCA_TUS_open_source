"""Check canonical registered runs, read the embedded report, and optionally compare a fresh rebuild."""
import argparse
import base64
from html.parser import HTMLParser
from pathlib import Path
import sys
import re

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from model.batch import conditions
from model.run import CONFIG, dump, file_sha, run_id
from analysis.metrics import load_json


class EmbeddedImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images=[]
    def handle_starttag(self,tag,attrs):
        if tag=='img':
            src=dict(attrs)['src']
            if not src.startswith('data:image/png;base64,'):
                raise ValueError('Offline reader has an external image dependency')
            self.images.append(base64.b64decode(src.split(',',1)[1],validate=True))


def check(rebuilt=None):
    adopted=ROOT/'analysis/output'
    cases=conditions(load_json(CONFIG));runs=[]
    for c in cases:
        key=run_id(*c); folder=ROOT/'results'/key
        record=load_json(folder/'run.json')
        if record['run_id']!=key or record['status']!='completed':
            raise ValueError(key)
        files={folder/'config_used.json':record['config_sha256']}
        files.update({folder/p:v for p,v in record['raw_sha256'].items()})
        files.update({ROOT/p:v for p,v in record['input_sha256'].items()})
        if any(file_sha(p)!=v for p,v in files.items()):
            raise ValueError('Changed data for '+key)
        runs.append(dict(id=key,folder=str(folder.relative_to(ROOT)),record_sha256=file_sha(folder/'run.json')))
    png=sorted((adopted/'figures').glob('*.png'))
    reader=EmbeddedImages();reader.feed((ROOT/'docs/results.html').read_text())
    if len(reader.images)!=len(png) or any(a!=p.read_bytes() for a,p in zip(reader.images,png)):
        raise ValueError('Report image sequence disagrees with canonical PNGs')
    for doc in (ROOT/'README.md',ROOT/'docs/results.md'):
        for dest in re.findall(r'\[[^\]]*\]\(([^)]+)\)',doc.read_text()):
            if '://' not in dest and not (doc.parent/dest.split('#')[0]).exists() and dest!='results/index.json':
                raise ValueError(f'Broken link in {doc.name}: {dest}')
    aux=['receiver_probe.json','contact_refinement.json','timing_replay.json']
    idx=dict(goal='standard engineering closed loop',version=load_json(CONFIG)['version'],
             registered_runs=runs,
             supplemental={p:file_sha(ROOT/'results'/p) for p in aux},figure_count=len(png),
             biological_independent_n=0,science_baseline_frozen=False,
             analysis='../analysis/output/analysis.json',report='../docs/results.html')
    dump(ROOT/'results/index.json',idx)
    if rebuilt is not None:
        checks={}
        for p in [*png,*sorted((adopted/'tables').glob('*.csv'))]:
            name=str(p.relative_to(adopted))
            if file_sha(p)!=file_sha(rebuilt/name):raise ValueError(name)
            checks[name]=file_sha(p)
        old=ROOT/'docs/results.html'; new=rebuilt/'docs/results.html'
        if file_sha(old)!=file_sha(new):raise ValueError('HTML rebuild mismatch')
        # Markdown relative image destinations depend on --dest; compare text and image basenames.
        def normalized(doc):
            return re.sub(r'(!\[[^\]]*\]\()([^)]*/)',r'\1',doc.read_text())
        if normalized(old.with_suffix('.md'))!=normalized(new.with_suffix('.md')):
            raise ValueError('Markdown text or figure order changed')
        dump(ROOT/'docs/research/rebuild_receipt.json',dict(actual_runs=len(runs),matched_files=checks,
             html_sha256=file_sha(old),markdown_equal_with_relative_paths_normalized=True,
             embedded_pngs_checked=len(reader.images),source='Fresh analysis.run --dest using canonical raw files'))
    print(f'Verified {len(runs)} official records, {len(png)} embedded PNGs, and all declared per-run raw hashes.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rebuilt',type=Path)
    check(p.parse_args().rebuilt)
