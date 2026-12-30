"""Per-neuron mechanism state ownership.

The conductance producers are often configured by cell type, but their runtime
state must never be shared by all neurons of that type.  ``MechanismStateBank``
provides an explicit ownership boundary keyed by ``(run_id, neuron_id,
mechanism_id)``.  It is intentionally agnostic to the concrete state class so
the same contract can be used by fast, potassium, tonic-GABA and sensory
mechanisms.

This module records state identity and copy semantics only.  It does not imply
that any mechanism is biologically calibrated.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping
from dataclasses import dataclass
import math
from typing import Any


class MechanismStateBankError(ValueError):
    """Raised when state ownership or lifecycle invariants are violated."""


StateKey = tuple[str, str, str]


@dataclass
class PerGIDConductanceState:
    """Stateful transport value used by the optional per-GID replay path.

    This is an engineering state holder.  With ``tau_ms=None`` it reproduces
    a declared conductance target exactly while retaining one mutable state
    object per GID and mechanism.  A positive ``tau_ms`` applies an explicit
    first-order relaxation to the target.  The class carries no biological
    calibration and must not be interpreted as a fitted channel model.
    """

    value: float = 0.0
    tau_ms: float | None = None

    def __post_init__(self) -> None:
        self._validate_value(self.value, "value")
        if self.tau_ms is not None:
            self._validate_value(self.tau_ms, "tau_ms", positive=True)

    @staticmethod
    def _validate_value(value: object, label: str, *, positive: bool = False) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise MechanismStateBankError(f"{label} must be numeric")
        numeric = float(value)
        if not math.isfinite(numeric) or numeric < 0.0 or (positive and numeric <= 0.0):
            qualifier = "positive" if positive else "finite and non-negative"
            raise MechanismStateBankError(f"{label} must be {qualifier}")
        return numeric

    def step(self, target: object, dt_ms: object) -> float:
        target_value = self._validate_value(target, "target")
        dt = self._validate_value(dt_ms, "dt_ms", positive=True)
        if self.tau_ms is None:
            self.value = target_value
        else:
            # Exact solution of a held-target first-order relaxation.  Euler
            # can overshoot and alternate when a caller uses a coarse
            # engineering step such as dt=20 ms with tau=1 ms.  State-bank
            # values are conductances, so preserve the non-negative domain
            # without hiding an invalid target.
            self.value = target_value + (float(self.value) - target_value) * math.exp(
                -dt / float(self.tau_ms)
            )
            if not math.isfinite(self.value) or self.value < 0.0:
                raise MechanismStateBankError("relaxed conductance state became invalid")
        return float(self.value)

    def reset(self) -> None:
        self.value = 0.0


def _key(run_id: object, neuron_id: object, mechanism_id: object) -> StateKey:
    values = (run_id, neuron_id, mechanism_id)
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise MechanismStateBankError(
            "run_id, neuron_id and mechanism_id must be non-empty strings"
        )
    return tuple(value.strip() for value in values)  # type: ignore[return-value]


@dataclass(frozen=True)
class StateBankReceipt:
    """Small serializable summary used by run receipts."""

    state_count: int
    key_schema: str = "(run_id, neuron_id, mechanism_id)"


class MechanismStateBank:
    """Own one mutable state object per run, neuron and mechanism.

    ``register`` stores a deep copy of the supplied object.  This prevents a
    caller retaining a mutable object and silently changing the bank without
    going through the ownership API.  ``get`` returns the owned object for the
    simulation step, while ``snapshot`` and ``restore`` always deep-copy to
    prevent checkpoint aliasing.
    """

    def __init__(self) -> None:
        self._states: dict[StateKey, Any] = {}

    @staticmethod
    def make_key(run_id: object, neuron_id: object, mechanism_id: object) -> StateKey:
        return _key(run_id, neuron_id, mechanism_id)

    def register(
        self,
        run_id: object,
        neuron_id: object,
        mechanism_id: object,
        state: Any,
    ) -> Any:
        key = _key(run_id, neuron_id, mechanism_id)
        if state is None:
            raise MechanismStateBankError(f"state for {key} must not be None")
        if key in self._states:
            raise MechanismStateBankError(f"duplicate state registration for {key}")
        self._states[key] = copy.deepcopy(state)
        return self._states[key]

    def create(
        self,
        run_id: object,
        neuron_id: object,
        mechanism_id: object,
        factory: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        if not callable(factory):
            raise MechanismStateBankError("state factory must be callable")
        return self.register(run_id, neuron_id, mechanism_id, factory(*args, **kwargs))

    def initialize(
        self,
        run_id: object,
        neuron_id: object,
        mechanism_id: object,
        factory: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Taskbook-named alias for :meth:`create`.

        The alias makes the lifecycle explicit at call sites while retaining
        one implementation of duplicate-key and deep-copy validation.
        """
        return self.create(run_id, neuron_id, mechanism_id, factory, *args, **kwargs)

    def get(self, run_id: object, neuron_id: object, mechanism_id: object) -> Any:
        key = _key(run_id, neuron_id, mechanism_id)
        try:
            return self._states[key]
        except KeyError as exc:
            raise MechanismStateBankError(f"missing mechanism state for {key}") from exc

    def step(self, run_id: object, neuron_id: object, mechanism_id: object, *args: Any, **kwargs: Any) -> Any:
        state = self.get(run_id, neuron_id, mechanism_id)
        step_fn = getattr(state, "step", None)
        if not callable(step_fn):
            raise MechanismStateBankError(
                f"state for {_key(run_id, neuron_id, mechanism_id)} has no callable step"
            )
        return step_fn(*args, **kwargs)

    def advance(self, run_id: object, neuron_id: object, mechanism_id: object, *args: Any, **kwargs: Any) -> Any:
        """Taskbook-named alias for :meth:`step`."""
        return self.step(run_id, neuron_id, mechanism_id, *args, **kwargs)

    def reset(
        self,
        run_id: object | None = None,
        neuron_id: object | None = None,
        mechanism_id: object | None = None,
    ) -> None:
        supplied = (run_id, neuron_id, mechanism_id)
        if all(value is None for value in supplied):
            keys = tuple(self._states)
        elif all(isinstance(value, str) and value.strip() for value in supplied):
            keys = (_key(run_id, neuron_id, mechanism_id),)
        else:
            raise MechanismStateBankError(
                "reset requires all three key fields or no key fields"
            )
        for key in keys:
            state = self._states[key]
            reset_fn = getattr(state, "reset", None)
            if callable(reset_fn):
                reset_fn()
            elif hasattr(state, "fill") and callable(state.fill):
                state.fill(0)
            else:
                raise MechanismStateBankError(f"state for {key} has no reset operation")

    def snapshot(self) -> dict[StateKey, Any]:
        return copy.deepcopy(self._states)

    def restore(self, snapshot: Mapping[StateKey, Any]) -> None:
        if not isinstance(snapshot, Mapping):
            raise MechanismStateBankError("snapshot must be a mapping")
        restored: dict[StateKey, Any] = {}
        for raw_key, state in snapshot.items():
            if not isinstance(raw_key, tuple) or len(raw_key) != 3:
                raise MechanismStateBankError("snapshot keys must be (run_id, neuron_id, mechanism_id)")
            key = _key(*raw_key)
            if key in restored:
                raise MechanismStateBankError(f"duplicate state in snapshot for {key}")
            if state is None:
                raise MechanismStateBankError(f"snapshot state for {key} must not be None")
            restored[key] = copy.deepcopy(state)
        self._states = restored

    def keys(self) -> tuple[StateKey, ...]:
        return tuple(self._states)

    def __len__(self) -> int:
        return len(self._states)

    def receipt(self) -> dict[str, object]:
        return {
            "state_count": len(self),
            "key_schema": "(run_id, neuron_id, mechanism_id)",
            "state_objects_are_per_key": True,
        }
