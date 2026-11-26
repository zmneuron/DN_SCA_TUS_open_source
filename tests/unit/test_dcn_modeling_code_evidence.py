import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

from dn_sca_tus.cli import main


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/research/build_dcn_modeling_code_audit.py"
SPEC = importlib.util.spec_from_file_location("dcn_modeling_code_audit", SCRIPT)
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


@pytest.fixture(scope="module")
def evidence():
    return AUDIT.build_evidence()


def test_density_conversion_and_active_calcium_parameter(evidence):
    rows = {(row["model_id"], row["cell"], row["parameter"]): row for row in evidence["parameters"]}
    genesis_sk = rows[("steuber_2011", "generic_DCN", "GSks")]
    neuron_sk = rows[("sudhakar_2015", "generic_DCN", "gSKsoma")]
    assert genesis_sk["value"] == pytest.approx(0.22)
    assert neuron_sk["value"] == pytest.approx(0.22)
    assert genesis_sk["unit"] == neuron_sk["unit"] == "mS/cm2"
    assert rows[("steuber_2011", "generic_DCN", "CM")]["value"] == pytest.approx(1.57)
    assert rows[("sudhakar_2015", "generic_DCN", "gGABA")]["value"] == pytest.approx(1.17)
    assert ("sudhakar_2015", "generic_DCN", "GCaLVAs") not in rows
    assert rows[("sudhakar_2015", "generic_DCN", "permCaLVAsoma")]["unit"] == "cm/s"


def test_every_parameter_has_a_real_source_line(evidence):
    for row in evidence["parameters"]:
        with zipfile.ZipFile(AUDIT.PACK / "raw" / (row["archive_id"] + ".zip")) as archive:
            source = archive.read(row["member"]).decode("utf-8", errors="replace")
        assert row["parameter"] in source.splitlines()[row["line"] - 1]
        assert row["ultrasound_parameter"] is False


def test_cell_mapping_and_equation_limitations_are_preserved(evidence):
    flags = {flag["id"] for flag in evidence["audit_flags"]}
    assert {"cell_name_collision", "no_projection_bridge", "no_ipsc_kinetics_review", "leak_equation_mismatch"} <= flags
    assert evidence["gates"]["three_dn_subtypes_independently_validated"] is False
    assert evidence["identified_dn_ultrasound_mechanisms"] == []
    comparison = evidence["project_parameter_comparison"]
    no_current = next(row for row in comparison if row["project_cell"] == "dn_inhibitory_nucleo_olivary" and row["parameter"] == "I_e")
    assert no_current["source_value"] == 2.384
    assert no_current["project_yaml_value"] == 0.0
    assert no_current["effective_candidate_value"] == -9.0
    assert all(row["project_cell"] != "dn_inhibitory_local" for row in comparison)


def test_hash_tampering_is_rejected(tmp_path):
    (tmp_path / "metadata").mkdir()
    (tmp_path / "raw").mkdir()
    source = AUDIT.load_json(AUDIT.PACK / "metadata/code_136175.json")
    (tmp_path / "metadata/code_136175.json").write_text(json.dumps(source))
    (tmp_path / "raw/code_136175.zip").write_bytes(b"altered source")
    with pytest.raises(ValueError, match="Source hash mismatch"):
        AUDIT.verify_sources(tmp_path)


def test_numeric_reader_rejects_executable_expressions():
    with pytest.raises(ValueError, match="Unsupported numeric expression"):
        AUDIT.evaluate("__import__('os').getcwd()", {})
    values, _ = AUDIT.assignments("GCaLVAs = 1.5//4.5//3.5\n/*inactive = 2*/\ncm = 2^3")
    assert values["GCaLVAs"] == 1.5
    assert "inactive" not in values
    assert values["cm"] == 8


def test_licenses_and_article_access_are_not_conflated(evidence):
    models = {model["model_id"]: model for model in evidence["models"]}
    assert models["steuber_2011"]["code_reuse_license_verified"] is False
    assert models["sudhakar_2015"]["code_reuse_license_verified"] is False
    assert models["geminiani_2019"]["code_reuse_license_verified"] is True
    sources = {source["source_id"]: source for source in evidence["source_files"]}
    assert sources["pmc_no_2015"]["content_status"] == "challenge_page_not_article"
    no_paper = next(paper for paper in evidence["biological_evidence"] if paper["pmid"] == "25589749")
    assert no_paper["source_level"] == "abstract_verified_only"


def test_cli_audit_cannot_promote_non_tus_models(tmp_path, capsys):
    result = main(["research", "audit-dcn-modeling-code", "--output-dir", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out)
    assert result == 0
    assert payload["status"] == AUDIT.STATUS
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "dcn_source_parameters.csv").is_file()

