from dataclasses import replace
from pathlib import Path
import json
import pytest

from dn_sca_tus.full_network import load_measured_field_prior

SOURCE=Path("research/ultrasound_parameter_audit_20261219/receipt.json")


@pytest.mark.parametrize("section,key,value", [
    (None, "evidence_label","animal-confirmatory"),
    (None, "source_kind","calibrated_hydrophone"),
    (None, "attachment_sha256","1"*64),
    (None, "schema","ultrasound_parameter_audit/2"),
    ("transducer","measured_center_frequency_mhz",True),
    ("transducer","measured_center_frequency_mhz","0.48"),
    ("transducer","measured_center_frequency_mhz",.51),
    ("measured_field_tables","skull_sheet_reported_attenuation_factor",.95),
    ("measured_field_tables","xy_numeric_min_mV",4.9),
    ("measured_field_tables","table_unit_as_reported","Pa"),
])
def test_mislabeled_or_modified_prior(tmp_path,section,key,value):
    data=json.loads(SOURCE.read_text())
    (data if section is None else data[section])[key]=value
    path=tmp_path/"different.json"
    path.write_text(json.dumps(data,ensure_ascii=False))
    with pytest.raises(ValueError):
        load_measured_field_prior(path)


def test_manual_prior_never_upgrades_evidence():
    prior=load_measured_field_prior(SOURCE)
    with pytest.raises(ValueError):
        replace(prior,evidence_label="therapeutic").validate()
