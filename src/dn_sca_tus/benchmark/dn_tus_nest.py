from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path

import numpy as np
import yaml

from ..paths import package_root
from ..stimulation.dn_tus_protocol import load_dn_stimulation_protocol
from .dn_tus_calibration import IStimAdapter
from .dn_tus_metrics import windowed_response_metrics
from .protocols import _install_model_module, _normalized_constants


def build_dn_tus_nest_simulator(
    cell_type: str,
    protocol_asset: Path,
) -> Callable[[IStimAdapter], Mapping[str, float]]:
    root = package_root()
    config = yaml.safe_load((root / "models/mainline/normal_v2.yaml").read_text(encoding="utf-8"))
    params = json.loads((root / "models/mainline/normal_v2_parameters.json").read_text(encoding="utf-8"))
    protocol = load_dn_stimulation_protocol(protocol_asset, verify_assets=False)
    cell_model = config["simulations"]["nest_basal_activity"]["cell_models"][cell_type]

    def simulate(adapter: IStimAdapter) -> Mapping[str, float]:
        import nest

        if adapter.cell_type != cell_type:
            raise ValueError("DN-TUS adapter cell type does not match simulator")
        nest.ResetKernel()
        _install_model_module(nest)
        nest.resolution = 0.1
        constants = _normalized_constants(nest, cell_model["model"], dict(cell_model["constants"]))
        constants["I_e"] = float(params["params"][f"I_e__{cell_type}"])
        cell = nest.Create(cell_model["model"], params=constants)
        recorder = nest.Create("spike_recorder")
        during_start, during_stop = protocol.windows_ms["during"]
        post_start, post_stop = protocol.windows_ms["post"]
        times = [float(during_start), float(during_stop)]
        values = [float(adapter.during_current_pa), float(adapter.post_current_pa)]
        if abs(adapter.post_current_pa) > 1e-12 and adapter.post_decay_tau_ms > 0:
            for time_ms in np.linspace(post_start, post_stop, 17)[1:]:
                times.append(float(time_ms))
                values.append(
                    float(
                        adapter.post_current_pa
                        * np.exp(-(time_ms - post_start) / adapter.post_decay_tau_ms)
                    )
                )
        times.append(float(post_stop))
        values.append(0.0)
        generator = nest.Create(
            "step_current_generator",
            params={
                "amplitude_times": times,
                "amplitude_values": values,
                "start": 0.0,
                "stop": float(post_stop + 100.0),
            },
        )
        nest.Connect(generator, cell)
        nest.Connect(cell, recorder)
        nest.Simulate(float(post_stop))
        spike_times = np.asarray(recorder.events["times"], dtype=float)
        return windowed_response_metrics(
            spike_times,
            windows_ms=protocol.windows_ms,
            prf_hz=float(protocol.stimulation.prf_hz),
            # Formal benchmark output must preserve undefined metrics.  The
            # legacy non-strict mode remains available for archived fixtures.
            strict=True,
        )

    return simulate
