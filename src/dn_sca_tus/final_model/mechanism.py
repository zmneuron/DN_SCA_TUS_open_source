from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np

from .core import AdExParameters, ConductanceInput, SimulationConfig, compute_metrics, simulate_adex


@dataclass(frozen=True)
class MechanismResult:
    metrics: Mapping[str, Mapping[str, float]]
    delta_input: float
    delta_intrinsic: float
    delta_total: float
    interaction: float


def four_cell_exchange(
    healthy_input: ConductanceInput,
    diseased_input: ConductanceInput,
    healthy_parameters: AdExParameters,
    diseased_parameters: AdExParameters,
    config: SimulationConfig | None = None,
    *,
    metric: str = "isi_cv",
) -> MechanismResult:
    """Run the pre-specified four-cell input/intrinsic exchange.

    The same simulation configuration and random seed are used for all cells.
    A NaN metric is retained as NaN.  This function demonstrates a mechanism
    decomposition and cannot establish which mechanism is biologically true.
    """

    config = config or SimulationConfig()
    cases = {
        "DD": (diseased_input, diseased_parameters),
        "UD": (healthy_input, diseased_parameters),
        "DU": (diseased_input, healthy_parameters),
        "UU": (healthy_input, healthy_parameters),
    }
    metrics = {name: compute_metrics(simulate_adex(params, inp, config)) for name, (inp, params) in cases.items()}
    values = {name: float(metrics[name].get(metric, np.nan)) for name in cases}
    if any(not np.isfinite(value) for value in values.values()):
        deltas = (float("nan"),) * 4
    else:
        deltas = (
            values["UD"] - values["DD"],
            values["DU"] - values["DD"],
            values["UU"] - values["DD"],
            values["UU"] - values["UD"] - values["DU"] + values["DD"],
        )
    return MechanismResult(metrics, *deltas)
