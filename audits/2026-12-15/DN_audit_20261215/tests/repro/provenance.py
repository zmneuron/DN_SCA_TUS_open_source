from util import *
from collections import Counter
from functools import lru_cache
hashfile=lru_cache(None)(sha)
checks=[]
def check(k,f,h):
    actual=hashfile(f) if f.is_file() else 'absent'
    checks.append(dict(group=k,path=str(f),expected=h,actual=actual,ok=actual==h))
def collect(k,b,items):
    for name,h in items.items():check(k,b/name,h)
for path in [B,R,N/'landing_audit',N/'clock_audit',M/'record',M/'review',M/'split_record']:
    r=read(path/'run.json'); k=str(path)
    for n in ('code_sha256','input_sha256','output_sha256'):collect(k+' '+n,S,r[n])
    for name,h in r['code_sha256'].items():check(k+' source_archive',S/r['source_archive'][name],h)
    check(k+' config',S/r['config_ref'],r['config_sha256'])
    if (path/'raw_manifest.json').exists():collect(k+' raw',S,read(path/'raw_manifest.json'))
for g,s,a in prod(grids,seeds,amps):
    f=full(g,s,a);r=read(f/'run.json')
    collect('task raw',f,r['raw_sha256'])
    collect('task graph',graph(g,s),r['graph_sha256'])
    for arm in arms:
        d=br(g,s,a,arm);collect('branch raw',d,read(d/'trial.json')['raw_sha256'])
collect('frozen',S,read(S/'frozen.json')['files'])
nf=read(N/'frozen.json')
for n,f in [('parent',S/'frozen.json'),('code',N/'run.py'),('design',N/'design.json'),('task_protocol',S/'data/task_protocol.json'),('other_parameters',S/'native_config.json')]:check('candidate',f,nf[n])
for d in [S/'results/media',S/'results/media/base']:
    r=read(d/'receipt.json'); collect('movie inputs',S,r['source'])
    for name,f in [('frozen',S/'frozen.json'),('sha256',d/r['file']),('frame_clock',d/'frames.csv'),('renderer',P('renderer.py'))]:check('movie receipt',f,r[name])
r=read(S/'results/media_manifest.json')
for n,f in [('run',B/'run.json'),('code',P('media_walking_unload.py')),('candidate_renderer_sha256',S/'media.py')]:check('media manifest',f,r[n])
for n in ['receipts','figures']:collect('media manifest',S,r[n])
f=S/'results/figures';r=read(f/'sources.json');collect('figs 1-3',S,r['sources']);collect('figs 1-3',f,r['files'])
r=read(f/'04_feedback_comparison.json');check('fig 4',S/'comparison_figure.py',r['code'])
for k,v in r['source'].items():check('fig 4',P(k.replace('spindle_length/','src/')),v)
for k,v in r['figure'].items():check('fig 4',f/('04_feedback_comparison.'+k),v)
r=read(M/'figures/receipt.json');collect('replay fig',M,r['sources']);collect('replay fig',M/'figures',r['outputs'])
for k,f in [('code',M/'figure.py'),('source_review',M/'split_record/run.json'),('table',M/'split_record/matrix.csv')]:check('replay fig',f,r[k])
write('hash_checks.csv',checks)
bad=[v for v in checks if not v['ok']]
z=dict(n=len(checks),unique_paths=hashfile.cache_info().misses,failures=len(bad),groups=Counter(v['group'] for v in checks),bad=bad)
dump('hash_summary.json',z)
print('Hash checks',len(checks),len(bad),bad[:3])
