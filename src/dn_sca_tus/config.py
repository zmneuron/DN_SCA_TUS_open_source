from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class Condition(str, Enum):
    NORMAL = "normal"
    SCA = "sca"
    HEALTHY_TUS = "healthy-tus"
    SCA_TUS_OVERLAY = "sca-tus-overlay"


class EvidenceLevel(str, Enum):
    VALIDATED = "validated"
    CANDIDATE = "candidate"
    HYPOTHESIS_ONLY = "hypothesis_only"
    PROXY = "proxy"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class RunSpec:
    model_id: str
    output_dir: Path
    n_runs: int = 1
    seed_base: int = 26040800
    dry_run: bool = False
    stimulation_config: Path | None = None
    stimulation: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.n_runs < 1:
            raise ValueError("n_runs must be >= 1")
        if self.seed_base < 0:
            raise ValueError("seed_base must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["output_dir"] = str(self.output_dir)
        if self.stimulation_config is not None:
            payload["stimulation_config"] = str(self.stimulation_config)
        return payload


@dataclass(frozen=True)
class ModelRegistryEntry:
    model_id: str
    title: str
    entrypoint: str
    evidence_level: EvidenceLevel
    biological_object: str
    mathematical_abstraction: str
    configuration: str | None
    assets: tuple[str, ...]
    default_seed_base: int
    outputs: tuple[str, ...]
    prohibited_claims: tuple[str, ...]
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def capabilities(self) -> tuple[str, ...]:
        values = self.raw.get("capabilities", [])
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError("Model capabilities must be an explicit list of names")
        return tuple(values)


@dataclass(frozen=True)
class RunManifest:
    run_id: str
    model_id: str
    started_at_utc: str
    completed_at_utc: str | None
    status: str
    resolved_config: dict[str, Any]
    software_versions: dict[str, str]
    input_hashes: dict[str, str]
    output_hashes: dict[str, str]
