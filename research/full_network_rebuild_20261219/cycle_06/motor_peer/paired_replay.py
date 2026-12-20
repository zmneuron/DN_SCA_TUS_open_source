import json, pathlib, hashlib
from dataclasses import asdict
import numpy as np
from dn_sca_tus.full_network import FullNetworkRunner, DiseaseProfile,build_default_manifest
folder=pathlib.Path("research/full_network_rebuild_20261219/cycle_06/motor_paths_01")
output=pathlib.Path("peer/paired_replay")
output.mkdir()
def position(t):
    return np.pi*np.array([0.,1.,1.,0.])+2*np.pi*t/500.,1.,np.zeros((4,4)),np.zeros(4)
m=build_default_manifest()
results={}
for cut in ("intact","Lat_to_VL","CFA_L5_to_SpIN"):
    for seed in (5,20261219,20261220):
        for bias in (185,250):
            name=f"{cut}_{seed}_{bias}"
            org=json.loads((folder/(name+'.json')).read_text())
            profile=DiseaseProfile("Lat_bias_probe", {} if cut=="intact" else {cut:0.}, "hypothesis", {"Lat_E_L":{"bias_pA":bias}})
            r=FullNetworkRunner(m,seed=seed,dt_ms=.1,exchange_ms=.5,disease_profiles={"SCA_unspecified":profile})
            receipt,raw=r.run_raw("D_sham",duration_ms=500,input_provider=position,input_sampling="exchange_hold",record_motor=True)
            ev=np.column_stack((np.rint(raw['spike_times']/.1),raw['spike_ids'])).astype('<i4')
            rec=asdict(receipt)
            old=np.load(folder/(name+'.npz'))['events']
            mismatch=[k for k,v in org.items() if rec.get(k)!=v]
            differences={"receipt_old_keys_mismatch":mismatch, "raster_exact":bool(np.array_equal(old,ev)),
               "output_sha":receipt.spike_sha256,"units_sha":receipt.motor_output["units_sha256"],
               "input_expanded_sha":receipt.command_clock["expanded_sha256"]}
            results[name]=differences
            np.savez_compressed(output/(name+'.npz'),events=ev,units=raw['motor_units'])
            (output/(name+'.json')).write_text(json.dumps(rec,indent=2))
            print(name,differences["raster_exact"],mismatch,flush=True)
pathlib.Path("peer/replay_check.json").write_text(json.dumps(results,indent=2))
