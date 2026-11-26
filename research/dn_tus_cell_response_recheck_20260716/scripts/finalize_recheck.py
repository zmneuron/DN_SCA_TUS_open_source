#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "source_data"
DATE = "2026-07-16"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(name: str, fields: list[str], rows: list[dict[str, object]]) -> None:
    with (ROOT / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    source_rows = []
    pubmed_unique: set[str] = set()
    for path in sorted(RAW.glob("pubmed_esearch_*.json")):
        result = json.loads(path.read_text(encoding="utf-8"))["esearchresult"]
        pubmed_unique.update(result["idlist"])
        source_rows.append({
            "source": "PubMed",
            "query_id": path.stem.removeprefix("pubmed_esearch_"),
            "result_count": int(result["count"]),
            "retrieved_count": len(result["idlist"]),
            "raw_file": str(path.relative_to(ROOT)),
            "sha256": sha256(path),
            "retrieved_on": DATE,
            "status": "complete",
        })
    for source in ("crossref", "openalex"):
        for path in sorted(RAW.glob(f"{source}_*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            items = payload["message"]["items"] if source == "crossref" else payload["results"]
            source_rows.append({
                "source": "CrossRef" if source == "crossref" else "OpenAlex",
                "query_id": path.stem.removeprefix(f"{source}_"),
                "result_count": len(items),
                "retrieved_count": len(items),
                "raw_file": str(path.relative_to(ROOT)),
                "sha256": sha256(path),
                "retrieved_on": DATE,
                "status": "complete_raw_response",
            })
    write_csv("search_log.csv", list(source_rows[0]), source_rows)

    rows = [
        {
            "record_id": "PMID:30157709", "doi": "10.1177/1545968318790022", "year": 2018,
            "title": "Modulation of Cerebellar Cortical Plasticity Using Low-Intensity Focused Ultrasound for Poststroke Sensorimotor Function Recovery",
            "target": "mouse lateral cerebellar nucleus", "recording": "forelimb MEPs, behavior and cerebellar cortical plasticity outcomes",
            "dn_subtype_identity": "none", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "publisher page lists supplementary PDF/DOCX; no subtype-resolved DN recording identified in indexed article metadata or study endpoints",
            "decision": "exclude_direct_dn_cell_response", "reason": "regional LCN stimulation without identified DN_E, DN_I_local or DN_I_NO recording",
        },
        {
            "record_id": "PMID:30441409", "doi": "10.1109/embc.2018.8513138", "year": 2018,
            "title": "A neuroprotective brain stimulation for vulnerable cerebellar Purkinje cell after ischemic stroke: a study with low-intensity focused ultrasound",
            "target": "mouse lateral cerebellar nucleus", "recording": "Purkinje-cell survival, MPO and edema outcomes",
            "dn_subtype_identity": "none", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "conference-paper metadata and abstract checked; no supplementary subtype dataset located",
            "decision": "exclude_direct_dn_cell_response", "reason": "histology/outcome study; no local DN electrophysiology",
        },
        {
            "record_id": "DOI:10.1016/j.brs.2018.12.591", "doi": "10.1016/j.brs.2018.12.591", "year": 2019,
            "title": "Cerebellar low-intensity focused ultrasound stimulation can normalize asymmetrical hemispheric delta power after mouse ischemic stroke",
            "target": "mouse deep/lateral cerebellar region", "recording": "hemispheric EEG delta power",
            "dn_subtype_identity": "none", "pressure_reported": "partial", "frequency_reported": "partial", "duty_cycle_reported": "partial",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "conference abstract and CrossRef record checked; no supplementary subtype dataset located",
            "decision": "exclude_direct_dn_cell_response", "reason": "regional EEG endpoint, not subtype-resolved DN electrophysiology",
        },
        {
            "record_id": "PMID:32746292", "doi": "10.1109/tnsre.2020.3002207", "year": 2020,
            "title": "Deep Cerebellar Low-Intensity Focused Ultrasound Stimulation Restores Interhemispheric Balance after Ischemic Stroke in Mice",
            "target": "mouse lateral cerebellar nucleus", "recording": "EEG/network and behavioral recovery outcomes",
            "dn_subtype_identity": "none", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "PubMed, CrossRef and IEEE metadata checked; no subtype-resolved supplementary recording identified",
            "decision": "exclude_direct_dn_cell_response", "reason": "regional LCN evidence only; no identified DN-cell response",
        },
        {
            "record_id": "PMID:33774207", "doi": "10.1016/j.brs.2021.03.004", "year": 2021,
            "title": "Entrainment of cerebellar Purkinje cell spiking activity using pulsed ultrasound stimulation",
            "target": "cerebellar Purkinje cells", "recording": "Purkinje-cell spikes",
            "dn_subtype_identity": "wrong cell class", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "article identity and methods scope checked",
            "decision": "exclude_wrong_target", "reason": "PC evidence cannot substitute for any DN subtype",
        },
        {
            "record_id": "DOI:10.1212/WNL.94.15_supplement.229", "doi": "10.1212/wnl.94.15_supplement.229", "year": 2020,
            "title": "Cerebellar Inhibition Using Low-Intensity Focused Ultrasound",
            "target": "human cerebellar region", "recording": "human physiological inhibition endpoint",
            "dn_subtype_identity": "none", "pressure_reported": "partial", "frequency_reported": "partial", "duty_cycle_reported": "partial",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "conference abstract record checked; no cell-resolved supplement located",
            "decision": "exclude_direct_dn_cell_response", "reason": "human regional endpoint without DN subtype identity",
        },
        {
            "record_id": "DOI:10.1101/2025.11.15.688639", "doi": "10.1101/2025.11.15.688639", "year": 2025,
            "title": "Deep cerebellar tFUS engages cortical circuits via convergent local and sensory-driven mechanisms",
            "target": "rat lateral cerebellar nucleus and auditory cortex", "recording": "bilateral motor-cortex and contralateral auditory-cortex EEG",
            "dn_subtype_identity": "none", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "CrossRef abstract, Research Square version and indexed full-text methods/figures checked; recordings are cortical EEG, not local DN cells",
            "decision": "exclude_direct_dn_cell_response", "reason": "important regional and auditory-confound evidence, but no DN-local subtype electrophysiology",
        },
        {
            "record_id": "DOI:10.21203/rs.3.rs-8129088/v1", "doi": "10.21203/rs.3.rs-8129088/v1", "year": 2025,
            "title": "Deep cerebellar tFUS engages cortical circuits via convergent local and sensory-driven mechanisms",
            "target": "rat lateral cerebellar nucleus and auditory cortex", "recording": "cortical EEG",
            "dn_subtype_identity": "none", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "duplicate preprint version of DOI 10.1101/2025.11.15.688639; no independent subtype data",
            "decision": "duplicate_excluded", "reason": "same study/version family",
        },
        {
            "record_id": "DOI:10.1109/NER61569.2025.11589120", "doi": "10.1109/ner61569.2025.11589120", "year": 2025,
            "title": "Focused Ultrasound Stimulation of the Cerebellar Nuclei Alters the Propagation Times in the Cerebello-Thalamic Pathway",
            "target": "cerebellar nuclei", "recording": "cerebello-thalamic pathway propagation timing",
            "dn_subtype_identity": "none reported in indexed metadata", "pressure_reported": "unknown", "frequency_reported": "unknown", "duty_cycle_reported": "unknown",
            "pre_during_post_dn_ephys": "no qualifying evidence", "supplement_audit": "CrossRef and IEEE metadata checked; full PDF endpoint denied automated access; title/metadata do not identify DN subtypes",
            "decision": "exclude_direct_dn_cell_response", "reason": "pathway-level endpoint and no explicit DN_E/DN_I identity; retained as manual-access limitation",
        },
        {
            "record_id": "PMID:40886912", "doi": "10.1016/j.brs.2025.08.020", "year": 2025,
            "title": "Transcranial ultrasonic stimulation of cerebellar fastigial nucleus: First-in-Human feasibility study",
            "target": "human fastigial nucleus", "recording": "human feasibility/network endpoints",
            "dn_subtype_identity": "wrong nucleus and no subtype", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "article metadata checked; not a rodent dentate/lateral-nucleus cell dataset",
            "decision": "exclude_wrong_target", "reason": "fastigial human study cannot parameterize the three DN classes",
        },
        {
            "record_id": "DOI:10.21203/rs.3.rs-9650438/v1", "doi": "10.21203/rs.3.rs-9650438/v1", "year": 2026,
            "title": "Neuromodulation of Deep Cerebellar Nuclei: principles for Focused Ultrasound stimulation and EEG monitoring",
            "target": "human deep cerebellar nuclei framework", "recording": "methods/principles and EEG monitoring review",
            "dn_subtype_identity": "none", "pressure_reported": "framework", "frequency_reported": "framework", "duty_cycle_reported": "framework",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "CrossRef abstract and Research Square metadata checked; report is methodological, not a subtype experiment",
            "decision": "exclude_direct_dn_cell_response", "reason": "no original DN subtype electrophysiology",
        },
        {
            "record_id": "PMID:41962834", "doi": "10.1016/j.brs.2026.103097", "year": 2026,
            "title": "Cerebellar focused ultrasound stimulation modulates neural response at hippocampus and suppresses epileptiform activity",
            "target": "cerebellar stimulation region", "recording": "hippocampal neural response and epileptiform activity",
            "dn_subtype_identity": "none", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "PubMed/CrossRef metadata and abstract checked; recorded endpoint is hippocampal, not subtype-resolved DN",
            "decision": "exclude_direct_dn_cell_response", "reason": "downstream regional response cannot substitute for DN-cell response",
        },
        {
            "record_id": "PMID:42003738", "doi": "10.1002/advs.75307", "year": 2026,
            "title": "Noninvasive Focal Gene Delivery into the Cerebellum of Non-Human Primates using Focused Ultrasound",
            "target": "primate cerebellum", "recording": "blood-brain-barrier/gene-delivery outcome",
            "dn_subtype_identity": "none", "pressure_reported": "yes", "frequency_reported": "yes", "duty_cycle_reported": "yes",
            "pre_during_post_dn_ephys": "no", "supplement_audit": "article type and endpoints checked",
            "decision": "exclude_not_neuromodulation_response", "reason": "gene delivery is not neuronal response calibration",
        },
    ]
    write_csv("screening_decisions.csv", list(rows[0]), rows)

    matrix = []
    for cell_type in ("dn_excitatory_glutamatergic", "dn_inhibitory_local", "dn_inhibitory_nucleo_olivary"):
        matrix.append({
            "cell_type": cell_type,
            "qualifying_direct_studies": 0,
            "qualifying_direct_parameter_points": 0,
            "status": "blocked_missing_dn_cell_data",
            "candidate_parameter_transfer": "forbidden",
            "reason": "No study met all four gates: explicit cell identity; pressure/frequency/duty cycle; local electrophysiology; pre/during/post response.",
        })
    write_csv("cell_type_evidence_matrix.csv", list(matrix[0]), matrix)

    manifest_rows = []
    for path in sorted(p for p in ROOT.rglob("*") if p.is_file() and p.name != "FILE_MANIFEST.csv"):
        manifest_rows.append({"path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size, "sha256": sha256(path)})
    write_csv("FILE_MANIFEST.csv", ["path", "bytes", "sha256"], manifest_rows)

    status = {
        "schema_version": 1,
        "as_of_date": DATE,
        "review_type": "independent_recheck",
        "sources": ["PubMed", "CrossRef", "OpenAlex", "publisher/indexed full text and supplementary-material pages"],
        "pubmed_unique_records_screened": len(pubmed_unique),
        "region_or_targeted_records_manually_adjudicated": len(rows),
        "overall_status": "blocked_missing_dn_cell_data",
        "candidate_gate_satisfied": False,
        "direct_experimental_points": {
            "dn_excitatory_glutamatergic": 0,
            "dn_inhibitory_local": 0,
            "dn_inhibitory_nucleo_olivary": 0,
        },
        "newly_identified_region_level_records": [
            "10.1101/2025.11.15.688639",
            "10.1109/NER61569.2025.11589120",
            "10.21203/rs.3.rs-9650438/v1",
        ],
        "final_judgment": "No qualifying direct subtype-resolved DN ultrasound response dataset was found. Scientific progression to formal adapters or registry candidate remains blocked.",
    }
    (ROOT / "final_evidence_status.json").write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
