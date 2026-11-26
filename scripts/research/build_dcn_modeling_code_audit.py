from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import math
import operator
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "research/open_data_v71_dcn_modeling_code_audit"
OUTPUT = PACK / "derived"
STATUS = "dcn_biological_and_code_priors_audited_without_direct_dn_ultrasound_identification"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(expression: str, values: dict[str, float]) -> float:
    operations = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow,
    }

    def visit(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            return float(node.value)
        if isinstance(node, ast.Name):
            return values[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -visit(node.operand) if isinstance(node.op, ast.USub) else visit(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in operations:
            return operations[type(node.op)](visit(node.left), visit(node.right))
        raise ValueError("Unsupported numeric expression")

    value = visit(ast.parse(expression.replace("^", "**"), mode="eval").body)
    if not math.isfinite(value):
        raise ValueError("Non-finite source parameter")
    return value


def assignments(source: str) -> tuple[dict, dict]:
    source = re.sub(r"/\*.*?\*/", lambda match: "\n" * match.group().count("\n"), source, flags=re.S)
    values = {"Kdrblock": 1.0}
    locations = {}
    for line_number, line in enumerate(source.splitlines(), 1):
        code = line.split("//", 1)[0].strip()
        match = re.fullmatch(r"(?:float\s+)?([A-Za-z_]\w*)\s*=\s*(.+?)\s*;?", code)
        if match is None:
            continue
        name, expression = match.groups()
        try:
            value = evaluate(expression, values)
        except (ValueError, KeyError, SyntaxError):
            continue
        values[name] = value
        locations[name] = {"line": line_number, "expression": expression}
    return values, locations


def archive_member(pack: Path, archive_id: str, suffix: str) -> tuple[str, str, str]:
    with zipfile.ZipFile(pack / "raw" / f"{archive_id}.zip") as archive:
        matches = [name for name in archive.namelist() if name.endswith("/" + suffix)]
        if len(matches) != 1:
            raise ValueError(f"Expected one archive member: {archive_id}/{suffix}")
        content = archive.read(matches[0])
    return matches[0], content.decode("utf-8", errors="replace"), hashlib.sha256(content).hexdigest()


def verify_sources(pack: Path) -> list[dict]:
    records = []
    for path in sorted((pack / "metadata").glob("*.json")):
        metadata = load_json(path)
        if "source_id" not in metadata:
            continue
        source = pack / "raw" / Path(metadata["path"]).name
        if not source.is_file() or digest(source) != metadata["sha256"]:
            raise ValueError(f"Source hash mismatch: {metadata['source_id']}")
        record = dict(metadata)
        if source.suffix == ".html" and b"recaptcha/challengepage" in source.read_bytes():
            record["content_status"] = "challenge_page_not_article"
        else:
            record["content_status"] = metadata["access_status"]
        records.append(record)
    return records


def extract_parameters(pack: Path) -> tuple[list[dict], list[dict]]:
    contract = load_json(pack / "metadata/evidence_contract.json")
    models = {model["model_id"]: model for model in contract["models"]}
    rows = []
    members = []

    def source_info(model_id: str, filename: str) -> tuple[str, dict]:
        model = models[model_id]
        member, source, source_hash = archive_member(pack, model["archive_id"], filename)
        commit = load_json(pack / "raw" / (model["commit_id"] + ".json"))["sha"]
        anchor = {
            "model_id": model_id, "archive_id": model["archive_id"], "member": member,
            "member_sha256": source_hash, "commit": commit,
            "source_url": f"https://github.com/{model['repository']}/blob/{commit}/{filename}",
        }
        members.append(anchor)
        return source, anchor

    source, anchor = source_info("steuber_2011", "cn_const.g")
    values, locations = assignments(source)
    specifications = [
        ("CM", "F/m2", "uF/cm2", 100), ("RMs", "ohm*m2", "ohm*cm2", 10000),
        ("RA", "ohm*m", "ohm*cm", 100), ("ELEAK", "V", "mV", 1000),
        ("EK", "V", "mV", 1000), ("Eh", "V", "mV", 1000),
        ("ETNC", "V", "mV", 1000), ("GNaFs", "S/m2", "mS/cm2", 0.1),
        ("GfKdrs", "S/m2", "mS/cm2", 0.1), ("GsKdrs", "S/m2", "mS/cm2", 0.1),
        ("GSks", "S/m2", "mS/cm2", 0.1), ("GNaPs", "S/m2", "mS/cm2", 0.1),
        ("Ghs", "S/m2", "mS/cm2", 0.1), ("GCaLVAs", "S/m2", "mS/cm2", 0.1),
        ("GCaHVAs", "m/s", "cm/s", 100), ("catau", "s", "ms", 1000),
        ("E_GABA", "V", "mV", 1000), ("E_AMPA", "V", "mV", 1000),
        ("tauRise_GABA", "s", "ms", 1000), ("tauFall_GABA", "s", "ms", 1000),
        ("tauRise_AMPA", "s", "ms", 1000), ("tauFall_AMPA", "s", "ms", 1000),
        ("G_GABAd", "S", "nS", 1e9), ("G_AMPAd", "S", "nS", 1e9),
    ]

    def append_numeric(specs: list, values: dict, locations: dict, anchor: dict, condition: str) -> None:
        for parameter, original_unit, unit, factor in specs:
            if parameter not in values or parameter not in locations:
                raise ValueError(f"Missing parameter {parameter}")
            rows.append({
                **anchor, "cell": "generic_DCN", "condition": condition,
                "parameter": parameter, "raw_value": values[parameter],
                "raw_unit": original_unit, "value": values[parameter] * factor,
                "unit": unit, **locations[parameter],
                "ultrasound_parameter": False,
                "allowed_use": "zero_ultrasound_prior_or_sensitivity_only",
            })

    append_numeric(specifications, values, locations, anchor, "distributed Neuron-3 defaults, 32 C")
    source, anchor = source_info("sudhakar_2015", "model2_params_lowgain.hoc")
    values, locations = assignments(source)
    specifications = [
        ("CM", "uF/cm2", "uF/cm2", 1), ("RA", "ohm*cm", "ohm*cm", 1),
        ("PASSCOND", "S/cm2", "mS/cm2", 1000),
        ("gNaFsoma", "S/cm2", "mS/cm2", 1000),
        ("gNaPsoma", "S/cm2", "mS/cm2", 1000),
        ("gSKsoma", "S/cm2", "mS/cm2", 1000),
        ("gHsoma", "S/cm2", "mS/cm2", 1000),
        ("PotassiumRevPot", "mV", "mV", 1), ("GABARevPot", "mV", "mV", 1),
        ("tauCaConcSoma", "ms", "ms", 1),
        ("permCaLVAsoma", "cm/s", "cm/s", 1),
        ("permCaHVAsoma", "cm/s", "cm/s", 1),
        ("gGABA", "uS", "nS", 1000), ("gAMPA", "uS", "nS", 1000),
        ("tauRiseGABA", "ms", "ms", 1), ("tauFallGABA", "ms", "ms", 1),
        ("tauRiseAMPA", "ms", "ms", 1), ("tauFallAMPA", "ms", "ms", 1),
        ("gabaTransDelay", "ms", "ms", 1),
    ]
    append_numeric(specifications, values, locations, anchor, "model2 lowgain, 32 C, Kdrblock=1")
    active, active_anchor = source_info("sudhakar_2015", "DCN_mechs2.hoc")
    active = re.sub(r"/\*.*?\*/|//[^\n]*", "", active, flags=re.S)
    for statement in ["gbar_SK = gSKsoma", "perm_CaLVA = permCaLVAsoma"]:
        if statement not in active:
            raise ValueError(f"Missing active consumer: {statement}")
    if "gbar_CaL = GCaLVAs" in active:
        raise ValueError("GCaLVAs now has an active consumer; revisit model2 audit")

    source, anchor = source_info(
        "dbbs_cerebellar_models",
        "configurations/mouse/in-vitro/nest/cell_models/eglif_cond_alpha_multisyn.yaml",
    )
    configuration = yaml.safe_load(source)
    cell_models = configuration["cell_models"]
    units = {
        "C_m": "pF", "V_th": "mV", "V_reset": "mV", "E_L": "mV", "V_m": "mV",
        "I_e": "pA", "A1": "pA", "A2": "pA", "E_rev1": "mV", "E_rev2": "mV",
        "tau_V": "mV", "k_adap": "nS/ms", "k_1": "1/ms", "k_2": "1/ms",
        "lambda_0": "1/ms", "tau_m": "ms", "t_ref": "ms", "tau_syn1": "ms", "tau_syn2": "ms",
    }
    for cell in ["dcn_p", "dcn_i"]:
        cell_start = re.search(r"^  " + cell + r":", source, re.M)
        if cell_start is None:
            raise ValueError(f"Missing YAML cell block: {cell}")
        for parameter, value in cell_models[cell]["constants"].items():
            match = re.search(r"^      " + parameter + r":.*$", source[cell_start.start():], re.M)
            if match is None or parameter not in units:
                raise ValueError(f"Missing unit or source line: {cell}/{parameter}")
            line = source[:cell_start.start() + match.start()].count("\n") + 1
            rows.append({
                **anchor, "cell": cell, "condition": "in-vitro source configuration",
                "parameter": parameter, "raw_value": value, "value": value,
                "raw_unit": units[parameter], "unit": units[parameter], "line": line,
                "expression": match.group().strip(), "ultrasound_parameter": False,
                "allowed_use": "zero_ultrasound_prior_or_sensitivity_only",
            })
    for connection in ["mossy_fibers_to_dcn_p", "purkinje_to_dcn_p", "purkinje_to_dcn_i", "dcn_i_to_io"]:
        synapse = configuration["static_synapse_connection_models"][connection]["synapses"][0]
        start = re.search(r"^  " + connection + r":", source, re.M).start()
        for parameter, unit in [("weight", "nS"), ("delay", "ms"), ("receptor_type", "dimensionless")]:
            match = re.search(r"^[ \t]+" + parameter + r":.*$", source[start:], re.M)
            rows.append({
                **anchor, "cell": connection, "condition": "static conductance synapse; inhibitory sign set by receptor",
                "parameter": parameter, "raw_value": synapse[parameter], "value": synapse[parameter],
                "raw_unit": unit, "unit": unit, "line": source[:start + match.start()].count("\n") + 1,
                "expression": match.group().strip(), "ultrasound_parameter": False,
                "allowed_use": "zero_ultrasound_prior_or_sensitivity_only",
            })
    return rows, members


def biological_records(pack: Path, contract: dict) -> list[dict]:
    articles = {}
    for path in sorted((pack / "raw").glob("pubmed*.xml")):
        for article in ET.parse(path).findall("./PubmedArticle"):
            pmid = article.findtext("./MedlineCitation/PMID")
            identifiers = {node.get("IdType"): node.text for node in article.findall("./PubmedData/ArticleIdList/ArticleId")}
            articles[pmid] = {
                "title": "".join(article.find("./MedlineCitation/Article/ArticleTitle").itertext()),
                "doi": identifiers.get("doi"), "pmcid": identifiers.get("pmc"),
                "abstract": " ".join("".join(node.itertext()) for node in article.findall("./MedlineCitation/Article/Abstract/AbstractText")),
                "pubmed_source": str(path.relative_to(ROOT)), "pubmed_sha256": digest(path),
            }
    records = []
    for evidence in contract["biological_evidence"]:
        if evidence["pmid"] not in articles:
            raise ValueError(f"Missing PubMed identity: {evidence['pmid']}")
        article = articles[evidence["pmid"]]
        fulltext = pack / "raw" / f"{article['pmcid']}.xml"
        level = "abstract_verified_only"
        license_text = "Full-text reuse permission unverified; citation and factual summary only"
        if fulltext.is_file() and load_json(pack / "metadata" / f"{article['pmcid']}.json")["http_status"] == 200:
            root = ET.parse(fulltext)
            level = "full_text_verified"
            license_text = " ".join("".join(node.itertext()) for node in root.findall(".//permissions"))
        records.append({
            **evidence, **article, "source_level": level, "license": license_text,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{evidence['pmid']}/",
            "raw_animal_or_cell_traces_imported": False, "direct_dn_ultrasound": False,
        })
    return records


def project_comparison(parameters: list[dict]) -> list[dict]:
    config = yaml.safe_load((ROOT / "models/mainline/normal_v2.yaml").read_text())
    project = config["simulations"]["nest_basal_activity"]["cell_models"]
    fitted = load_json(ROOT / "models/mainline/normal_v2_parameters.json")["params"]
    mappings = {"dcn_p": "dn_excitatory_glutamatergic", "dcn_i": "dn_inhibitory_nucleo_olivary"}
    rows = []
    for source in parameters:
        if source["model_id"] != "dbbs_cerebellar_models" or source["cell"] not in mappings:
            continue
        target = mappings[source["cell"]]
        parameter = source["parameter"]
        project_value = project[target]["constants"].get(parameter)
        override = fitted.get(f"I_e__{target}") if parameter == "I_e" else fitted.get(f"cell__{target}__{parameter}")
        rows.append({
            "project_cell": target, "source_cell": source["cell"], "parameter": parameter,
            "unit": source["unit"], "source_value": source["value"],
            "project_yaml_value": project_value, "parameter_asset_override": override,
            "effective_candidate_value": override if override is not None else project_value,
            "yaml_equals_source": project_value == source["value"],
            "mapping_status": "phenotype_prior_not_projection_identity" if source["cell"] == "dcn_i" else "large_output_cell_prior_not_dentate_specific",
        })
    return rows


def build_evidence(pack: Path = PACK) -> dict:
    sources = verify_sources(pack)
    contract = load_json(pack / "metadata/evidence_contract.json")
    if any(contract["rules"][key] for key in ["ultrasound_parameter_fit_allowed", "direct_dn_optimization_allowed", "formal_candidate_promotion_allowed"]):
        raise ValueError("A non-TUS DCN code audit cannot authorize ultrasound fitting or promotion")
    parameters, members = extract_parameters(pack)
    models = []
    for model in contract["models"]:
        commit = load_json(pack / "raw" / f"{model['commit_id']}.json")["sha"]
        archive_path = pack / "raw" / f"{model['archive_id']}.zip"
        with zipfile.ZipFile(archive_path) as archive:
            if any(not name.startswith(archive.namelist()[0]) for name in archive.namelist()):
                raise ValueError("Unexpected archive layout")
        models.append({**model, "commit": commit, "archive_sha256": digest(archive_path),
                       "runtime_reproduced": False, "ultrasound_model": False})
    kernel_member, kernel, _ = archive_member(pack, "code_dbbs_cerebellum", "cerebellar_models/nest_models/eglif_cond_alpha_multisyn.nestml")
    _, original_cpp, _ = archive_member(pack, "code_262456", "eglif_cond_alpha_multisyn.cpp")
    _, license_text, _ = archive_member(pack, "code_dbbs_cerebellum", "LICENSE")
    if "either version 2" not in original_cpp or "GNU AFFERO GENERAL PUBLIC LICENSE" not in license_text:
        raise ValueError("Verified code license text changed")
    if "V_m' = (V_m - E_L) / tau_m" not in kernel:
        raise ValueError("Upstream equation changed; revisit portability audit")
    local_kernel = ROOT / "legacy_runtime/cerebellar_models/nest_models/eglif_cond_alpha_multisyn_ca.nestml"
    if "V_m' = - (V_m - E_L) / tau_m" not in local_kernel.read_text():
        raise ValueError("Project leak equation changed; revisit portability audit")
    frozen_paths = [
        ROOT / "models/mainline/normal_v2.yaml", ROOT / "models/mainline/normal_v2_parameters.json",
        ROOT / "assets/scaffolds/dentate_nucleus_normal_v2.hdf5", local_kernel,
        ROOT / "src/dn_sca_tus/mechanisms/equations.py",
        ROOT / "src/dn_sca_tus/stimulation/mechanistic_runtime.py",
    ]
    flags = [
        {"id": "cell_name_collision", "finding": "2019 DCNp means GAD-positive; current DBBS dcn_p means excitatory. Map by identity, never by letter p."},
        {"id": "no_projection_bridge", "finding": "GAD-positive E-GLIF coefficients do not establish IO projection or a separate local inhibitory phenotype."},
        {"id": "no_ipsc_kinetics_review", "finding": "Current NO tau_syn2=1.14 ms and local tau_syn2=25 ms need identity/kinetic review against projection-identified NO IPSC decay near 25 ms. This is a review flag, not proof of a swap: alpha-kernel tau and fitted IPSC decay are different quantities."},
        {"id": "leak_equation_mismatch", "finding": "Pinned upstream NESTML and original C++ use a positive (V-E_L)/tau term; project uses a negative term plus Ca/AHP currents. Original fitted E-GLIF coefficients are not a drop-in set.", "member": kernel_member},
        {"id": "density_vs_total", "finding": "Compartmental mS/cm2 and point-neuron nS require membrane area and reduction fitting; no numeric copy is valid."},
        {"id": "inactive_calcium_parameter", "finding": "Sudhakar model2 declares GCaLVAs but its CaL consumer is commented out; active CaLVA uses permeability in cm/s. Only active parameters are extracted."},
        {"id": "synthetic_inputs", "finding": "Sudhakar datasp files are model input spike trains, not experimental raw traces."},
        {"id": "ahp_rebound_distinction", "finding": "SK/AHP after excitation, CaT/NaP/HCN rebound after inhibition, and mechanical K2P activation are distinct mechanisms."},
        {"id": "tonic_gaba_unidentified", "finding": "Synaptic GABA and native DCN suppression do not establish ultrasound-evoked extrasynaptic tonic GABA or a glial source."},
        {"id": "not_runtime_validation", "finding": "Source and parameters were inspected; third-party simulations were not executed. Ports share ancestry and are not independent biological replication."},
    ]
    return {
        "schema_version": 1, "evidence_id": "open_data_v71_dcn_modeling_code_audit", "status": STATUS,
        "contract": contract, "models": models,
        "biological_evidence": biological_records(pack, contract), "parameters": parameters,
        "project_parameter_comparison": project_comparison(parameters), "audit_flags": flags,
        "source_files": sources, "archive_members": members,
        "frozen_project_hashes": {str(path.relative_to(ROOT)): digest(path) for path in frozen_paths},
        "source_hashes": {str(path.relative_to(ROOT)): digest(path) for path in sorted((pack / "metadata").glob("*.json"))},
        "gates": {
            "biological_baseline_priors_available": True, "concrete_dcn_code_parameters_available": bool(parameters),
            "licensed_reduced_model_source_available": True,
            "three_dn_subtypes_independently_validated": False,
            "third_party_runtime_reproduction_completed": False,
            "raw_direct_DN_ultrasound_traces_available": False,
            "direct_DN_subtype_response_available": False,
            "tonic_gaba_ultrasound_mechanism_identified": False,
            "auditory_somatosensory_routes_excluded": False,
            "direct_DN_optimization_allowed": False, "formal_candidate_promotion_allowed": False,
        },
        "identified_dn_ultrasound_mechanisms": [],
        "next_work": [
            "Define frozen zero-ultrasound tests for pacemaking, f-I, SK/AHP, conditional rebound and PC synchrony.",
            "Audit NO identity and inhibitory waveform against projection-labeled recordings before changing any parameter.",
            "Run licensed reference code in isolation and fit reduced physiological features rather than copy conductance densities.",
            "Keep mechanical K2P, Ca/SK adaptation, synaptic PC input and tonic GABA as separate competing ultrasound hypotheses.",
            "Require native DN subtype ultrasound traces and matched sensory controls before dose fitting or promotion.",
        ],
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit public DCN biology and parameterized models without retuning mainline.")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    payload = build_evidence()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "dcn_modeling_code_evidence.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    write_csv(args.output_dir / "dcn_source_parameters.csv", payload["parameters"])
    write_csv(args.output_dir / "project_parameter_comparison.csv", payload["project_parameter_comparison"])
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
