"""Canonical pure-Python execution adapter for the isolated project."""
from __future__ import annotations

from typing import Mapping

from ..circuit import ReferenceNetwork


class ReferenceBackend:
    """Keep the formal execution path behind one small interface.

    BSB/NEST adapters may be added later only after they reproduce this
    reference path under the acceptance protocol.
    """

    def run(
        self,
        healthy: Mapping[str, object],
        sca: Mapping[str, object],
        tus: Mapping[str, object],
        *,
        condition: str,
        seed: int,
        dt_ms: float,
        duration_ms: float,
        tus_enabled: bool,
    ):
        return ReferenceNetwork(
            healthy,
            sca,
            tus,
            condition=condition,
            seed=seed,
            dt_ms=dt_ms,
            duration_ms=duration_ms,
            tus_enabled=tus_enabled,
        ).run()
