"""Reuse only independent two-cell helpers from the prior audit."""
from pathlib import Path
import os
old=Path(os.environ.get('OLD','/tmp/dn_tail_peer12_recheck.dnDokwMh'))
orig=(old/'fixture.py').read_text()
a=orig[:orig.index('def gate(')]+orig[orig.index('def projection('):orig.index('def graph_only(')]
a=a.replace('14423066868be8e1cf04868b848f771f1e956544','bcdfd852a3c81eff32728b219eee35888b643459')
a=a.replace('def mk(','INITIAL=[]\ndef mk(')
a=a.replace('    return nt\n','''    losses=np.array([-math.expm1(-dt/t) for t in nt._fp[:,7:10].flat],float)
    low=np.zeros(2)
    if graph and target=='VL_R' and weight<2.**-480:low[1]=math.ldexp(weight,256)*rate/1000
    verified=lib.neural_check_loss(nt._ctx,2,-math.expm1(-dt/100.),losses.ctypes.data,low.ctypes.data)
    INITIAL.append(dict(losses=losses.tolist(),rate_loss=-math.expm1(-dt/100.),rate_low=low.tolist(),verified=verified))
    assert verified==1
    return nt
''')
b=(old/'extra.py').read_text()
b=b[b.index('def native_schedule'):b.index('def coincident')]
b=b.replace('arrival,w=1.,solver=1','arrival,w=1.,solver=1,gain=None')
b=b.replace('spec1,ex,.5*w/dt,dt,steps','spec1,ex,gain,dt,steps')
b=b.replace('checked=attempt(lambda:sources.verify_sources(nt,nt.verified_events(*nt.spikes()),schedule,stats,src,start))','''reports=[]
    checked=attempt(lambda:reports.append(sources.verify_sources(nt,nt.verified_events(*nt.spikes()),schedule,stats,src,start)))''')
b=b.replace('guard=guard,','guard=guard,source_report=reports,')
c=(old/'graph_probe.py').read_text()
c=c[c.index('def graph_probe'):c.index('out=[graph_probe')]
c=c.replace('return dict(dt=dt,tau=tau,weight=weight,target=target,arrival=at,start=start,stop=stop,events=events.tolist(),','''rw,_=term._alpha_weights(np.array([at]),dt,tau,start,stop,extended=True)
    return dict(dt=dt,tau=tau,weight=weight,target=target,arrival=at,start=start,stop=stop,events=events.tolist(),term_right=metrics(rw[0]*np.longdouble(weight),ref),''')
Path('fixture.py').write_text(a+b+c)
