#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "research" / "dn_tus_cell_response"
RAW = OUT / "source_data"
ASSETS = ROOT / "assets" / "calibration" / "dn_tus"
SUPPLEMENT = ROOT / "research" / "dn_target_bidirectional_tus_decision_package_20260715" / "dn_cell_response_evidence_supplement_20260716.md"

# PMID -> (topic, evidence class, applicable cell classes, inclusion reason)
CURATION = {
    "30157709": ("direct_dn_or_cerebellar_ultrasound", "direct_region_unclassified", "none", "Cerebellar LIFU outcome study; no DN subtype-resolved recording."),
    "30441409": ("direct_dn_or_cerebellar_ultrasound", "direct_region_unclassified", "none", "Cerebellar ultrasound study centered on Purkinje-cell vulnerability; not a DN cell-response dataset."),
    "32746292": ("direct_dn_or_cerebellar_ultrasound", "direct_region_unclassified", "none", "Targets mouse lateral cerebellar nucleus but reports network/behavioral outcomes without DN subtype electrophysiology."),
    "40886912": ("direct_dn_or_cerebellar_ultrasound", "direct_region_unclassified", "none", "Fastigial-nucleus human feasibility; regional evidence only and not rodent DN subtype data."),
    "41962834": ("direct_dn_or_cerebellar_ultrasound", "direct_region_unclassified", "none", "Cerebellar FUS with downstream hippocampal response; no DN subtype-resolved transfer function."),

    "11353018": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_E;DN_I_unresolved", "Two physiological/morphological classes; predates modern molecular subtype assignment."),
    "12686564": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_E;DN_I_unresolved", "Links morphology to intrinsic excitability in DCN neurons; no ultrasound."),
    "12867529": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_E;DN_I_local_candidate", "Defines glycinergic synaptic physiology in rat DCN; no ultrasound response."),
    "17093116": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_E;DN_I_local_candidate;DN_I_NO_candidate", "Direct comparison of GABAergic and non-GABAergic DCN cells; useful for baseline separation only."),
    "19675244": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_I_local_candidate;glycinergic_projection", "Identifies glycinergic cerebellar projection neurons; not a local-only ultrasound response."),
    "19826891": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_I_local_candidate;glycinergic_projection", "GlyT2+ LCN identity evidence; local versus projection role must not be assumed."),
    "21116763": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_E;DN_I_local_candidate;DN_I_NO_candidate", "Functional classification of mouse LCN neurons; no ultrasound."),
    "22278661": ("dn_cell_identity_and_electrophysiology", "review_or_background", "DN_E;DN_I_local_candidate;DN_I_NO_candidate", "Cell diversity/circuit review used for taxonomy, not parameter transfer."),
    "23029495": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_I_NO", "In vivo whole-cell nucleo-olivary physiology; no ultrasound."),
    "25009273": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_E;DN_I_local_candidate", "Separates inhibitory interneuron and Purkinje inputs to principal cells; no ultrasound."),
    "25589749": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_I_NO", "Nucleo-olivary PC-input integration; strong NO baseline constraint but no ultrasound."),
    "27851801": ("dn_cell_identity_and_electrophysiology", "baseline_cell_constraint", "DN_E;DN_I_unresolved", "In vivo whole-cell properties of cerebellar nuclei neurons; subtype assignment incomplete."),
    "33335034": ("dn_cell_identity_and_electrophysiology", "cell_taxonomy_constraint", "DN_E;DN_I_local_candidate;DN_I_NO_candidate", "Transcriptomic/evolutionary cell-type set; supports separation but not ultrasound transfer."),

    "27112990": ("mechanosensitivity", "mechanism_proxy_other_region_or_system", "none", "Ion-current modulation evidence outside identified DN subtypes."),
    "31534500": ("mechanosensitivity", "mechanism_proxy_non_neural", "none", "TRPC1 mechanism in kidney/skeletal muscle; hypothesis only for DN neurons."),
    "33947867": ("cell_type_selectivity", "mechanism_proxy_other_region", "none", "Neuron-type selectivity modeling/experiments not calibrated to DN_E, local DN_I, or NO cells."),
    "35078979": ("mechanosensitivity", "mechanism_proxy_cortical", "none", "Mechanosensitive calcium/channel amplification in cortical neurons; no DN subtype transfer."),
    "36343238": ("cell_type_selectivity", "mechanism_proxy_other_region", "none", "Cell-type-specific FUS monitoring in epilepsy model; different circuit and cell identities."),
    "37098060": ("mechanosensitivity", "mechanism_proxy_other_region", "none", "Piezo1 contribution supports a possible pathway, not DN subtype parameters."),
    "40340797": ("cell_type_selectivity", "mechanism_proxy_corticothalamic", "none", "Selective excitatory activation in corticothalamic circuits; not direct DN evidence."),

    "21300891": ("computational_model", "hypothesis_only_model", "none", "NICE/intramembrane cavitation mechanism model; no DN calibration."),
    "30952150": ("computational_model", "hypothesis_only_model", "none", "SONIC computational model/PySONIC lineage; sensitivity use only."),
    "34585122": ("computational_model", "hypothesis_only_model", "none", "MorphoSONIC predicts morphology-dependent effects; not a point-neuron DN response dataset."),
    "35561960": ("computational_model", "hypothesis_only_model", "none", "Disconnected-neuron short-pulse mechanisms; no DN subtype calibration."),

    "29804919": ("confound_and_safety", "confound_primary_experiment", "none", "Cochlear pathway can dominate widespread activation."),
    "31377096": ("confound_and_safety", "thermal_primary_experiment", "none", "Thermally mediated neuroinhibition demonstrates that suppression is not automatically mechanical."),
    "33978511": ("confound_and_safety", "confound_primary_experiment", "none", "Auditory confounding in rodent sensorimotor responses."),
    "34098539": ("confound_and_safety", "mechanical_thermal_primary_experiment", "none", "Separates mechanical and mechanothermal motor effects in mice."),
    "34245158": ("confound_and_safety", "thermal_methodology", "none", "Thermal neuromodulation implications for subthreshold tests."),
    "37254870": ("confound_and_safety", "confound_primary_experiment", "none", "Skull-vibration contribution and mitigation in small rodents."),
    "38047084": ("confound_and_safety", "confound_primary_experiment", "none", "Clean mouse preparation intended to reduce auditory confounding."),
    "39190585": ("confound_and_safety", "confound_primary_experiment", "none", "Human online effects can be driven by auditory confounds."),

    "32948791": ("bidirectional_parameter_dependence", "proxy_other_region_or_preparation", "none", "PRF dependence and TTX interaction; cannot define DN enhancement/suppression points."),
    "37820600": ("bidirectional_parameter_dependence", "computational_or_in_vitro_proxy", "none", "Multiparameter desynchronization result; no DN cell identity."),
    "37997163": ("bidirectional_parameter_dependence", "proxy_epilepsy_network", "none", "Bidirectional epileptiform control is network/state specific, not a DN transfer function."),
    "39079529": ("bidirectional_parameter_dependence", "proxy_other_region_or_system", "none", "Optimized parameter dependence informs protocol design only."),

    "28092531": ("acoustics_and_reporting", "acoustic_primary_or_model", "none", "Rodent/primate transcranial calibration constrains frequency and skull propagation."),
    "30765166": ("acoustics_and_reporting", "deep_target_primary_experiment", "none", "Deep/subcortical primate targeting supports feasibility, not DN cell response."),
    "31223668": ("acoustics_and_reporting", "review_or_background", "none", "Reviews direct versus auditory pathways."),
    "35349438": ("acoustics_and_reporting", "acoustic_primary_experiment", "none", "Bone transmission/reflection and temperature dependence."),
    "35461726": ("acoustics_and_reporting", "reporting_consensus", "none", "Minimum ultrasound parameter reporting requirements."),
    "36342303": ("acoustics_and_reporting", "acoustic_primary_experiment", "none", "Human-skull propagation validation; translation only."),
    "37155375": ("acoustics_and_reporting", "open_source_acoustic_model", "none", "BabelBrain open-source field modeling; human translation reference."),
    "38557630": ("acoustics_and_reporting", "acoustic_primary_experiment", "none", "Skull propagation spatiotemporal distribution; no cell response."),
}

CELL_TYPES = {
    "dn_excitatory_glutamatergic": {
        "aliases": ["DN_E", "glutamatergic projection neuron", "VGLUT2/SLC17A6 positive cerebellar nuclei neuron"],
        "supporting_pmids": ["17093116", "21116763", "27851801", "33335034"],
        "direct_pmids": [],
    },
    "dn_inhibitory_local": {
        "aliases": ["DN_I_local", "local GABAergic/glycinergic cerebellar nuclei neuron"],
        "supporting_pmids": ["12867529", "17093116", "19826891", "21116763", "25009273", "33335034"],
        "direct_pmids": [],
    },
    "dn_inhibitory_nucleo_olivary": {
        "aliases": ["DN_I_NO", "nucleo-olivary neuron", "GABAergic inferior-olive-projecting cerebellar nuclei neuron"],
        "supporting_pmids": ["17093116", "21116763", "23029495", "25589749", "33335034"],
        "direct_pmids": [],
    },
}

RESPONSE_FIELDS = [
    "record_id", "cell_type", "cell_identity_method", "species", "strain", "age", "sex", "preparation", "anesthesia",
    "pressure_peak_kpa", "pressure_definition", "carrier_freq_hz", "prf_hz", "duty_cycle_fraction", "pulse_width_ms",
    "train_duration_ms", "inter_train_interval_ms", "phase_rad", "temperature_delta_c", "baseline_state_id",
    "cell_or_animal_id", "sample_size_n", "seed", "pre_rate_hz", "during_rate_hz", "post_rate_hz", "locking_value",
    "isi_cv_pre", "isi_cv_during", "burst_fraction_pre", "burst_fraction_during", "pause_depth", "adaptation_index",
    "rebound_peak_hz", "rebound_latency_ms", "recovery_time_ms", "response_direction", "uncertainty_type",
    "uncertainty_value", "evidence_level", "pmid", "doi", "source_file", "source_file_sha256", "extraction_method",
    "convex_hull_group", "notes"
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def parse_supplement_xml(path: Path) -> dict[str, dict]:
    out = {}
    root = ET.parse(path).getroot()
    for article in root.findall("PubmedArticle"):
        medline = article.find("MedlineCitation")
        art = medline.find("Article")
        pubmed = article.find("PubmedData")
        pmid = medline.findtext("PMID", "").strip()
        title = clean("".join(art.find("ArticleTitle").itertext()))
        abstract = clean(" ".join("".join(x.itertext()) for x in art.findall("Abstract/AbstractText")))
        authors = []
        for author in art.findall("AuthorList/Author"):
            name = clean(" ".join(filter(None, [author.findtext("ForeName"), author.findtext("LastName")])))
            if name: authors.append(name)
        doi = ""
        for aid in pubmed.findall("ArticleIdList/ArticleId"):
            if aid.attrib.get("IdType") == "doi": doi = clean(aid.text).lower()
        year = art.findtext("Journal/JournalIssue/PubDate/Year", "")
        if not year:
            m = re.search(r"(?:19|20)\d{2}", art.findtext("Journal/JournalIssue/PubDate/MedlineDate", ""))
            year = m.group(0) if m else ""
        out[pmid] = {"pmid": pmid, "doi": doi, "title": title, "authors": "; ".join(authors), "year": year,
                     "journal": clean(art.findtext("Journal/Title", "")), "abstract": abstract, "publication_types": "; ".join(clean(x.text) for x in art.findall("PublicationTypeList/PublicationType"))}
    return out


def source_for_pmid(pmid: str) -> tuple[str, str]:
    for path in sorted(RAW.glob("pubmed_efetch_*.xml")):
        if f">{pmid}<" in path.read_text(encoding="utf-8", errors="ignore"):
            return str(path.relative_to(OUT)), sha256(path)
    raise KeyError(pmid)


def bib_escape(value: str) -> str:
    return clean(value).replace("&", r"\&").replace("{", r"\{").replace("}", r"\}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True); ASSETS.mkdir(parents=True, exist_ok=True)
    raw_rows = {r["pmid"]: r for r in csv.DictReader((OUT / "literature_inventory_raw.csv").open(encoding="utf-8"))}
    raw_rows.update(parse_supplement_xml(RAW / "pubmed_efetch_manual_supplement.xml"))

    inventory = []
    for pmid, (topic, evidence_class, cells, reason) in CURATION.items():
        row = raw_rows[pmid]
        source_file, source_hash = source_for_pmid(pmid)
        direct = False
        inventory.append({
            "pmid": pmid, "doi": row["doi"], "title": row["title"], "authors": row["authors"], "year": row["year"],
            "journal": row["journal"], "topic": topic, "study_type": row.get("publication_types", ""),
            "evidence_class": evidence_class, "applicable_dn_cell_types": cells, "direct_experimental": str(direct).lower(),
            "parameter_transfer_allowed": "false", "inclusion_reason": reason, "source": "PubMed",
            "source_file": source_file, "source_file_sha256": source_hash, "retrieved_on": str(date.today()), "abstract": row["abstract"],
        })
    inventory.sort(key=lambda r: (r["topic"], int(r["year"] or 0), r["title"]))
    inv_fields = list(inventory[0])
    with (OUT / "literature_inventory.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=inv_fields); writer.writeheader(); writer.writerows(inventory)

    evidence_rows = []
    for cell_type, spec in CELL_TYPES.items():
        evidence_rows.append({
            "cell_type": cell_type,
            "normal_identity_or_ephys_pmids": ";".join(spec["supporting_pmids"]),
            "direct_dn_ultrasound_pmids": "",
            "direct_experimental_point_count": 0,
            "acoustic_parameter_complete_point_count": 0,
            "pre_during_post_complete_point_count": 0,
            "evidence_status": "blocked_missing_dn_cell_data",
            "response_surface_status": "template_only_no_rows",
            "candidate_gate": "fail",
            "reason": "No included study simultaneously identifies this DN cell type and reports a sufficiently specified ultrasound exposure with subtype-resolved electrophysiological pre/during/post response.",
            "allowed_use": "Normal-cell constraints and hypothesis/sensitivity bounds only; no DN ultrasound transfer function.",
            "required_next_evidence": "At least two independent direction-consistent experimental parameter points, including one cell-type-resolved electrophysiology dataset, with complete acoustic metadata and raw/traceable data.",
        })
    with (OUT / "response_evidence_matrix.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(evidence_rows[0])); writer.writeheader(); writer.writerows(evidence_rows)

    bib = []
    for row in sorted(inventory, key=lambda r: (r["authors"], r["year"], r["title"])):
        key = f"pmid{row['pmid']}"
        authors = " and ".join(bib_escape(a) for a in row["authors"].split("; ") if a)
        fields = [f"  author = {{{authors}}}", f"  title = {{{bib_escape(row['title'])}}}", f"  journal = {{{bib_escape(row['journal'])}}}", f"  year = {{{row['year']}}}", f"  pmid = {{{row['pmid']}}}"]
        if row["doi"]: fields.append(f"  doi = {{{row['doi']}}}")
        bib.append(f"@article{{{key},\n" + ",\n".join(fields) + "\n}\n")
    (OUT / "references.bib").write_text("\n".join(bib), encoding="utf-8")

    for cell_type in CELL_TYPES:
        csv_path = ASSETS / f"{cell_type}_response_surface.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(RESPONSE_FIELDS)
        manifest = {
            "schema_version": 1,
            "asset_type": "dn_cell_ultrasound_response_surface",
            "cell_type": cell_type,
            "status": "blocked_missing_dn_cell_data",
            "evidence_level": "template_only",
            "row_count": 0,
            "direct_experimental_point_count": 0,
            "parameter_transfer_allowed": False,
            "interpolation_allowed": False,
            "extrapolation_allowed": False,
            "candidate_registry_use_allowed": False,
            "required_columns": RESPONSE_FIELDS,
            "response_surface_file": csv_path.name,
            "response_surface_sha256": sha256(csv_path),
            "supporting_normal_ephys_pmids": CELL_TYPES[cell_type]["supporting_pmids"],
            "direct_ultrasound_pmids": [],
            "block_reason": "No qualifying cell-type-resolved DN ultrasound response data were found through 2026-07-16.",
            "prohibited_substitutions": ["Purkinje-cell ultrasound lookup", "unclassified DCN regional outcome", "other-brain-region cell-type response", "PySONIC/MorphoSONIC/NICE prediction"],
            "retrieved_through": "2026-07-16",
            "inventory_sha256": sha256(OUT / "literature_inventory.csv"),
            "evidence_matrix_sha256": sha256(OUT / "response_evidence_matrix.csv"),
        }
        (ASSETS / f"{cell_type}_response_surface_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    experiment_path = OUT / "experimental_template" / "dn_ultrasound_response_acquisition_template.csv"
    experiment_path.parent.mkdir(parents=True, exist_ok=True)
    with experiment_path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(RESPONSE_FIELDS)

    status = {
        "schema_version": 1,
        "as_of_date": "2026-07-16",
        "overall_status": "blocked_missing_dn_cell_data",
        "candidate_gate_satisfied": False,
        "cell_types": {cell: {"status": "blocked_missing_dn_cell_data", "direct_experimental_points": 0} for cell in CELL_TYPES},
        "direct_region_level_dn_ultrasound_pmids": ["30157709", "30441409", "32746292", "40886912", "41962834"],
        "interpretation": "Region-level cerebellar/DN targeting evidence exists, but no qualifying study provides independent ultrasound response data for DN_E, DN_I_local, and DN_I_NO.",
        "next_gate": "Acquire cell-type-resolved electrophysiology with complete acoustic metadata and at least two independent direction-consistent points per required response family.",
    }
    (OUT / "evidence_status.json").write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    summary = f"""# 三类 DN 超声证据审计（截至 2026-07-16）

## 结论

- `dn_excitatory_glutamatergic`：`blocked_missing_dn_cell_data`。
- `dn_inhibitory_local`：`blocked_missing_dn_cell_data`。
- `dn_inhibitory_nucleo_olivary`：`blocked_missing_dn_cell_data`。
- `mainline.normal_v2_dn_tus_candidate` 的细胞响应证据门：**未通过**。

现有研究支持低强度超声能够靶向小脑或深部小脑核，并支持细胞类型选择性、机械敏感通道、热效应和听觉/振动混杂均可能影响结果。但是，没有纳入论文同时满足：明确识别上述某一 DN 细胞类型、完整报告关键声学参数、并提供该细胞类型的 pre/during/post 电生理响应。因此没有任何记录被标为 `direct_experimental`，也没有向响应面填入数值。

## 证据边界

- PMID 32746292 等区域级研究只能证明深部小脑核可作为刺激区域，不能区分 DN_E、local DN_I 与 DN_I_NO。
- PMID 23029495 和 25589749 可约束核橄榄细胞正常电生理与 PC 输入整合，但不提供超声传递函数。
- PMID 33947867、35078979、37098060 和 40340797 只可作为其他脑区/细胞体系的机制代理。
- SONIC/NICE、PySONIC 和 MorphoSONIC 仅用于敏感性与实验设计，不得生成 candidate 的正式 DN 响应数据。
- PC、未分类 DCN 或其他脑区结果均不得通过重命名或 gain 缩放转成三类 DN 响应。

## Candidate 门

只有三类响应分别获得可追溯的实验数据，并且增强和抑制方向各有至少两个独立、方向一致的参数点后，才能解除当前 blocked 状态。正式插值只能位于各细胞类型自身实验凸包内，凸包外必须拒绝运行。
"""
    SUPPLEMENT.write_text(summary, encoding="utf-8")

    file_manifest = []
    for path in sorted(list(OUT.rglob("*")) + list(ASSETS.glob("*"))):
        if path.is_file() and path.name != "FILE_MANIFEST.csv":
            file_manifest.append({"path": str(path.relative_to(ROOT)), "sha256": sha256(path), "bytes": path.stat().st_size})
    with (OUT / "FILE_MANIFEST.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["path", "sha256", "bytes"]); writer.writeheader(); writer.writerows(file_manifest)
    print(json.dumps({"curated_articles": len(inventory), "direct_experimental": 0, "cell_types_blocked": 3}, indent=2))

if __name__ == "__main__":
    main()
