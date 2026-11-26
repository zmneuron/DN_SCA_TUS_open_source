"""Real NEST responses for zero-ultrasound diagnostics, without biological pass flags."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
import yaml

from ..assets import sha256_file
from ..paths import package_root
from .metrics import spike_train_metrics, pause_transfer_metrics
from .protocols import _install_model_module


@dataclass(frozen=True)
class PhysiologyAssets:
    configuration: Path
    parameters: Path

    @classmethod
    def normal_v2(cls):
        root = package_root()
        return cls(root / "models/mainline/normal_v2.yaml", root / "models/mainline/normal_v2_parameters.json")

    def load(self):
        return (yaml.safe_load(self.configuration.read_text())["simulations"]["nest_basal_activity"],
                json.loads(self.parameters.read_text())["params"])

    def provenance(self):
        return {"configuration": str(self.configuration.resolve()), "configuration_sha256": sha256_file(self.configuration),
                "parameters": str(self.parameters.resolve()), "parameters_sha256": sha256_file(self.parameters)}


def _cell(assets: PhysiologyAssets, cell_type: str, *, dt_ms: float, seed: int, overrides: dict | None = None,
          extra_recordables: tuple[str, ...] = ()):
    import nest
    nest.set_verbosity("M_ERROR")
    simulation, parameters = assets.load()
    model = simulation["cell_models"][cell_type]
    nest.ResetKernel(); _install_model_module(nest)
    nest.SetKernelStatus({"resolution": dt_ms, "rng_seed": seed, "local_num_threads": 1})
    defaults = nest.GetDefaults(model["model"])
    constants = dict(model["constants"])
    # Metadata carried by BSB, rather than NEST neuron parameters.
    metadata_keys = {"t_ref_abs"}
    unsupported = set(constants) - set(defaults) - metadata_keys
    if unsupported:
        raise ValueError(f"Unsupported neuron constants: {sorted(unsupported)}")
    constants = {k:v for k,v in constants.items() if k in defaults}
    constants["I_e"] = parameters[f"I_e__{cell_type}"]
    prefix = f"cell__{cell_type}__"
    constants.update({key[len(prefix):]: value for key,value in parameters.items() if key.startswith(prefix)})
    constants.update(overrides or {})
    cell = nest.Create(model["model"], params=constants)
    recorder = nest.Create("spike_recorder"); nest.Connect(cell, recorder)
    record_from = list(dict.fromkeys(["V_m", "I_syn", "I_AHP", "Ca_real", *extra_recordables]))
    missing = set(record_from) - set(defaults["recordables"])
    if missing:
        raise ValueError(f"Unavailable NEST state variables: {sorted(missing)}")
    meter = nest.Create("multimeter", params={"interval":dt_ms,"record_from":record_from})
    nest.Connect(meter, cell)
    return nest, cell, recorder, meter, simulation, parameters


def _result(assets, cell, recorder, meter, **extra):
    traces = {key:np.asarray(value) for key,value in meter.events.items()}
    return {"response_origin":"simulated_postsynaptic_or_intrinsic_response",
            "evidence_level":"unvalidated_diagnostic", "source_assets":assets.provenance(),
            "spikes_ms":np.asarray(recorder.events["times"]), "traces":traces,
            "effective_parameters":{key:cell.get(key) for key in ("I_e","g_Ca_T","g_AHP","tau_syn2")}, **extra}


def intrinsic_response(cell_type: str, *, current_delta_pA=0., duration_ms=3000., transient_ms=500.,
                       dt_ms=.1, seed=261011, assets: PhysiologyAssets | None = None, overrides=None):
    assets = assets or PhysiologyAssets.normal_v2()
    nest, cell, spikes, meter, _, _ = _cell(assets,cell_type,dt_ms=dt_ms,seed=seed,overrides=overrides)
    cell.set({"I_e":float(cell.get("I_e"))+float(current_delta_pA)})
    nest.Simulate(duration_ms)
    return _result(assets,cell,spikes,meter,cell_type=cell_type,current_delta_pA=current_delta_pA,
                   metrics=spike_train_metrics(spikes.events["times"],start_ms=transient_ms,stop_ms=duration_ms))


def rebound_response(cell_type: str, protocol: dict, *, dt_ms=.1, seed=261011, assets: PhysiologyAssets | None = None):
    from .protocols import validate_rebound_windows
    validate_rebound_windows(protocol)
    assets=assets or PhysiologyAssets.normal_v2()
    nest,cell,spikes,meter,_,_=_cell(assets,cell_type,dt_ms=dt_ms,seed=seed)
    amplitude=float(protocol.get("io_inhibitory_current_pA",-300.) if cell_type=="io" else protocol["inhibitory_current_pA"])
    generator=nest.Create("dc_generator",params={"amplitude":amplitude,
        "start":float(protocol["inhibition_ms"][0]),"stop":float(protocol["inhibition_ms"][1])})
    nest.Connect(generator,cell,syn_spec={"delay":dt_ms})
    windows={key:[float(x)+dt_ms for x in protocol[key]] for key in ("baseline_ms","inhibition_ms","early_recovery_ms","late_recovery_ms")}
    nest.Simulate(windows["late_recovery_ms"][1])
    metrics={key.replace("_ms","_rate_hz"):spike_train_metrics(spikes.events["times"],start_ms=bounds[0],stop_ms=bounds[1])["rate_hz"] for key,bounds in windows.items()}
    baseline=metrics["baseline_rate_hz"]
    metrics["rebound_ratio"]=metrics["early_recovery_rate_hz"]/baseline if baseline>0 else float("nan")
    return _result(assets,cell,spikes,meter,cell_type=cell_type,metrics=metrics,effective_windows_ms=windows,
                   source_protocol=protocol,current_pA=amplitude,current_transport_delay_ms=dt_ms)


def _connect(nest, source, cell, synapse: dict, weight: float):
    spec = dict(synapse)
    spec["synapse_model"] = spec.pop("model")
    spec["weight"] = float(weight)
    nest.Connect(source, cell, syn_spec=spec)
    return spec


def _spike_source(nest, times, dt_ms):
    generator = nest.Create("spike_generator", params={"spike_times":list(times)})
    relay = nest.Create("parrot_neuron")
    nest.Connect(generator, relay, syn_spec={"delay":dt_ms})
    return relay


def synapse_response(connection_name: str, cell_type: str, *, event_times_ms=(100.,150.),
                     duration_ms=300., dt_ms=.1, seed=261011, assets: PhysiologyAssets | None = None,
                     synapse_overrides=None):
    assets = assets or PhysiologyAssets.normal_v2()
    nest, cell, spikes, meter, simulation, parameters = _cell(assets,cell_type,dt_ms=dt_ms,seed=seed)
    source = _spike_source(nest, event_times_ms, dt_ms)
    applied = []
    for original in simulation["connection_models"][connection_name]["synapses"]:
        synapse = {**original, **(synapse_overrides or {})}
        weight = synapse.get("weight") if synapse_overrides and "weight" in synapse_overrides else parameters.get(f"w__{connection_name}",synapse["weight"])
        applied.append(_connect(nest,source,cell,synapse,weight))
    nest.Simulate(duration_ms)
    result = _result(assets,cell,spikes,meter,connection_name=connection_name,cell_type=cell_type,
                     input_times_ms=list(event_times_ms),input_relay_delay_ms=dt_ms,synapses=applied)
    current = result["traces"]["I_syn"]
    result["metrics"] = {"minimum_synaptic_current_pA":float(np.min(current)),
                         "maximum_synaptic_current_pA":float(np.max(current)),
                         "charge_pA_ms":float(np.trapz(current,result["traces"]["times"]))}
    # A single-receptor trace permits a conductance estimate at the actual Vm.
    receptors = {s["receptor_type"] for s in applied}
    if len(receptors)==1:
        driving = float(cell.get(f"E_rev{next(iter(receptors))}")) - result["traces"]["V_m"]
        safe = np.abs(driving)>1e-6
        conductance = current[safe]/driving[safe]
        result["metrics"].update({"minimum_conductance_nS":float(np.min(conductance)),
                                   "maximum_conductance_nS":float(np.max(conductance))})
    return result


def matched_pc_inputs(*, seed=261011, n_pc=20, synchrony=0., jitter_ms=0., pause_start_ms=500.,
                      pause_ms=50., duration_ms=1000., dt_ms=.1):
    """Match per-input event counts; report timing changes rather than hiding them."""
    if not np.isfinite([synchrony,jitter_ms,pause_start_ms,pause_ms,duration_ms,dt_ms]).all():
        raise ValueError("Finite input protocol values required")
    if not (n_pc>=1 and 0<=synchrony<=1 and jitter_ms>=0 and dt_ms>0 and 0<=pause_start_ms<pause_start_ms+pause_ms<duration_ms):
        raise ValueError("Invalid PC input timing parameters")
    ticks=np.arange(1,int(duration_ms/dt_ms))
    available=ticks[(ticks*dt_ms<pause_start_ms)|(ticks*dt_ms>=pause_start_ms+pause_ms)]
    count=int(duration_ms/20.)
    if len(available)<count:
        raise ValueError("Time grid cannot represent the requested per-PC event count")
    rng=np.random.default_rng(seed); trains=[]
    for i in range(n_pc):
        phase=10. if i < round(n_pc*synchrony) else rng.uniform(1.,19.)
        times=np.arange(phase,duration_ms,20.)
        if jitter_ms: times += rng.normal(0,jitter_ms,len(times))
        times=np.clip(np.round(times/dt_ms)*dt_ms,dt_ms,duration_ms-dt_ms)
        invalid=(times>=pause_start_ms)&(times<pause_start_ms+pause_ms)
        times=times[~invalid]
        times=np.unique(times)
        # Fill missing events outside the pause, keeping exactly 50/second per PC.
        if len(times)<count:
            free=np.setdiff1d(available,np.rint(times/dt_ms).astype(int))
            times=np.append(times,rng.choice(free,count-len(times),replace=False)*dt_ms)
        trains.append(np.sort(times))
    return trains


def pc_timing_response(cell_type="dn_excitatory_glutamatergic", *, seed=261011, synchrony=0., jitter_ms=0.,
                       pause_ms=50., connection_off=False, dt_ms=.1, assets: PhysiologyAssets | None = None):
    assets=assets or PhysiologyAssets.normal_v2()
    nest, cell, spikes, meter, simulation, parameters = _cell(assets,cell_type,dt_ms=dt_ms,seed=seed)
    name=f"purkinje_to_{cell_type}"
    trains=matched_pc_inputs(seed=seed,synchrony=synchrony,jitter_ms=jitter_ms,pause_ms=pause_ms,dt_ms=dt_ms)
    applied=[]
    for times in trains:
        source=_spike_source(nest,times,dt_ms)
        for spec in simulation["connection_models"][name]["synapses"]:
            weight=0. if connection_off else parameters.get(f"w__{name}",spec["weight"])
            applied.append(_connect(nest,source,cell,spec,weight))
    nest.Simulate(1000.)
    latency=float(applied[0]["delay"])+dt_ms
    metrics=spike_train_metrics(spikes.events["times"],start_ms=100.,stop_ms=1000.)
    metrics.update(pause_transfer_metrics(spikes.events["times"],pause_start_ms=500.+latency,pause_stop_ms=500.+pause_ms+latency))
    return _result(assets,cell,spikes,meter,cell_type=cell_type,metrics=metrics,
                    input_trains_ms=[x.tolist() for x in trains],
                    input_event_counts=[len(x) for x in trains],input_isi_cv=[float(np.std(np.diff(x))/np.mean(np.diff(x))) for x in trains],
                    connection_off=connection_off,synchrony=synchrony,jitter_ms=jitter_ms,pause_ms=pause_ms,
                    pause_reference="PC generator event plus actual synaptic delay",
                    boundary="Single-DN input probe; matched per-PC rate, not identical ISI distributions or full-network causal validation")


def save_response(response: dict, output: Path):
    output.mkdir(parents=True,exist_ok=True)
    arrays={**response["traces"],"spikes_ms":response["spikes_ms"]}
    raw=output/"response.npz"; np.savez_compressed(raw,**arrays)
    summary={key:value for key,value in response.items() if key not in {"traces","spikes_ms"}}
    summary.update({"raw_response":str(raw.resolve()),"raw_sha256":sha256_file(raw)})
    (output/"response.json").write_text(json.dumps(summary,indent=2,allow_nan=True)+'\n')
    return summary
