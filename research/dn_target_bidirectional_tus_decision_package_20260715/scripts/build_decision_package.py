from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
PACKAGE = Path(__file__).resolve().parents[1]
SOURCE_DATA = PACKAGE / "source_data"

DEEP_TARGET = {
    "32746292", "30157709", "30441409", "40886912", "41962834", "20816822",
    "21116763", "25009273", "25589749", "27851801", "33335034", "19826891",
}
BIDIRECTIONAL = {
    "39079529", "35078979", "33947867", "36343238", "37098060", "32948791",
    "27112990", "30952150", "31534500", "35561960", "37820600", "37997163",
    "40340797", "38047084", "20547127", "21354315", "23219040", "21300891",
    "24836106", "34585122", "30166265", "34650419", "35461726",
}
CONFOUNDS = {
    "29804919", "33978511", "37254870", "39190585", "31377096", "34245158",
    "38557630", "37155375", "36342303", "28092531", "31223668", "30765166",
    "32973560", "34098539", "35349438",
}

KEY_EVIDENCE = {
    "32746292": "Repeated lateral cerebellar nucleus LIFU altered cortical EEG symmetry and behavior after mouse stroke; supports deep-nucleus access but not normal DN cell transfer functions.",
    "30157709": "Cerebellar LIFU altered cortical plasticity and post-stroke sensorimotor recovery; target specificity must be separated from cortical and Purkinje effects.",
    "40886912": "First-in-human fastigial-nucleus feasibility evidence; useful for deep targeting and tolerability, not rodent DN cellular parameters.",
    "39079529": "Coordinate-descent experiments found distinct excitation and inhibition protocols; equal-energy non-optimized protocols were ineffective, rejecting a single dose-direction rule.",
    "33947867": "Regular-spiking and fast-spiking neurons differed as a function of PRF, with deafened-animal controls supporting local cell-type-selective effects.",
    "35078979": "Mechanosensitive calcium accumulation and ion-channel amplification produced excitation in cortical neurons; supports channel-mediated response surfaces.",
    "37098060": "Piezo1 perturbation changed ultrasound neuromodulation, supporting mechanosensitive-channel dependence without establishing DN-specific gains.",
    "32948791": "Brain-slice calcium responses depended on PRF and interacted with TTX inhibition; PRF is a model input, not metadata only.",
    "37997163": "Repeated protocols produced bidirectional control of epileptiform activity, supporting protocol- and state-dependent directionality.",
    "31377096": "Reversible thalamic suppression tracked temperature and could be reproduced by optical heating; thermal inhibition must be separated from mechanical neuromodulation.",
    "29804919": "Ultrasound evoked widespread activation through a cochlear pathway; auditory controls are mandatory for causal attribution.",
    "33978511": "Auditory confounding affected interpretation of somatosensory and motor responses under low-intensity transcranial ultrasound.",
    "37254870": "Skull vibration depended on PRF; randomized PRF reduced vibration while motor responses remained distinguishable from vibration-only controls.",
    "39190585": "Human online effects could be driven by auditory confounds, requiring improved sham and masking designs.",
    "37155375": "BabelBrain provides MRI/CT-based acoustic and thermal modeling with skull correction and multiple compute backends.",
    "30952150": "NICE/SONIC model offers interpretable intramembrane-cavitation simulations but remains neuron-model dependent.",
    "21116763": "Mouse lateral cerebellar nuclei contain functionally distinct neuron classes; a single DN ultrasound gain is biologically inadequate.",
    "25009273": "Principal nuclear cells receive distinct GABAergic and glycinergic inputs, supporting separate local inhibitory response modeling.",
    "25589749": "Nucleo-olivary neurons integrate Purkinje inhibition differently from principal output cells, requiring a separate NO response family.",
}

REPO_ROLES = {
    "tjjlemaire/PySONIC": ("NICE/SONIC point-neuron response modeling", "partial", "Import blocked by unavailable Git-LFS lookup and dependency-download timeout; local PC lookup audited instead.", "high for hypothesis generation; no DN parameters"),
    "tjjlemaire/MorphoSONIC": ("Morphology-aware SONIC/NEURON modeling", "static", "Repository and examples audited; full run requires NEURON and PySONIC lookup assets.", "reference only until DN morphology is available"),
    "ucl-bug/k-wave": ("Full-wave acoustic propagation", "static", "MATLAB implementation audited; MATLAB runtime not used because Python is mandatory.", "high equations/reference value"),
    "waltsims/k-wave-python": ("Python k-Wave interface", "partial", "Import reached platform-binary download and was stopped after network timeout.", "preferred rodent full-wave backend after binary provisioning"),
    "ProteusMRIgHIFU/BabelBrain": ("MRI/CT skull-corrected acoustic and thermal planning", "static", "Repository cloned; full example requires subject images and GPU backend.", "human translation and pressure-map schema"),
    "Donders-Institute/PRESTUS": ("Preprocessing, targeting and simulation workflow", "static", "Repository cloned; primary workflow is MATLAB and imaging-data dependent.", "workflow and metadata reference"),
    "sitiny/BRIC_TUS_Simulation_Tools": ("Acoustic simulation scripts and transducer models", "static", "Repository cloned; MATLAB execution excluded by Python-only constraint.", "transducer and reporting reference"),
    "OpenwaterHealth/openlifu-python": ("Python focused-ultrasound planning/control toolbox", "static", "Repository cloned; hardware and device configuration absent.", "candidate pressure-field and protocol interface"),
    "OpenwaterHealth/openwater-neuromod-software": ("Open neuromodulation experiment software", "static", "Repository cloned; hardware-specific MATLAB stack.", "experimental reproducibility reference"),
    "OpenwaterHealth/SlicerOpenLIFU": ("3D Slicer targeting interface", "static", "Repository cloned; requires Slicer and OpenLIFU application stack.", "human navigation reference"),
}


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def study_type(row: dict) -> str:
    publication_types = " ".join(row.get("publication_types", [])).lower()
    title = row["title"].lower()
    if "review" in publication_types or "review" in title or "recommendations" in title:
        return "review_or_guideline"
    if any(term in title for term in ("model", "simulation", "mechanics", "intramembrane", "babelbrain")):
        return "computational_or_methods"
    return "primary_experiment"


def topic_for(pmid: str) -> str:
    topics = []
    if pmid in DEEP_TARGET:
        topics.append("deep_DN_target")
    if pmid in BIDIRECTIONAL:
        topics.append("bidirectional_mechanism")
    if pmid in CONFOUNDS:
        topics.append("acoustic_or_confound_control")
    return ";".join(topics)


def species_scope(row: dict) -> str:
    text = f"{row['title']} {row.get('abstract', '')}".lower()
    if "human" in text or "first-in-human" in text or "primate" in text:
        return "human_or_primate_translation"
    if "mouse" in text or "mice" in text or "rat" in text or "rodent" in text:
        return "rodent_primary"
    if any(term in text for term in ("slice", "cultured", "cell", "channel")):
        return "cell_or_slice"
    return "general_or_model"


def evidence_grade(row: dict) -> str:
    kind = study_type(row)
    if kind == "primary_experiment":
        return "A" if species_scope(row) == "rodent_primary" else "B"
    if kind == "computational_or_methods":
        return "B"
    return "C"


def build_literature() -> list[dict]:
    source = Path("/tmp/dn_tus_search/selected_pubmed.json")
    if not source.is_file():
        raise FileNotFoundError("Missing /tmp/dn_tus_search/selected_pubmed.json; rerun the fixed PMID fetch.")
    SOURCE_DATA.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, SOURCE_DATA / "selected_pubmed.json")
    records = json.loads(source.read_text(encoding="utf-8"))
    rows = []
    for row in sorted(records, key=lambda item: (topic_for(item["pmid"]), item["year"], item["pmid"])):
        rows.append({
            "pmid": row["pmid"],
            "doi": row["doi"],
            "title": row["title"],
            "authors": "; ".join(row["authors"]),
            "year": row["year"],
            "journal": row["journal"],
            "topic": topic_for(row["pmid"]),
            "species_scope": species_scope(row),
            "study_type": study_type(row),
            "evidence_grade": evidence_grade(row),
            "key_evidence": KEY_EVIDENCE.get(row["pmid"], "Included for parameter, targeting, mechanism, or control evidence; inspect abstract and full text before parameter transfer."),
            "model_decision": "No direct DN current transfer without DN-cell validation." if row["pmid"] in BIDIRECTIONAL else "Use for target or control constraints; not as a standalone transfer function.",
            "abstract": row.get("abstract", ""),
        })
    write_csv(PACKAGE / "literature_inventory.csv", rows)
    bib = []
    for row in records:
        key = f"pmid{row['pmid']}"
        authors = " and ".join(row["authors"])
        bib.append(
            f"@article{{{key},\n  title = {{{row['title']}}},\n  author = {{{authors}}},\n"
            f"  journal = {{{row['journal']}}},\n  year = {{{row['year']}}},\n"
            f"  doi = {{{row['doi']}}},\n  pmid = {{{row['pmid']}}}\n}}\n"
        )
    (PACKAGE / "references.bib").write_text("\n".join(bib), encoding="utf-8")
    return rows


def build_repositories() -> list[dict]:
    source = Path("/tmp/dn_tus_search/repos.json")
    if not source.is_file():
        raise FileNotFoundError("Missing /tmp/dn_tus_search/repos.json")
    shutil.copy2(source, SOURCE_DATA / "github_repository_snapshot.json")
    records = json.loads(source.read_text(encoding="utf-8"))
    rows = []
    for project, metadata in records.items():
        role, status, run_result, migration = REPO_ROLES[project]
        rows.append({
            "project": project,
            "url": metadata["url"],
            "license": metadata["license"],
            "language": metadata["language"],
            "commit": metadata["commit"],
            "updated_at": metadata["updated_at"],
            "role": role,
            "screening_status": status,
            "minimum_run_result": run_result,
            "migration_value": migration,
        })
    write_csv(PACKAGE / "opensource_tus_model_inventory.csv", rows)
    return rows


def build_mechanism_matrix() -> None:
    rows = [
        {"mechanism": "PRF-dependent cell-type selectivity", "evidence_pmids": "33947867;32948791", "directness": "in vivo plus slice", "candidate_input": "prf_hz", "DN_status": "unmeasured", "decision": "P0: build separate DN-class response protocols"},
        {"mechanism": "optimized excitation versus inhibition regimes", "evidence_pmids": "39079529;37997163", "directness": "in vivo", "candidate_input": "pressure,PRF,duty,pulse_width,train_duration", "DN_status": "unmeasured", "decision": "P0: reproduce discrete literature points; no sign-flip current"},
        {"mechanism": "mechanosensitive calcium and channel amplification", "evidence_pmids": "35078979;37098060;27112990", "directness": "cell and in vivo", "candidate_input": "pressure and membrane/channel family", "DN_status": "channel expression unresolved", "decision": "P1: sensitivity analysis only"},
        {"mechanism": "intramembrane cavitation NICE/SONIC", "evidence_pmids": "21300891;30952150;34585122", "directness": "computational", "candidate_input": "pressure,frequency,sonophore_radius", "DN_status": "no validated DN model", "decision": "P1 hypothesis generator; prohibit direct PC lookup transfer"},
        {"mechanism": "thermal reversible inhibition", "evidence_pmids": "31377096;34098539", "directness": "in vivo", "candidate_input": "temperature_time_integral", "DN_status": "not modeled", "decision": "P0 confound/safety branch, not neural surrogate current"},
        {"mechanism": "auditory/cochlear activation", "evidence_pmids": "29804919;33978511;39190585", "directness": "animal and human", "candidate_input": "envelope spectrum and skull vibration", "DN_status": "external confound", "decision": "P0 sham and off-focus controls"},
        {"mechanism": "skull-vibration PRF dependence", "evidence_pmids": "37254870;38557630", "directness": "measurement and simulation", "candidate_input": "PRF,skull transfer", "DN_status": "not represented", "decision": "P0 external pressure-map metadata"},
        {"mechanism": "local DN inhibitory recruitment", "evidence_pmids": "25009273;21116763", "directness": "DN physiology", "candidate_input": "DN_I_local response surface", "DN_status": "cell physiology known; ultrasound response unknown", "decision": "P0 network mechanism candidate"},
        {"mechanism": "NO to IO closed-loop modulation", "evidence_pmids": "25589749", "directness": "DN physiology", "candidate_input": "DN_I_NO response surface", "DN_status": "loop implemented; ultrasound response unknown", "decision": "P0 closed-loop candidate"},
        {"mechanism": "stimulus-period adaptation and rebound", "evidence_pmids": "27851801", "directness": "DN in vivo physiology", "candidate_input": "adaptation and Ca/AHP parameters", "DN_status": "normal protocols available", "decision": "P1 distinguish stimulation and post-stimulation direction"},
    ]
    write_csv(PACKAGE / "bidirectional_mechanism_matrix.csv", rows)


def main() -> None:
    PACKAGE.mkdir(parents=True, exist_ok=True)
    literature = build_literature()
    repositories = build_repositories()
    build_mechanism_matrix()
    review_count = sum(row["study_type"] == "review_or_guideline" for row in literature)
    primary_count = sum(row["study_type"] == "primary_experiment" for row in literature)
    metadata = {
        "package": PACKAGE.name,
        "literature_count": len(literature),
        "primary_experiment_count": primary_count,
        "review_or_guideline_count": review_count,
        "repository_count": len(repositories),
        "normal_v2_parameters_modified": False,
        "sca_or_tus_parameters_modified": False,
    }
    (PACKAGE / "review_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
