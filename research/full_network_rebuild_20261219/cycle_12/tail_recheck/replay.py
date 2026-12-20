from fixture import *
import traceback
lock=json.loads((HERE/'freeze.json').read_text())
assert REV==lock['candidate'] and getcontext().prec==110
assert hashlib.sha256((HERE/'freeze.json').read_bytes()).hexdigest()=='da24702e4b40ed6fe67e84a582415b7554984d482e120de5a92ae3e7fed25fe0'
def replay(spec):
    start=spec['start'];stop=spec['stop'];kind=spec['case']
    if kind=='late': return late_gate(spec['dt'],spec['tau'],stop)
    if kind=='graph_only':return graph_only(start,stop)
    args={k: spec[k] for k in ('dt','tau','w','solver')}
    if kind=='gate':return gate(start,stop-start,real_schedule=spec['real_schedule'],graph=spec['graph'],**args)
    return projection(start,stop-start,mode=kind,**args)
out=[];checks=[]
for i,s in enumerate(lock['cases'],1):
    try:
        x=replay(s)
        # Historical graph-only rows use 'graph' as an output record, not the graph-presence flag.
        # Keep the frozen bytes. Compare graph-only numerical outputs to the 110-digit true_right below.
        historical_output=(s['case']=='graph_only' and isinstance(s.get('graph'),dict))
        root_mismatch=[k for k,v in s.items() if not(historical_output and k=='graph') and x[k]!=v]
        if historical_output: assert x['graph']==metrics(x['graph']['value'],D(s['true_right']))
        readings={k:v for k,v in x.items() if isinstance(v,dict) and 'same_rounded' in v}
        errors=[k for k,v in readings.items() if not(v['same_positive'] and v['close_1e10'] and math.isfinite(v['value']) and v['value']>=0)]
        checks.extend(readings.values())
        exceptions=[k for k in ['checked','verify_sources','linearity'] if x.get(k,'pass')!='pass']
        ok=not(root_mismatch or errors or exceptions)
        out.append(dict(id=i,ok=ok,root_mismatch=root_mismatch,errors=errors,exceptions=exceptions,readings=list(readings),detail=x))
        print(i,s['case'],s['start'],s['rounded_right'],x.get('injected',x.get('native',x.get('merged')))['value'],x['checked'],ok,root_mismatch,errors,exceptions,flush=True)
    except Exception:
        traceback.print_exc()
        out.append(dict(id=i,ok=False,failed=traceback.format_exc()))
summary=dict(cases=len(out),pass_cases=sum(int(r['ok']) for r in out),checks=len(checks),positive=sum(int(v['same_positive']) for v in checks),
             close=sum(int(v['close_1e10']) for v in checks),same_rounded=sum(int(v['same_rounded']) for v in checks),
             max_rel_to_rounded=max((v['rel_to_float'] or 0) for v in checks))
print(summary)
record=dict(candidate=REV,source_sha256=READ,system=platform.platform(),python=sys.version,numpy=np.__version__,compiler=sp.check_output(['cc','--version'],text=True).splitlines()[0],
             longdouble_bits=int(np.finfo(np.longdouble).nmant+1),summary=summary,cases=out,clock=clock())
(HERE/'replay.json').write_text(json.dumps(record,indent=2,allow_nan=False)+'\n')
assert summary['cases']==summary['pass_cases']==39

assert json.loads(json.dumps([x["detail"] for x in out]))==[x["detail"] for x in json.loads((HERE/"first_replay.json").read_text())["cases"]]
assert (HERE/"replay.json").read_bytes()==(HERE/"second_replay.json").read_bytes()
