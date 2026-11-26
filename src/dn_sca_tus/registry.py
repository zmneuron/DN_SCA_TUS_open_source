from __future__ import annotations

from typing import Any

import yaml

from .config import EvidenceLevel, ModelRegistryEntry
from .paths import registry_path


def load_registry() -> dict[str, ModelRegistryEntry]:
    payload = yaml.safe_load(registry_path().read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), dict):
        raise ValueError("model_registry.yaml must contain a models mapping")
    entries: dict[str, ModelRegistryEntry] = {}
    for model_id, raw in payload["models"].items():
        if not isinstance(raw, dict):
            raise TypeError(f"Registry entry {model_id} must be a mapping")
        entries[model_id] = ModelRegistryEntry(
            model_id=model_id,
            title=str(raw["title"]),
            entrypoint=str(raw["entrypoint"]),
            evidence_level=EvidenceLevel(str(raw["evidence_level"])),
            biological_object=str(raw["biological_object"]),
            mathematical_abstraction=str(raw["mathematical_abstraction"]),
            configuration=raw.get("configuration"),
            assets=tuple(raw.get("assets", [])),
            default_seed_base=int(raw.get("default_seed_base", 26040800)),
            outputs=tuple(raw.get("outputs", [])),
            prohibited_claims=tuple(raw.get("prohibited_claims", [])),
            raw=dict(raw),
        )
    return entries


def get_model(model_id: str) -> ModelRegistryEntry:
    entries = load_registry()
    try:
        return entries[model_id]
    except KeyError as exc:
        raise KeyError(f"Unknown model {model_id!r}; available={sorted(entries)}") from exc


def registry_payload() -> dict[str, Any]:
    return yaml.safe_load(registry_path().read_text(encoding="utf-8"))

