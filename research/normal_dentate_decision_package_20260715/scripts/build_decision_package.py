from __future__ import annotations

import csv
import json
import platform
import re
import subprocess
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]
PACKAGE = Path(__file__).resolve().parents[1]
LITERATURE_DIR = PACKAGE / "literature"

PMIDS = [
    "10751453", "12574448", "16527758", "16815336", "18234240", "18923031", "19178955",
    "19675244", "19826891", "19847585", "20396983", "20981512", "21052805", "21116763",
    "21259124", "21521761", "21552556", "22198670", "22278661", "23200193", "24057832",
    "24198351", "25009273", "25177290", "25589749", "25999817", "26559892", "26630202",
    "26972012", "27851801", "28513836", "28795396", "29316490", "30624204", "32554551",
    "33335034", "34262527", "37292884", "37526175", "38492575", "39637565", "40344058",
    "42025360",
]

TOPIC_RULES = {
    "cell classification": ["cell", "glycin", "classification", "diversity", "projection", "output pathways", "modules"],
    "intrinsic electrophysiology": ["rebound", "whole-cell", "intrinsic", "firing", "oscillation", "electrophysiology"],
    "PC–DN timing and coding": ["synchron", "coding", "pause", "neuronal code", "generation of output", "mossy fibre-driven"],
    "synaptic dynamics": ["synaptic", "plasticity", "inhibition", "excitation", "release kinetics", "EPSC"],
    "spatial/microzone organization": ["microcircuitry", "compartmentalization", "microzone", "inferior olive", "local and long-range", "cerebellar control"],
}

NOTE_RULES = {
    "10751453": ("PC inhibition controls both rate and timing of DN spikes", "P0", "PC–DN inhibition must be evaluated with timing and pause metrics, not only mean rate."),
    "12574448": ("PC–CN GABA synapses show measurable efficacy and short-term plasticity", "P0", "Replace static PC inhibition with protocol-tested short-term synaptic dynamics."),
    "16815336": ("Coincident excitation and inhibition can potentiate mossy-fiber EPSCs through rebound", "P1", "Include rebound-dependent integration as a normal-state benchmark."),
    "18234240": ("Deep nuclear neurons receive glycinergic synaptic currents", "P1", "DN_I and inhibitory input should not be represented as a single generic GABA proxy without evidence labeling."),
    "18923031": ("Coincident excitation/inhibition potentiates mossy-fiber EPSCs", "P1", "Test excitatory–inhibitory coincidence and state-dependent gain."),
    "20396983": ("Rebound discharge is heterogeneous across deep nuclear neurons", "P0", "Add cell-to-cell rebound distributions and protocol pass criteria."),
    "21052805": ("Data-driven DCN models link channel composition to synaptic integration and rebound heterogeneity", "P0", "Use single-cell protocols to constrain channel/adaptation parameters before network retuning."),
    "21116763": ("Mouse lateral cerebellar nuclei contain functionally distinct neuron classes", "P0", "Separate DN_E-like and DN_I-like parameter families with class-specific evidence."),
    "21552556": ("In vivo inhibitory inputs and rebound responses are measurable in DCN neurons", "P0", "Normal-state acceptance must include in vivo-compatible inhibition/rebound features."),
    "22198670": ("Synchronous PC activity produces time-locked DN spiking", "P0", "Add PC synchrony and spike-time locking assays."),
    "22278661": ("Cerebellar nuclei contain diverse neuronal elements and circuitry", "P0", "Audit missing local inhibitory and projection-cell classes."),
    "23200193": ("Computational review of how nuclear output is generated", "P1", "Use as the conceptual map for rate, timing, rebound and synaptic integration benchmarks."),
    "25009273": ("GABAergic and glycinergic input patterns differ across CN cell classes", "P0", "Model transmitter-specific input classes and local inhibitory routing separately."),
    "25589749": ("Purkinje inhibition is integrated by nucleo-olivary neurons", "P1", "IO feedback cannot be validated by firing rate alone; add loop timing and inhibition assays."),
    "26630202": ("Nuclear neurons transmit Purkinje pauses using both rate and timing", "P0", "Implement pause transmission metrics and paired PC-to-DN protocols."),
    "27851801": ("Whole-cell properties of cerebellar nuclei neurons are heterogeneous in vivo", "P0", "Build in vivo baseline distributions for firing, CV and response to inhibition."),
    "28513836": ("Synchrony of inhibition facilitates mossy-fiber-driven CN spiking", "P1", "Preserve the temporal structure of inhibition instead of independent Poisson PC spikes."),
    "28795396": ("Climbing-fiber collaterals provide excitatory CN input in juvenile and adult mice", "P1", "Audit missing IO-to-DN excitatory collateral pathways."),
    "29316490": ("Cerebellar function depends on local and long-range circuit elements", "P2", "Use as a boundary map for future cortex-to-DN expansion, not immediate scope expansion."),
    "30624204": ("Complex-spike synchrony modulates rat DN activity", "P1", "Add complex-spike/IO synchrony as a normal loop stress test."),
    "32554551": ("Slow short-term depression at PC–DCN synapses supports gain control over seconds", "P0", "Static Tsodyks settings are insufficient without long-window synaptic protocol validation."),
    "33335034": ("Cerebellar nuclei repeatedly duplicate a conserved cell-type set", "P0", "Cell-type mapping should be explicit and not collapse projection and local inhibitory classes."),
    "37292884": ("Variable synaptic weights affect rate and temporal coding", "P1", "Replace single fixed weights with evidence-bounded distributions and identifiability tests."),
    "37526175": ("Excitatory and inhibitory inputs gate inferior-olive output", "P1", "IO input/output should be tested as a closed normal feedback loop."),
    "38492575": ("PC spike patterns and synaptic mechanisms jointly encode signals in PCs and CN", "P1", "Normal validation should preserve spike-pattern features beyond population means."),
    "40344058": ("Glutamatergic DCN output neurons are biologically distinct readout populations", "P2", "Use as recent cell-classification context; do not import disease findings."),
}


def fetch_pubmed(pmids: list[str]) -> list[dict]:
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    url = base + "efetch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"})
    root = ET.fromstring(urllib.request.urlopen(url, timeout=90).read())
    rows = []
    for article in root.findall(".//PubmedArticle"):
        pmid = article.findtext(".//PMID", "")
        title_node = article.find(".//ArticleTitle")
        title = "".join(title_node.itertext()) if title_node is not None else ""
        authors = []
        for author in article.findall(".//Author"):
            name = " ".join(filter(None, [author.findtext("ForeName", ""), author.findtext("LastName", "")]))
            if name:
                authors.append(name)
        doi = ""
        for identifier in article.findall("./PubmedData/ArticleIdList/ArticleId"):
            if identifier.attrib.get("IdType") == "doi":
                doi = identifier.text or ""
        journal = article.findtext(".//Journal/Title", "")
        year = article.findtext(".//ArticleDate/Year", "") or article.findtext(".//PubDate/Year", "")
        if not year:
            year = (article.findtext(".//PubDate/MedlineDate", "") or "")[:4]
        abstract = " ".join("".join(node.itertext()) for node in article.findall(".//AbstractText"))
        topic = classify_topic(title)
        note, priority, implication = NOTE_RULES.get(
            pmid,
            ("Relevant normal cerebellar nucleus evidence requiring full-text review.", "P2", "Extract parameters, protocol definitions and validation targets during full-text review."),
        )
        rows.append(
            {
                "pmid": pmid,
                "doi": doi,
                "title": title,
                "authors": "; ".join(authors),
                "year": year,
                "journal": journal,
                "topic": topic,
                "species_scope": "rodent or general cerebellar physiology; verify in full text",
                "study_type": "primary experiment or computational/review source; verify in full text",
                "evidence_level": "primary" if pmid in NOTE_RULES else "supporting",
                "priority_candidate": priority,
                "key_evidence": note,
                "model_implication": implication,
                "abstract": abstract,
            }
        )
    return sorted(rows, key=lambda row: (row["topic"], row["year"], row["title"]))


def classify_topic(title: str) -> str:
    lower = title.lower()
    scores = {topic: sum(term in lower for term in terms) for topic, terms in TOPIC_RULES.items()}
    return max(scores, key=scores.get) if max(scores.values()) else "general cerebellar physiology"


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def normalized_title(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def verify_crossref(literature: list[dict]) -> list[dict]:
    rows = []
    headers = {"User-Agent": "DN-SCA-TUS-normal-review/1.0 (mailto:research@example.org)"}
    for item in literature:
        doi = item["doi"]
        request = urllib.request.Request(
            "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe=""),
            headers=headers,
        )
        try:
            payload = json.load(urllib.request.urlopen(request, timeout=30))["message"]
            crossref_title = (payload.get("title") or [""])[0]
            source_tokens = set(normalized_title(item["title"]).split())
            crossref_tokens = set(normalized_title(crossref_title).split())
            similarity = len(source_tokens & crossref_tokens) / len(source_tokens | crossref_tokens) if source_tokens | crossref_tokens else 0.0
            status = "verified" if similarity >= 0.85 else "manual_review"
            error = ""
        except Exception as exc:
            crossref_title = ""
            similarity = 0.0
            status = "lookup_failed"
            error = f"{type(exc).__name__}: {exc}"
        rows.append(
            {
                "pmid": item["pmid"],
                "doi": doi,
                "pubmed_title": item["title"],
                "crossref_title": crossref_title,
                "title_jaccard": round(similarity, 4),
                "status": status,
                "error": error,
            }
        )
        time.sleep(0.08)
    return rows


def git_head(path: str) -> str:
    try:
        return subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "not cloned locally"


def build_code_inventory() -> list[dict]:
    return [
        {"project": "dbbs-lab/cerebellar-models", "url": "https://github.com/dbbs-lab/cerebellar-models", "license": "AGPL-3.0", "language": "Python/BSB/NEST/NEURON", "role": "Closest BSB reference with explicit dcn_p/dcn_i cell types and PC/MF/IO connectivity.", "status": "reproduced static configuration and single-cell parameters", "commit": git_head("/tmp/dn_review_repos/cerebellar-models"), "migration": "high"},
        {"project": "dbbs-lab/cereb-nest", "url": "https://github.com/dbbs-lab/cereb-nest", "license": "GPL-2.0", "language": "C++/NEST/Python", "role": "Historical NEST cerebellar module; source of EGLIF and custom synapse patterns.", "status": "partial: original test blocked by NEST 2 API mismatch; EGLIF protocol reproduced through current module", "commit": git_head("/tmp/dn_review_repos/cereb-nest"), "migration": "high"},
        {"project": "dbbs-lab/bsb", "url": "https://github.com/dbbs-lab/bsb", "license": "GPL-3.0", "language": "Python", "role": "Scaffold and network reconstruction framework used by current model.", "status": "environment already available", "commit": "environment package 7.3.1", "migration": "high"},
        {"project": "ModelDBRepository/136175", "url": "https://github.com/ModelDBRepository/136175", "license": "ModelDB source license; verify before reuse", "language": "GENESIS", "role": "Steuber et al. data-driven 516-compartment DCN neuron with rebound protocols.", "status": "blocked: GENESIS not installed; protocol and source audited", "commit": git_head("/tmp/dn_review_repos/modeldb-136175"), "migration": "reference only"},
        {"project": "harisorgn/dcn", "url": "https://github.com/harisorgn/dcn", "license": "not declared in repository metadata", "language": "Julia 0.6", "role": "Reduced and detailed biophysical DCN projection-neuron implementation.", "status": "blocked: Julia 0.6 unavailable; source equations audited", "commit": git_head("/tmp/dn_review_repos/dcn"), "migration": "reference only"},
        {"project": "risecourse/Sudhakar2015", "url": "https://github.com/risecourse/Sudhakar2015", "license": "not declared", "language": "AMPL", "role": "Cerebellar nuclei cell model from Sudhakar et al.; candidate intrinsic-cell reference.", "status": "static candidate", "commit": "not cloned", "migration": "medium"},
        {"project": "herzfeldd/PCPopulationSynchrony", "url": "https://github.com/herzfeldd/PCPopulationSynchrony", "license": "not declared", "language": "Jupyter/Python", "role": "PC population synchrony effect on downstream DCN neurons.", "status": "static candidate", "commit": "not cloned", "migration": "high"},
        {"project": "ModelDBRepository/126637", "url": "https://github.com/ModelDBRepository/126637", "license": "ModelDB source license; verify before reuse", "language": "NEURON/GENESIS", "role": "Simplified cerebellar Purkinje neuron reference for PC input statistics.", "status": "static candidate", "commit": "not cloned", "migration": "medium"},
        {"project": "harshagurnani/GoC_Network_Sim_BehInputs", "url": "https://github.com/harshagurnani/GoC_Network_Sim_BehInputs", "license": "GPL-3.0", "language": "NEURON/Python", "role": "Biophysical Golgi-cell network; only for future cortical input statistics.", "status": "out of current core scope; static candidate", "commit": "not cloned", "migration": "low now"},
        {"project": "dbbs-lab/scaffold", "url": "https://github.com/dbbs-lab/scaffold", "license": "GPL-3.0", "language": "Python/BSB", "role": "Large-scale morphologically detailed cerebellar network scaffold.", "status": "static candidate", "commit": "not cloned", "migration": "medium"},
        {"project": "compneuro/GrC", "url": "https://github.com/compneuro/GrC", "license": "not declared", "language": "NEURON", "role": "Granule-cell reference; reserved for future cortex-to-DN input realism.", "status": "out of current core scope", "commit": "not cloned", "migration": "low now"},
        {"project": "MilagrosMarin/Multimodal-optimization-for-fitting-cerebellar-GrCs", "url": "https://github.com/MilagrosMarin/Multimodal-optimization-for-fitting-cerebellar-GrCs", "license": "not declared", "language": "Python/NEURON", "role": "Parameter-fitting methodology for cerebellar single cells.", "status": "static candidate", "commit": "not cloned", "migration": "medium"},
    ]


def build_fact_sheet() -> str:
    registry = yaml.safe_load((ROOT / "model_registry.yaml").read_text(encoding="utf-8"))
    normal = registry["models"]["mainline.normal"]
    normal_yaml = yaml.safe_load((ROOT / "models/mainline/normal.yaml").read_text(encoding="utf-8"))
    cell_types = normal_yaml["cell_types"]
    connectivity = normal_yaml["connectivity"]
    params = json.loads((ROOT / "models/mainline/frozen_parameters.json").read_text(encoding="utf-8"))
    lines = [
        "# Current normal dentate model fact sheet",
        "",
        "## Scope",
        "- This review covers the normal reference only: PC–DN_E–DN_I–IO–mossy-fiber core.",
        "- SCA parameters, TUS parameters and disease/treatment conclusions are excluded.",
        "",
        "## Current architecture",
        f"- Registry object: `{normal['title']}`; abstraction: `{normal['mathematical_abstraction']}`.",
        "- Populations: 360 Purkinje cells, 225 DN_E cells, 149 normal-reference DN_I cells, 112 IO cells and 100 mossy-fiber parrot neurons.",
        "- Electrophysiology: NEST enhanced EGLIF point neurons; SWC is used for scaffold/connectivity and not membrane solving.",
        "- Morphology sources: PurkinjeCell.swc, dcn_p.swc and dcn_I.swc; dcn_I is explicitly a non-dentate-specific inhibitory proxy.",
        "",
        "## Connectivity already present",
    ]
    for name, rule in connectivity.items():
        pre = ",".join(rule.get("presynaptic", {}).get("cell_types", []))
        post = ",".join(rule.get("postsynaptic", {}).get("cell_types", []))
        degree = rule.get("indegree", rule.get("affinity", "unspecified"))
        lines.append(f"- `{name}`: {pre} → {post}; rule={rule.get('strategy', 'unspecified')}; degree/affinity={degree}.")
    lines.extend(
        [
            "",
            "## Parameter provenance",
            "- `frozen_parameters.json` is manually harmonized to target PC 50–60 Hz, DN_E 30–50 Hz, DN_I 10–20 Hz and IO 0–10 Hz.",
            "- This is a useful software regression anchor, but it is not a substitute for protocol-level cellular validation.",
            "- The normal scaffold and SCA scaffold are not matched connectomes; this review does not use that comparison.",
            "",
            "## Current analysis boundary",
            "- The public analysis currently counts H5 spike datasets and values, producing a structural summary.",
            "- It does not currently score I–F curves, ISI/CV, burst/rebound, pause transmission, PC synchrony, short-term synaptic plasticity or cross-seed distributions.",
            "",
            "## Immediate interpretation",
            "- The most urgent normal-state problem is identifiability: network means can be tuned into a target band without proving cell-type, timing or synaptic realism.",
            "- The first optimization stage should therefore add normal-state benchmarks before changing network topology.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_static_outputs(literature: list[dict], code: list[dict]) -> None:
    LITERATURE_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(LITERATURE_DIR / "literature_inventory.csv", literature)
    write_csv(LITERATURE_DIR / "opensource_model_inventory.csv", code)
    crossref = verify_crossref(literature)
    write_csv(LITERATURE_DIR / "citation_verification.csv", crossref)
    (PACKAGE / "current_model_fact_sheet.md").write_text(build_fact_sheet(), encoding="utf-8")
    metadata = {
        "generated_with": "research/normal_dentate_decision_package_20260715/scripts/build_decision_package.py",
        "python": platform.python_version(),
        "pmid_count": len(literature),
        "opensource_candidate_count": len(code),
        "crossref_verified_count": sum(row["status"] == "verified" for row in crossref),
        "crossref_manual_review_count": sum(row["status"] != "verified" for row in crossref),
        "scope": "normal rodent dentate nucleus core only; SCA and TUS excluded",
    }
    (PACKAGE / "review_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    write_static_outputs(fetch_pubmed(PMIDS), build_code_inventory())
