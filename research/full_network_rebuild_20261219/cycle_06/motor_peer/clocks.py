"""Distinct signed commands, exact GID/time labels and independent delivery reconstruction."""
from pathlib import Path
import numpy as np, json, hashlib
from dn_sca_tus.full_network import FullNetworkRunner,build_default_manifest
from dn_sca_tus.full_network.backend.neural import NeuralCircuit
from dn_sca_tus.full_network.motor import MotorRecorder,causal_motor_handoff
from dn_sca_tus.full_network.contract import verify_backend
out=Path('peer')
meta={}
m=build_default_manifest()
def write():
    (out/'clocks.json').write_text(json.dumps(meta,indent=2))
# All units have distinct initial voltages, gain groups, or encoder phases.
net=NeuralCircuit(seed=5)
try:
    verify_backend(m,net,{})
    phase=np.array([.17,.67,.8,.91])*2*np.pi-.35
    spindle=np.arange(1,17).reshape(4,4)/17
    load=np.array([.85,.5,.025,.6]);shear=np.array([.4,-.3,.8,-.7])
    stim=(phase,.72,spindle,load,shear)
    before=np.array([net.state(i).get('V_mV',net.state(i).get('encoder_phase_cycles')) for i in range(2400,2576)])
    pools=net.advance(*stim,neural_steps=1)
    after=np.array([net.state(i).get('V_mV',net.state(i).get('encoder_phase_cycles')) for i in range(2400,2576)])
    expected=before.copy()
    cyc=[.17,.67,.8,.91]
    muscle=np.array([[max(0,1-2*u/.78),max(0,2*u/.78-1),0,1] if u<.78 else [1,0,1,0] for u in cyc])
    for l in range(4):
        for j in range(4):
            for k in range(8):
                i=32*l+8*j+k
                v=before[i]
                candidate=v+.1/200*(10*(-70-v)+190+3.5-k+210*.72*muscle[l,j])
                expected[i]=candidate if candidate< -50 else -65.
            expected[128+8*l+2*j:130+8*l+2*j]=(before[128+8*l+2*j:130+8*l+2*j]+.1*(6+130*spindle[l,j])/1000)%1.
        for pol,sign in enumerate((1,-1)):
            i=160+4*l+2*pol
            expected[i:i+2]=(before[i:i+2]+.1*(1+140*np.clip(load[l]+sign*.5*shear[l],0,1))/1000)%1.
    meta['one_step']={p:float(np.max(np.abs(expected[left:right]-after[left:right]))) for p,left,right in [('MN',0,128),('Ia',128,160),('Skin',160,176)]}
    np.savez_compressed(out/'one_step.npz',before=before,expected=expected,after=after,phase=phase,spindle=spindle,load=load,shear=shear)
    write()
finally:net.close()
# All 128 MN units, one unique emission tick per GID, source order deliberately scrambled.
n=150
schedule=np.full(n,-1,dtype=int)
schedule[np.r_[0:126,128,149]]=2400+np.arange(128)*53%128
expected=np.zeros((n,4,4,8),dtype=np.int32)
for i,g in enumerate(schedule):
    if g>=0:
        local=g-2400
        expected[i,local//32,(local%32)//8,local%8]=1
meta['deliberate_single_units']=[]
for steps in [1,3,5,15]:
    args={'MN':{'init_mV':-65.,'bias_pA':0.,'oscillator_gain_pA':0.}}
    syn={'SpIN_to_MN':0.}
    net=NeuralCircuit(seed=5,exchange_ms=steps*.1,overrides=syn,intrinsic_overrides=args)
    try:
        verify_backend(m,net,syn,intrinsic_overrides=args)
        rec=MotorRecorder(n//steps,steps,True)
        units=[]
        for i,gid in enumerate(schedule):
            vec=np.zeros(2576)
            if gid>=0:vec[gid]=50000.
            pools=net.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4),neural_steps=1,dc_pA=vec)
            u=net.recent_motor_unit_counts
            rec.consume(pools,u,1)
            units.append(u)
            if (i+1)%steps==0: rec.complete(i//steps)
        t,g=net.spikes()
        ev=np.column_stack((np.rint(t/.1),g)).astype('<i4')
        mn=ev[(g>=2400)&(g<2528)]
        rep=rec.receipt(ev,np.arange(2400,2528),.1*steps)
        truth=np.column_stack((np.where(schedule>=0)[0]+1,schedule[schedule>=0]))
        row=dict(span=steps,events=len(mn),ticks_mapped=bool(np.array_equal(mn,truth)),units=bool(np.array_equal(units,expected)),first=mn[0].tolist(),last=mn[-1].tolist())
        exp_blocks=expected.reshape(-1,steps,4,4,8).sum(axis=1)
        row['native_blocks']=bool(np.array_equal(rec.rows,exp_blocks))
        for lag in [0,1,2,5,n]:
            a,b=causal_motor_handoff(rec.rows,block_ms=.1*steps,additional_delay_ms=.1*steps*lag)
            matched=0
            for tick,gid in truth:
                delivery=((tick+steps-1)//steps)+lag
                local=gid-2400
                h=np.array([x for x in np.where(a.reshape(len(a),128)[:,local])[0]])
                tail=np.where(b.reshape(len(b),128)[:,local])[0]
                if delivery<len(a):matched+=int(h.tolist()==[delivery] and not len(tail))
                else:matched+=int(not len(h) and tail.tolist()==[(tick-1)//steps-(len(a)-len(b))])
            row['delay_'+str(lag)]=matched
        np.savez_compressed(out/f'tags_{steps}.npz',events=ev,unit_tick=np.array(units),unit_block=rec.rows,schedule=schedule)
        meta['deliberate_single_units'].append(row);write()
    finally:net.close()
# Nontrivial command with all channels changing. Different dt is not an invariance claim.
meta['cross_blocks']=[]
for dt in (.1,.05,.025):
    nt=round(30/dt)
    rng=np.random.default_rng(713)
    commands=rng.uniform(0.,1.,size=(nt,29))
    commands[:,:4]=(commands[:,:4]-.5)*4*np.pi
    commands[:,24:28]=commands[:,24:28]*2-1
    for steps in [1,3,5,15]:
        times=[]
        def source(t):
            times.append(t)
            line=commands[round(t/dt)]
            return line[:4],line[28],line[4:20].reshape(4,4),line[20:24],line[24:28]
        runner=FullNetworkRunner(m,seed=5,dt_ms=dt,exchange_ms=steps*dt)
        r,raw=runner.run_raw("H_sham",duration_ms=30.,input_provider=source,input_sampling="neural_step",record_motor=True,record_inputs=True)
        ev=np.column_stack((np.rint(raw['spike_times']/dt),raw['spike_ids'])).astype('<i4')
        if steps==1:
            first=(ev,raw['motor_units'],raw['port_stats'],r.terminal_dose)
        row=dict(dt=dt,block_steps=steps,callback_exact=bool(np.array_equal(times,np.arange(nt)*dt)),digest_exact=r.command_clock['expanded_sha256']==hashlib.sha256(commands.astype('<f8').tobytes()).hexdigest(),same_events=bool(np.array_equal(first[0],ev)),same_units=bool(np.array_equal(first[1].reshape(-1,steps,4,4,8).sum(axis=1),raw['motor_units'])),same_ports=bool(np.array_equal(first[2],raw['port_stats'])),same_terminal=first[3]==r.terminal_dose,mn_spikes=r.motor_output['spike_count'])
        np.savez_compressed(out/f'random_{round(1000*dt)}_{steps}.npz',commands=commands,events=ev,ports=raw['port_stats'],units=raw['motor_units'])
        meta['cross_blocks'].append(row);write()
print(json.dumps(meta,indent=2))
