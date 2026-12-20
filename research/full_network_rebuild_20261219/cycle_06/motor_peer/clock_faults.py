"""Exploratory cases after the main review. One omitted step, masked input and within-block time precision."""
from pathlib import Path
from unittest.mock import patch
import ctypes as ct
import json
import numpy as np
from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import neural as n
from dn_sca_tus.full_network.motor import MotorRecorder
out=Path('peer')
base=n._library()
bridge=ct.CDLL(str(out/'read_only_bridge.so'))
bridge.globals_native.argtypes=[ct.c_void_p,ct.c_void_p]
bridge.globals_native.restype=None
class Fixture:
    def __init__(self,skip):
        self.times=[]
        self.skip=skip
    def __getattr__(self,key):
        return getattr(base,key)
    def neural_advance(self,*args):
        result=1 if len(self.times)==self.skip else base.neural_advance(*args)
        values=np.zeros(10)
        bridge.globals_native(args[0],values.ctypes.data)
        self.times.append(int(values[2]))
        return result
def probe(skip=-1,masked=False):
    relay=Fixture(skip)
    def inputs(t):
        load=np.ones(4)
        if masked:load=np.ma.masked_array(load,mask=[True,True,True,True])
        return np.zeros(4),0.,np.zeros((4,4)),load
    try:
        with patch.object(n,'_library',lambda:relay):
            r,raw=FullNetworkRunner(build_default_manifest(),seed=5).run_raw('H_sham',duration_ms=2.,input_sampling='neural_step',input_provider=inputs,record_motor=True)
        return dict(accepted=True,native_tick_history=relay.times,declared_ticks=r.command_clock["ticks"],
            input=r.command_clock["expanded_sha256"],raster=r.spike_sha256,verified_from_raster=r.motor_output["verified_from_raster"],
            mn_spikes=r.motor_output['spike_count'],n_spikes=r.n_spikes)
    except Exception as e:
        return dict(accepted=False,reason=repr(e),native_tick_history=relay.times)
def temporal():
    m=MotorRecorder(1,5,True)
    units=np.zeros((4,4,8),int)
    for tick in range(1,6):
        units[0,0,0]=int(tick==1)
        m.consume(units.sum(axis=-1),units,1)
    m.complete(0)
    return m.receipt(np.array([[5,2400]],np.int32),np.arange(2400,2528),.5)['verified_from_raster']
results={"baseline":probe(),"last_native_step_dropped":probe(skip=19),"masked_load":probe(masked=True),
    "tick_1_relocated_to_5_in_same_block_verified":temporal()}
print(json.dumps(results,indent=2))
(out/'clock_faults.json').write_text(json.dumps(results,indent=2))
