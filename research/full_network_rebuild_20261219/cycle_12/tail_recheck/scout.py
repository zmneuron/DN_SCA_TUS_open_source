from fixture import *
for dt in (.1,.002,.001,.0005,.0002,.0001):
    for tau in (1.,1.2,3.64,100.):
        n=round(680*tau/dt)
        q=math.exp(-dt/tau)
        err=D(q).ln() + D(dt)/D(tau)
        print('decay',dt,tau,n,float(err*n))
print('precheck')
for start in [370000,390000,394000,395000,396000,397000]:
    dt=.1;w=1e-150; stop=start+100
    inp=np.longdouble(w)*60/1000
    xx=term._sources(np.zeros(stop),inp,'MR',dt,100.,start)[0]
    h=D(dt);d=(-h/100).exp();true=D(w)*60/1000*h*d**(start+1)*(1-d**100)/(1-d)
    print('weak-MR',start,xx.dtype,xx[start],float(xx[start:].sum(dtype=np.longdouble)),float(true),float(true/D(u64min)))
