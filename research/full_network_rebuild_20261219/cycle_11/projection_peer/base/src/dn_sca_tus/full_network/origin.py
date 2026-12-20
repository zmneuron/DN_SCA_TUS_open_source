"""Source binding for development files. Holdout input access is a separate operation."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .cohort import Registry, Sample, _key


@dataclass(frozen=True)
class RegisteredSource:
    path: Path
    registry: Registry
    sample_id: str

    def sample(self, modality: str) -> Sample:
        if type(self.registry) is not Registry:
            raise ValueError("shared registry required")
        sample = self.registry.resolve(self.sample_id)
        owner = self.registry.cohort.resolve(sample.animal_id)
        action = {"train": "fit", "calibration": "calibrate"}.get(owner.split)
        if not action:
            raise ValueError("data access forbidden for this split")
        self.registry.authorize(action, [self.sample_id])
        if sample.modality != modality or sample.preparation not in {"terminal_slice", "in_vivo", "ex_vivo"}:
            raise ValueError("incompatible source modality or preparation")
        return sample

    def read(self, modality: str) -> bytes:
        # No filesystem open until the sample, split and prospective access are checked.
        sample = self.sample(modality)
        try:
            payload = self.path.read_bytes()
        except OSError as exc:
            raise ValueError("registered original is unavailable") from exc
        if sha256(payload).hexdigest() != sample.source_sha256:
            raise ValueError("registered original digest mismatch")
        return payload

    def check_cell(self, modality, animal_id, cell_id, receptor, evidence_label, preparation):
        sample = self.sample(modality)
        if (animal_id != sample.animal_id or _key(cell_id) != _key(sample.unit_id)
                or receptor != sample.component or evidence_label != sample.evidence_label
                or preparation != sample.preparation):
            raise ValueError("recording conflicts with the registered animal, cell or modality")
        return sample.unit_id


def bind(path, registry, sample_id, animal_splits):
    if registry is None and sample_id is None:
        return None
    if (type(registry) is not Registry or not sample_id or
            (animal_splits is not None and animal_splits != registry.cohort)):
        raise ValueError("sample ID and a single shared registry required")
    return RegisteredSource(Path(path).absolute(), registry, sample_id)
