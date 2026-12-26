"""Use only standalone alpha, observe and contact arithmetic from the frozen source."""
from pathlib import Path
import ctypes as ct
import json
import math
import subprocess
import sys
from types import ModuleType, SimpleNamespace

import numpy as np

ROOT = Path.cwd()
SRC = ROOT / 'src/dn_sca_tus/full_network'
# Resolve relative imports solely in the archive. Do not execute the package entry point.
package = ModuleType('frozen_readout')
package.__path__ = [str(SRC)]
sys.modules['frozen_readout'] = package
from frozen_readout import spec, ports, source_ports as sp, tus, endpoints as ep
from frozen_readout.backend import neural

MANIFEST = spec.build_default_manifest()
PARAMS = json.loads((SRC/'backend/neural_parameters.json').read_text())
DT = 0.1
SMALL = dict(total=np.arange(5), Lat_E_L=np.array([0,1]), VL_R=np.array([2]),
             Ia=np.array([3]), Skin=np.array([4]))
TOL = 1e-10


def emit(label, **fields):
    print(json.dumps(dict(case=label, **fields), ensure_ascii=False, allow_nan=False,
                     sort_keys=True, default=lambda x: x.item()), flush=True)


def compile_scalar(where):
    kernel = (SRC/'backend/neural_kernel.c').read_text().splitlines()
    def lines(a,b):
        return '\n'.join(kernel[a-1:b])+'\n'
    # No allocation, network construction, event dispatch or neural dynamics.
    body = (lines(3,25) + 'typedef struct {Origin *origins;} Net;\n' +
            lines(97,104) + lines(328,367) + lines(386,399) + r'''
int isolated(int *ticks, double *peaks, int n, int stop, double dt, double tau, double *s){
    double x=0.,g=0.,u=dt/tau, dec[2]={exp(-u),u*exp(-u)}, loss=-expm1(-u);
    Tail tail={0.,0.,0.};
    int calls=0;
    for(int j=0;j<n;j++){
        int end=j+1<n?ticks[j+1]:stop;
        for(int k=ticks[j]; k<end; k++){
            double peak=k==ticks[j]?peaks[j]:0.;
            double x0=x,g0=g,a0=s[G_AREA]; Tail old=tail;
            alpha_step(&x,&g,&tail,dec,loss,NULL,peak,0.);
            observe(s,k,peak,g,dt,&tail);
            if(++calls>100000) return -1;
            /* With zero input all state coordinates and both sums at a fixed point. */
            if(!peak && x0==x && g0==g && a0==s[G_AREA] &&
               old.x==tail.x && old.g==tail.g && old.area==tail.area) break;
        }
    }
    return calls;
}
double first_contact(double weight,double x0,int *count){
    Origin o={0}; Net net={&o}; double p[5]={weight,0.,1.,0.,x0},w=p[0];
''' + lines(185,185) + kernel[190].split(';')[-2] + r''';
    if(!track_peak(&net,0,0,w)) return -1.;
    *count=(int)o.count[0];
    return w;
}
''')
    cfile, so = where/'scalar.c', where/'scalar.so'
    cfile.write_text(body)
    subprocess.run(['cc','-std=c99','-O3','-fPIC','-shared',str(cfile),'-lm','-o',str(so)],check=True)
    lib = ct.CDLL(str(so))
    lib.isolated.argtypes = [ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_double,ct.c_double,ct.c_void_p]
    lib.isolated.restype = ct.c_int
    lib.first_contact.argtypes=[ct.c_double,ct.c_double,ct.POINTER(ct.c_int)]
    lib.first_contact.restype=ct.c_double
    return lib


def interval(lib, N):
    # Period = (N + 1/2) ticks. Width 0.01 ms and onset 0.02 ms make one bin per cycle.
    hz = 1000. / (DT*(N+.5))
    exposure = tus.AcousticExposure('direct_lcn',1.,480.,hz,1e-5*hz,'Lat_E_L',.02)
    route, = [t for t in MANIFEST.tus_routes if t.route=='direct_lcn']
    stop = 5*((2*N+4)//5+1)
    schedule = tus.ExposureSchedule(route,exposure,1.,DT,5,stop//5,verify_native=True)
    ticks = np.array([1,1+N,2+2*N],dtype=np.int32)
    widths = []
    for k in map(int,ticks):
        w = schedule._cumulative(k)-schedule._cumulative(k-1)
        tus._check_resolution((k-1)*schedule.step,schedule.step,w,schedule.scale)
        widths.append(w)
    assert min(widths)>0 and sum(widths)==schedule._cumulative(stop)
    assert neural._ticks(stop/10, DT)==stop and neural._ticks(stop/10, .5)==stop//5
    peaks = np.array([schedule.peak*(w/schedule.scale)/tus.REFERENCE_MS for w in widths])
    probe = SimpleNamespace(arrival_ticks=ticks,peaks=peaks,dt_ms=DT)
    tau = PARAMS['populations']['Lat_E_L'][8]
    raw = np.zeros((5,3,7))
    calls = lib.isolated(ticks.ctypes.data,peaks.ctypes.data,len(ticks),stop,DT,tau,raw.ctypes.data)
    assert 0<calls<=100000
    ref = sp._gate_stats(probe,0,stop,tau)
    sp._match(raw[0,0],ref,'independent input check')
    assert np.array_equal(raw[0,0,[0,3,4,5]],ref[[0,3,4,5]])
    fields = ports.port_endpoints(raw,SMALL,DT,stop/10)
    computed = fields['ex_interval_cv'][0]
    components = dict(arrivals=np.zeros((2,5,4,2)),delivered=np.zeros((3,5,3,7)))
    components['arrivals'][1,0,0]=raw[0,0,:2]
    components['delivered'][1]=raw
    split = sp.source_endpoints(components,SMALL,DT,stop/10)
    assert split['injected_ex_interval_cv'][0]==computed
    numerator = 2*(N*N+(N+1)**2)-(2*N+1)**2
    exact = math.sqrt(2*numerator)/(2*N+1)
    numerator_float = 2*raw[0,0,5]-raw[0,0,4]**2
    emit('native_gap',N=N,ticks=ticks.tolist(),period_hz=hz,duty_cycle=exposure.duty_cycle,
         stop_tick=stop,scalar_steps=calls,source_moments_match=True,original=raw[0,0].tolist(),
         stored_square_sum_error=int(raw[0,0,5])-(N*N+(N+1)**2),
         numerator_exact=numerator,numerator_binary64=numerator_float,cv= computed,
         cv_exact=exact,pass_cv=math.isclose(computed,exact,rel_tol=TOL,abs_tol=0.))


def contact(lib):
    path='purkinje_to_dn_inhibitory_nucleo_olivary'
    _,_,_,port,delay,_,u,rec,fac,x=PARAMS['scaffold_paths'][path]
    assert x==1 and rec>0 and u>0 and port=='IN'
    for peak in (.15,2*math.ulp(0.),math.ulp(0.)):
        assert neural._finite(peak) and 0<peak<=100
        count=ct.c_int()
        delivered=lib.first_contact(peak,x,ct.byref(count))
        meta=dict(peak_nS=peak,initial_u=.5,U=u,tau_rec_ms=rec,delay_ms=delay,initial_x=x,path_id=0)
        one=SimpleNamespace(cells=[0,1],edges=np.array([[0,1,0,round(delay/DT),1]]),
                            pathways=[meta],dt_ms=DT)
        expected=sp._counts(one,np.array([[1,0]]),0,40)[1,1]
        emit('first_plastic_contact',path=path,peak_hex=peak.hex(),delivered_hex=delivered.hex(),
             native_count=count.value,expected_count=expected,count_match=count.value==expected)


if __name__=='__main__':
    lib=compile_scalar(Path(sys.argv[1]))
    for n in (5,5000,47453132,47453133,50000000,100000000):
        interval(lib,n)
    contact(lib)
