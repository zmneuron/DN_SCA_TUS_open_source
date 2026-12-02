"""Bounded development comparisons; read force-defined bouts on single identified rods."""
import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from model.body import Body
from model.neural import NeuralCircuit
from model.protocol import ContactTracker,LocomotorRhythm,base_speed,displacement


def support(contacts,rungs,slips,exchange):
    result=[]
    for i in range(4):
        c=contacts[:,i]
        pairs=np.flatnonzero(np.diff(np.r_[False,c,False].astype(int))).reshape(-1,2)
        bouts=[]
        for a,b in pairs:
            if (b-a-1)*exchange<2:continue
            if bouts and (a-bouts[-1][1])*exchange<8 and rungs[a,i]==rungs[bouts[-1][0],i]:
                bouts[-1][1]=b
            else:bouts.append([a,b])
        bounds=[x for x in bouts if x[0]>0 and x[1]<len(c)]
        median=lambda data: round(float(np.median(data)),3) if len(data) else None
        result.append({'cycles':len(bounds),'period_ms':median(np.diff([x[0]*exchange for x in bounds])),
                       'load_ms':median([(b-a)*exchange for a,b in bounds]),'duty':round(c.mean(),4),
                       'abs_tangent_slip_mm_s':median(np.abs(slips[c,i]))})
    return result


def run(task):
    label,seed,duty,pad,height,stiff,ndt,pdt,ex,amp,*options=task
    burst=bool(options[0]) if options else False
    extra=options[1] if len(options)>1 else {}
    cfg=json.loads((ROOT/'model/config/model.json').read_text())
    b=Body(pdt,{'pad_half_flat_m':pad*.001,'pivot_height_m':height*.001,'swing_stiffness_Nm_rad':stiff,**extra})
    net=NeuralCircuit(seed=seed,mode='MP',dt_ms=ndt,exchange_ms=ex,stance_fraction=duty,swing_burst=burst)
    phase=LocomotorRhythm(cfg,ex); contacts=[];rungs=[];slips=[];contact=ContactTracker(cfg,ex)
    tor=[]; x=[];z=[];sensors=[]; wheels=[];peak=0.;trig=None; td1=None; obs=b.observe(); prev=np.zeros((4,4),np.int32)
    for i in range(round(18000/ex)):
        t=i*ex;engage=base_speed(t,cfg)/cfg['nominal_speed_mm_s']
        new=net.advance(phase.angle,engage,obs['spindle'],obs['load'],obs['shear'])
        phase.advance(i,obs['contact'],engage,True,rung_id=obs['rung_id'])
        speed=base_speed(t+ex/2,cfg)
        if trig is not None:
            tau=t-trig['confirm_ms']
            speed-=1000*(displacement(tau+ex,amp,100)-displacement(tau,amp,100))/ex
        obs=b.advance(ex,prev,speed);prev=new.copy()
        if 11000<obs['time_ms']<=15000:
            contacts.append(obs['contact']);rungs.append(obs['rung_id']);slips.append(obs['slip_mm_s'])
            x.append(obs['x_mm']);z.append(obs['z_mm']);tor.append(obs['q_rad']);wheels.append(obs['wheel_mm'])
            peak=max(peak,obs['load_N'].max())
        e=contact.update(i+1,obs)
        if e and trig is None and obs['time_ms']>=16000 and len(contact.confirmed)>3:trig=e
        elif e and trig and td1 is None and (e['confirm_ms']-trig['confirm_ms'])<=1000:td1=e
    rr=support(np.array(contacts),np.array(rungs),np.array(slips),ex)
    err=td1['x_mm']-td1['wheel_mm']-(trig['rung']+2)*cfg['rung_pitch_mm'] if td1 else None
    return {'label':label,'seed':seed,'duty_cmd':duty,'flat_mm':pad,'height_mm':height,'k_shoulder':stiff,
            'burst':burst,'extra':extra,'amp':amp,'clock':[ndt,pdt,ex],'feet':rr,'td0':trig,'td1':td1,'error_mm':err,'peak_load_N':peak,
            'LF_x_bounds_mm':np.percentile(np.array(x)[:,0],[1,99]).tolist(),'LF_z_bounds_mm':np.percentile(np.array(z)[:,0],[1,99]).tolist(),
            'mean_wheel_mm_s':float((wheels[-1]-wheels[0])*1000/(4000-ex))}


def main():
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path);p.add_argument('--jobs',type=int,default=12)
    a=p.parse_args();cases=json.loads(a.input.read_text());out=[]
    with ProcessPoolExecutor(a.jobs) as pool:
        fut={pool.submit(run,case):case for case in cases}
        for done in as_completed(fut):
            row=done.result();out.append(row)
            print(row['label'],row['seed'],row['amp'],[(f['period_ms'],f['load_ms']) for f in row['feet']],row['error_mm'],flush=True)
    a.output.write_text(json.dumps(sorted(out,key=lambda r:(r['label'],r['seed'],r['amp'],r['clock'])),indent=2,allow_nan=False)+'\n')


if __name__=='__main__':main()
