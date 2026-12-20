from peer12 import *
for dt,tau,stop in [(.1,1e15,10000),(.1,1e9,20000),(.001,3.64,20000),(.001,3.64,50000),(.002,3.64,20000),(.01,3.64,20000),(.1,1.2,20000)]:
    start=stop-5
    s=types.SimpleNamespace(dt_ms=dt,arrival_ticks=[stop-1],peaks=[1.])
    true=reference(dt,tau,start,stop,stop-1,1.)[0]
    got=sources._gate_stats(s,start,stop,tau)[2]
    print(dt,tau,'q',math.exp(-dt/tau),'stop',stop,'right',float(true),'suffix',got,'relative',float(D(float(got))/true-1))
