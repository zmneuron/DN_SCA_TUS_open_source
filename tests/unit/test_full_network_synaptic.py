import numpy as np
import pytest

from dn_sca_tus.full_network import (
    event_times_for_replay,
    load_synaptic_events,
    split_synaptic_events,
    summarize_synaptic_events,
)


def _write_events(path):
    path.write_text(
        "animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor,source_label,evidence_label\n"
        "A01,E07,10.0,25,0.5,3.0,EPSC,unspecified,public-neighbor\n"
        "A01,E07,20.0,30,0.6,3.2,EPSC,unspecified,public-neighbor\n"
        "A01,E07,30.0,18,1.0,8.0,IPSC,unspecified,public-neighbor\n",
        encoding="utf-8",
    )


def test_synaptic_event_import_preserves_receptor_and_source(tmp_path):
    path = tmp_path / "events.csv"
    _write_events(path)
    table = load_synaptic_events(path, source_kind="fixture")
    assert table.animals == ("A01",)
    assert table.receptors == ("EPSC", "IPSC")
    assert np.allclose(event_times_for_replay(table, animal_id="A01", cell_id="E07", receptor="EPSC"), [10.0, 20.0])
    summary = summarize_synaptic_events(table)
    assert summary["claim_boundary"].startswith("Event labels do not identify")
    assert summary["rows"][0]["event_count"] == 2
    assert summary["rows"][0]["source_labels"] == ["measured_unspecified_source"]

    splits = split_synaptic_events(table, {"A01": "held_out"})
    assert tuple(splits) == ("held_out",)
    assert splits["held_out"].animals == ("A01",)


def test_synaptic_event_import_rejects_missing_or_invalid_metadata(tmp_path):
    missing = tmp_path / "missing.csv"
    missing.write_text("animal_id,cell_id\nA01,E01\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing synaptic event columns"):
        load_synaptic_events(missing)

    invalid = tmp_path / "invalid.csv"
    invalid.write_text(
        "animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor\n"
        "A01,E01,1.0,10,-1,3,EPSC\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="invalid synaptic event"):
        load_synaptic_events(invalid)

    path = tmp_path / "valid.csv"
    _write_events(path)
    table = load_synaptic_events(path)
    with pytest.raises(ValueError, match="missing animal split assignments"):
        split_synaptic_events(table, {})
    with pytest.raises(ValueError, match="unknown data split"):
        split_synaptic_events(table, {"A01": "test"})
