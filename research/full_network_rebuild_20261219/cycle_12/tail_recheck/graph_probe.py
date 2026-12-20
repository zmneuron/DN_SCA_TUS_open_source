"""Diagnostic of common-mode errors in C graph plus combined port observations."""
from fixture import *
def graph_probe(dt,tau,start,stop,weight,target):
    lag=round(3/dt);at=lag+1
    nt=mk(dt,tau,target=target,graph=True,weight=weight,steps=stop)
    base(nt,start)
    # For the finer grid give the artificial driver a larger one-step command.
    nt.advance(z4,0,z44,z4,neural_steps=1,dc_pA=[2e4/dt,0.])
    advance(nt,start-1);begin(nt);advance(nt,stop-start)
    events=nt.verified_events(*nt.spikes())
    assert events.tolist()==[[1,0]]
    data=nt.port_sources();stats=nt.port_stats()
    no_external=types.SimpleNamespace(arrival_ticks=[],peaks=[],dt_ms=dt,target_gids=None)
    report=sources.verify_sources(nt,events,no_external,stats,data,start)
    nt.close()
    ref=reference(dt,tau,start,stop,at,weight)[0]
    return dict(dt=dt,tau=tau,weight=weight,target=target,arrival=at,start=start,stop=stop,events=events.tolist(),
        true_right=str(ref),rounded_right=float(ref),graph=metrics(data['delivered'][0,1,0,2],ref),
        merged=metrics(stats[1,0,2],ref),verify_sources='pass',report=report)
out=[graph_probe(.1,1.2,9070,9170,1.4203147634808937,'Lat_E_L'),
     graph_probe(.0005,3.64,2_926_000,2_927_000,1.,'Lat_I_NO_L')]
for x in out:print(x['dt'],x['rounded_right'],x['graph']['value'],x['merged']['value'],x['verify_sources'],x['graph']['rel_to_float'])
(HERE/'graph_probe.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
