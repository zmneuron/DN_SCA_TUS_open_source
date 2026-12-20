from pathlib import Path
from unittest.mock import patch
import ctypes as ct
import json, math, hashlib
import numpy as np
from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import neural as n
from dn_sca_tus.full_network.contract import verify_backend
root=Path("peer")
lib=ct.CDLL(str(root/"read_only_bridge.so"))
for fun,num in (("storage",2),("globals_native",2),("snapshot_native",3)):
    f=getattr(lib,fun)
    f.argtypes=[ct.c_void_p]*num
    f.restype=None
def read(net):
    p=np.zeros(9,np.uintp); g=np.zeros(10,np.float64)
    lib.storage(net._ctx,p.ctypes.data); lib.globals_native(net._ctx,g.ctypes.data)
    s=np.empty((2576,7)); d=np.empty((2576,6))
    lib.snapshot_native(net._ctx,s.ctypes.data,d.ctypes.data)
    dec=np.empty_like(d)
    for k in range(3):
        z=net.dt_ms/net._fp[:,7+k]
        dec[:,2*k]=[math.exp(-x) for x in z]
        dec[:,2*k+1]=z*dec[:,2*k]
    return dict(bound_to_python=(p==np.array([v.ctypes.data for v in net._native_buffers],dtype=np.uintp)).tolist(),
       globals=dict(zip(("N","paths","tick","slots","dt","stance","burst","decay","io_lambda","io_slope"),g.tolist())),
       V0_mismatches=int(np.sum(s[:,0]!=net._fp[:,10])),
       decay_mismatches=int(np.sum(d!=dec)))
manifest=build_default_manifest()
def cmd(t):
    return np.pi*np.array([0.,1.,1.,0.])+2*np.pi*t/500.,1.,np.full((4,4),.55),np.full(4,.65),np.full(4,.3)
base=n._library()
class Fixture:
    def __init__(self,kind): self.kind=kind
    def __getattr__(self,key): return getattr(base,key)
    def neural_new(self,*args):
        args=list(args)
        if self.kind=="detached_native_input":
            self.zeros=np.zeros(28)
            args[12]=self.zeros.ctypes.data
        if self.kind=="native_dt":
            args[3]=.05
        if self.kind in ("different_V0","different_tau"):
            f=np.ctypeslib.as_array((ct.c_double*(2576*13)).from_address(args[7])).reshape(-1,13)
            col=10 if self.kind=="different_V0" else 7
            old=f[2400:2528,col].copy()
            f[2400:2528,col]=-50.1 if col==10 else .3
            ctx=base.neural_new(*args)
            f[2400:2528,col]=old
            return ctx
        return base.neural_new(*args)
    def neural_set_stance(self,ctx,frac,burst):
        return base.neural_set_stance(ctx,0. if self.kind=="harmonic" else frac,0 if self.kind=="burst" else burst)
    def neural_advance(self,*args):
        args=list(args)
        if self.kind=="dropped_engagement": args[3]=0.
        if self.kind=="lost_native_step" and args[1]==1 and not getattr(self,'done',False):
            self.done=True
            return 1
        return base.neural_advance(*args)
out={}
for label in ["baseline","detached_native_input","harmonic","burst","different_V0","different_tau","native_dt","dropped_engagement","lost_native_step"]:
    fixture=Fixture(label)
    rec={}
    orig=n.NeuralCircuit.__init__
    def wrapped(self,*args,**kwargs):
        orig(self,*args,**kwargs)
        rec.update(read(self))
    try:
        with patch.object(n,'_library',lambda:fixture),patch.object(n.NeuralCircuit,'__init__',wrapped):
            r,raw=FullNetworkRunner(manifest,seed=5).run_raw("H_sham",duration_ms=35.,input_provider=cmd,input_sampling="neural_step",record_motor=True)
        rec.update(status="accepted",receipt_graph=r.graph,command_sha256=r.command_clock["expanded_sha256"],
            events_sha256=r.spike_sha256,units_sha256=r.motor_output["units_sha256"],mn_count=r.motor_output["spike_count"],
            verified_from_raster=r.motor_output["verified_from_raster"],spikes=r.n_spikes)
        np.savez_compressed(root/(label+".npz"),times=raw["spike_times"],gids=raw["spike_ids"],units=raw["motor_units"])
    except Exception as e:
        rec.update(status="rejected",reason=repr(e))
    out[label]=rec
    print(label,rec.get("status"),rec.get("mn_count"),rec.get("spikes"),rec.get("reason"),flush=True)
for label,kwargs in [("default",{}),("custom_stance",{"stance_fraction":0.}),("custom_burst",{"swing_burst":False})]:
    net=n.NeuralCircuit(seed=5,**kwargs)
    try:
        ack=verify_backend(manifest,net,{})
        out["direct_constructor_"+label]={"verified":ack["verified"],"same_verified_graph":ack==out["baseline"]["receipt_graph"],**read(net)}
    finally: net.close()
net=n.NeuralCircuit(seed=5)
try:
    net._native_addresses=net._native_addresses[:6]
    net._input=net._input.copy()
    ack=verify_backend(manifest,net,{})
    out["truncated_addresses"]={"addresses":len(net._native_addresses),"reported_verified_buffers":ack["verified_native_buffers"],"verified":ack["verified"]}
finally: net.close()
net=n.NeuralCircuit(seed=5)
try:
    net.advance(*cmd(0))
    ack=verify_backend(manifest,net,{})
    out["already_advanced"]={"ticks":net._tick,"verified":ack["verified"]}
finally: net.close()
(root/"native_probe.json").write_text(json.dumps(out,indent=2))
