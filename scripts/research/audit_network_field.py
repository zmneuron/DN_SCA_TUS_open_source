"""Check local measured voltage archives without inferring pressure or animal exposure."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import openpyxl
import xlrd

from dn_sca_tus.full_network import AcousticExposure, build_default_manifest, load_measured_field_prior
from dn_sca_tus.full_network.tus import ExposureSchedule
from scripts.research.audit_network_population import write_csv
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save

SOURCE = RESEARCH.parent / "ultrasound_parameter_audit_20261219"
RAW = SOURCE / "raw"
INVENTORY = RESEARCH / "ultrasound_parameter_inventory_receipt.json"
FIELD = SOURCE / "receipt.json"
OBS = RESEARCH / "cycle_04/field_observations.md"
PLANES = {"xy": ("25.10.1声场分布xy", "B2:R18"), "xz": ("25.10.1声场分布xz", "C2:S57")}


def files(archive):
    report = json.loads(FIELD.read_text())
    inventory = json.loads(INVENTORY.read_text())["files"]
    if hash_file(archive) != report["attachment_sha256"]:
        raise ValueError("archive mismatch")
    with ZipFile(archive) as handle:
        members = [m for m in handle.infolist() if not m.is_dir()]
        if (len(members)!=len(inventory) or
                {Path(m.filename).name for m in members}!={f["name"] for f in inventory} or
                {p.name for p in RAW.iterdir()}!={f["name"] for f in inventory}):
            raise ValueError("unexpected membership")
        info=[]
        for m in members:
            name=Path(m.filename).name
            saved=next(f for f in inventory if f["name"]==name)
            same=(m.file_size==saved["bytes"] and
                  sha256(handle.read(m)).hexdigest()==hash_file(RAW/name)==saved["sha256"])
            info.append(dict(name=name,sha256=saved["sha256"],matches=bool(same)))
        if not all(i["matches"] for i in info):
            raise ValueError("unverified raw member")
    return info


def plane(workbook,name,prior):
    sheet_id,region=PLANES[name]
    sheet=workbook[sheet_id]
    cells=sheet[region]
    array=np.array([[c.value for c in row] for row in cells])
    old=xlrd.open_workbook(RAW/f"{name}.xls")
    reference=old.sheet_by_index(0)
    copy=np.array([reference.row_values(i) for i in range(reference.nrows)])
    if array.dtype.kind not in "iuf" or array.shape!=copy.shape or not np.isfinite(array).all():
        raise ValueError("mismatched voltage grid")
    different=[cells[i][j].coordinate for i,j in np.argwhere(array!=copy)]
    indices=np.argwhere(array==array.max())
    peaks=[dict(column=int(j)+1,row=int(i)+1,cell=cells[i][j].coordinate) for i,j in indices]
    value_range=(float(array.min()),float(array.max()))
    return dict(region=region,sheet=sheet_id,old_filename=f"{name}.xls",old_sheet=reference.name,
                rows=len(array),columns=array.shape[1],cells=array.size,unit="mV",
                voltage_range=value_range,peak_locations_1_based=peaks,
                different_xlsx_cells=different,spatial_step_mm=None,
                array_sha256=sha256(array.astype("<f8").tobytes()).hexdigest(),
                independent_repeats_established=False,
                passed=bool(not different and value_range==getattr(prior,f"{name}_output_range_mv")
                            and sheet["A3"].value=="老探头" and sheet["A4"].value=="输入750mV"))


def skull(workbook,raw_workbook,prior):
    sheet=workbook["25.9.30颅骨衰减"]
    data=[]
    for r in range(2,14):
        if (sheet[f"D{r}"].value!=sheet[f"K{r}"].value or
                sheet[f"C{r}"].value!=sheet[f"J{r}"].value):
            raise ValueError("mismatched coordinate in skull sheet")
        e,f,l=(sheet[f"{col}{r}"].value for col in "EFL")
        data.append(dict(row=r,position_from_collimator_mm=float(sheet[f"D{r}"].value.removesuffix("mm")),
                    no_skull_E=e,unlabelled_F=f,skull_L=l,
                    output_ratio_L_E=l/e if l is not None else None,
                    output_ratio_L_F=l/f if l is not None and f is not None else None))
    paired=[v["output_ratio_L_E"] for v in data if v["output_ratio_L_E"] is not None]
    formula=raw_workbook[sheet.title]["I15"].value
    actual=sheet["I15"].value
    value=sheet["L8"].value/sheet["F8"].value
    return data,dict(sheet=sheet.title,formula_cell="I15",formula=formula,cache=actual,recomputed=value,
          distance_mm=data[6]["position_from_collimator_mm"],paired_LE_count=len(paired),
          paired_LE_range=[min(paired),max(paired)],missing_L_rows=[r["row"] for r in data if r["skull_L"] is None],
          extra_F_label=sheet["F1"].value,
          maximum_skull_row=max((r for r in data if r["skull_L"] is not None),key=lambda r:r["skull_L"])["row"],
          interpretation="Same-position voltage-output ratio only. F is unlabelled. No universal attenuation.",
          passed=formula=="=L8/F8" and abs(actual-value)<1e-14 and round(value,6)==prior.skull_attenuation_factor)


def envelope():
    class Clock:
        _tick=0
        def inject(self,*args):
            raise AssertionError("zero-gain check cannot inject an event")
    spec=next(r for r in build_default_manifest().tus_routes if r.route=="direct_lcn")
    results=[]
    for dt in (.1,.05,.025):
        for onset in (0.,.037):
            pulse=AcousticExposure("direct_lcn",0.,500.,1000.,.5,"Lat_E_L",onset,onset+300.)
            schedule=ExposureSchedule(spec,pulse,0.,dt,1,round(301./dt))
            clock=Clock()
            on=[]; last=0
            for tick in range(round(301./dt)):
                clock._tick=tick
                schedule.deliver(clock,tick)
                on.append(schedule.on_ticks>last)
                last=schedule.on_ticks
            report=schedule.receipt()
            n_pulses=int(np.count_nonzero(np.diff(np.r_[0,on])==1))
            results.append(dict(dt_ms=dt,onset_ms=onset,on_ms=report["on_ms"],pulses=n_pulses,
                                passed=abs(report["on_ms"]-150.)<=1e-10 and
                                n_pulses==300 and report["scheduled_events_per_cell"]==0))
    return results


def main(output,archive):
    folder=fresh(output)
    prior=load_measured_field_prior(FIELD)
    info=files(archive)
    book=RAW/"超声声场分布.xlsx"
    workbook=openpyxl.load_workbook(book,data_only=True)
    planes={p:plane(workbook,p,prior) for p in PLANES}
    paired,ratio=skull(workbook,openpyxl.load_workbook(book,data_only=False),prior)
    timing=envelope()
    write_csv(folder/"skull_pair_diagnostics.csv",paired)
    passed=all(r["passed"] for r in [*planes.values(),ratio,*timing])
    meta=context(__file__,OBS,FIELD,INVENTORY,Path(__file__).with_name("audit_network_population.py"))
    meta["command"]=[archive.name if arg==str(archive) else arg for arg in meta["command"]]
    save(folder/"receipt.json",dict(meta,versions={"xlrd":xlrd.__version__,"openpyxl":openpyxl.__version__},
        archive_sha256=hash_file(archive),files=info,prior=asdict(prior),planes=planes,skull=ratio,
        timing_arithmetic_no_gain=timing,engineering_checks=passed,pressure_pa=None,temperature_change_C=None,
        targeting_verified=False,transfer_function_validated=False,skull_ratio_used_for_drive=False,
        screenshot_metadata=dict(origin="manual image reading, see field_observations.md",nominal_khz=500,
            prf_hz=1000,sonication_ms=300,burst_ms=.5,interval_s=5,
            spta_label_mW_per_cm2=640,calibrated_spta_mW_per_cm2=None,coordinate_label_mm_AP_ML_DV=[-6.,-2.2,-3.75],
            onset_interval_ms_if_start_to_start=5000,onset_interval_ms_if_rest_gap=5300,
            link_to_measured_workbook_established=False),
        limits="Duplicate tables are not independent repeats. Coordinate origin, pitches and individual registration unavailable."))
    index(folder)
    print("checked",len(info),"files",sum(p["cells"] for p in planes.values()),"cells",ratio,timing)
    return int(not passed)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    raise SystemExit(main(**vars(parser.parse_args())))
