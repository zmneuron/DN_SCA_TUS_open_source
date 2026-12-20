from extra import *
from tempfile import TemporaryDirectory
with TemporaryDirectory(dir=HERE) as td:
    so=pathlib.Path(td)/'single.so'
    sp.run(['cc','-std=c99','-O3','-shared','-fPIC',str(HERE/'stabilizer.c'),'-lm','-o',str(so)],check=True)
    libsingle=ct.CDLL(str(so))
libsingle.demonstrator.argtypes=[ct.c_double]*3+[ct.c_int]*4
libsingle.demonstrator.restype=ct.c_double
data=json.loads((HERE/'extra.json').read_text())
row=data['gates'][-1]
x=[libsingle.demonstrator(row['dt'],row['tau'],row['w'],1,row['start'],row['stop'],i) for i in [0,1]]
fine=dict(original=x[0],candidate_native=row['measured']['value'],compensated=x[1],
          delta_direct=metrics(x[0],D(row['true_right'])),delta_compensated=metrics(x[1],D(row['true_right'])))
assert not fine['delta_direct']['close_1e10'] and fine['delta_compensated']['close_1e10']
print('fine',fine,flush=True)
# Cross-check the h/tau>300 probes by directly summing right samples in extended precision.
samples=[]
for item in data['gates'][:-1]:
    ld=np.longdouble
    h=ld(item['dt']);tau=ld(item['tau'])
    idx=np.arange(item['start']-4+1,item['stop']-4+1,dtype=ld)
    z=idx*h/tau
    estimate=float(np.sum(ld(item['w'])*h*z*np.exp(1-z)))
    assert estimate==item['rounded_right']
    samples.append(dict(z=float(h/tau),right_ld=estimate,reference=item['rounded_right']))
print('direct_rapid',samples,flush=True)
# MR alternative initial term computed with a wide exponent before conversion.
weak=[]
for item in data['weak_MR']:
    ld=np.longdouble
    z=ld(item['dt'])/100
    idx=np.arange(item['start']+1,item['stop']+1,dtype=ld)
    peaks=ld(item['w'])*60/1000*ld(item['dt'])*np.exp(-idx*z)
    peak=float(np.sum(peaks));assert peak==item['rounded_peak']
    weak.append(dict(start=item['start'],wide_peak=peak,reference=item['rounded_peak']))
print('weak',weak,flush=True)
# Stress monitor for the half-ULP threshold. A valid binary64 amplitude is chosen
# within 2e-13 (relative) under half a unit, with controls on both sides.
near=[]
for delta in [-1e-9,-2e-13,2e-13,1e-9]:
    ref=reference(.1,1.2,9040,9140,1,1.)[0]
    weight=float(D(u64min)/2/ref*(1+D(delta)))
    a=native_schedule(.1,1.2,'Lat_E_L',9040,9140,1,weight)
    a['units']=str(D(a['true_right'])/D(u64min))
    near.append(a)
    print('near',delta,a['w'],a['units'],a['rounded_right'],a['measured']['value'],a['gate_ref']['value'],a['checked'],flush=True)
(HERE/'independent.json').write_text(json.dumps(dict(fine=fine,rapid=samples,weak=weak,near=near),indent=2)+'\n')
