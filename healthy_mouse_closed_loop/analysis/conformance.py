"""Native zm_neuron_network output manifest and reproducible engineering checks."""
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image
from model.batch import conditions
from model.run import dump, file_sha, run_id


PIN = "40b2f430c57292a9dbce764a5e106722b3f61bb9"
CMD = "python -m analysis.run"


def number(unit, description):
    return dict(type="number", unit=unit, description=description)


def text(description):
    return dict(type="text", unit="1", description=description)


def _csv(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames,list(reader)


def _summary_fields(header):
    qualitative = {"run_id","grid","mode","control","split","outcome","target_outcome",
                   "sample","cohort","group","on_target","loaded","run","status","arm","subset"}
    names={}
    for k in header:
        if k.endswith("_status") or k in qualitative:
            names[k]=text(k+"，见模型输出定义")
            continue
        if k.startswith("delta_"):
            plain=k[6:]
        else:
            plain=k
        if plain in {"amp","amplitude","delivered_100ms","physical_displacement_mm"} or plain.endswith("_mm"):
            unit="mm"
        elif (plain.endswith("_ms") and "nS_" not in plain) or plain.startswith(("cycle_ms_","stance_ms_")):
            unit="ms"
        elif plain in {"target_rung","hit_rung"}:
            unit="rung id"
        elif "dose" in plain:
            unit="nS·ms"
        elif "emg" in plain:
            unit="normalized EMG"
        elif "count" in plain or "contacts" in plain or "touches" in plain:
            unit="count"
        else:
            unit="1"
        names[k]=number(unit,k+"，由逐试次同名读数或配对差计算")
        if k+"_status" in header:
            names[k].update(status_column=k+"_status",
                            missing_statuses=["not_triggered","no_support","not_detected","not_applicable"])
    return names


def _record_probe(project, out, version, donor_ids=()):
    """An actual diagnostic re-run binds the plotted fixture to its own independent run."""
    timing=bool(donor_ids)
    probe="timing_replay" if timing else "receiver_probe"
    rid="count_matched_closed_loop_replay" if timing else "single_VL_count_matched_replay"
    folder=out/"checks"/probe
    folder.mkdir(parents=True,exist_ok=True)
    files=[f"analysis/{probe}.py","model/neural.py","model/neural_kernel.c","model/neural_parameters.json"]
    if timing:
        files+=["analysis/metrics.py","model/run.py","model/body.py","model/body_kernel.c",
                "model/body_parameters.json","model/protocol.py","model/scaffold_edges.npz"]
    def rel(p):
        return str(p.relative_to(project))
    record=folder/"run.json"
    source=project/"results"/f"{probe}.json"
    parents=[dict(run_id=i,record=f"results/{i}/run.json",sha256=file_sha(project/f"results/{i}/run.json"))
             for i in donor_ids]
    previous=json.loads(record.read_text()) if record.exists() else None
    exact={k:file_sha(project/k) for k in files}
    if previous and previous["code_sha256"]==exact and previous["parents"]==parents and (folder/"replay.json").is_file():
        if file_sha(folder/"replay.json")==file_sha(source):
            return rel(record),previous["run_id"]
    config=folder/"config.json"
    settings = dict(donors=donor_ids,patterns=["identity","packet","common_delay","disperse"],
                    terminal_duration_ms=120,scope="conditioned development network replay") if timing else dict(cell="VL_R",dt_ms=[.1,.05],gL_nS=[10,20,30],hold_mV=-56,spikes_per_active_source=1,
                     source_count=12,scope="isolated engineering receiver; no animal")
    dump(config,settings)
    archive={}
    for f in files:
        dest=folder/"source"/f
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(project/f,dest)
        archive[f]=rel(dest)
    command=[sys.executable,"-m","analysis."+probe]
    if timing:
        command+=["--jobs","4","--output"]
    command.append(rel(folder/"replay.json"))
    start=datetime.now(timezone.utc).isoformat()
    subprocess.run(command,cwd=project,check=True)
    if file_sha(folder/"replay.json")!=file_sha(source):
        raise ValueError(f"{probe}: replay differs from the data used for the figure")
    dump(record,dict(record_schema="zm-neuron-run/1",run_id=rid,status="completed",stage="diagnostic",
         model_version=version,started_at_utc=start,completed_at_utc=datetime.now(timezone.utc).isoformat(),
         working_directory=str(project),command=command,environment=dict(python=platform.python_version(),numpy=np.__version__),
         code_sha256=exact,source_archive=archive,config_ref=rel(config),config_sha256=file_sha(config),
         parents=parents,input_sha256={},output_sha256={rel(folder/"replay.json"):file_sha(folder/"replay.json")},
         plotted_copy=rel(source),plotted_sha256=file_sha(source)))
    return rel(record),rid


def finish_manifest(project, out, rows, figure_entries, docsdir):
    project,out,docsdir=map(lambda p:Path(p).resolve(),(project,out,docsdir))
    def rel(p): return str(Path(p).resolve().relative_to(project))
    plan=json.loads((project/"docs/task_plan.json").read_text())
    cfg=json.loads((project/"model/config/model.json").read_text())
    primary="s101_MP_pos2_base"
    main=next(r for r in rows if r["run_id"]==primary)
    accepted={run_id(*c) for c in conditions(cfg)}
    observed={r["run_id"] for r in rows}
    if accepted!=observed or len(rows)!=len(accepted):
        raise ValueError("Canonical delivery must cover all frozen seed, waveform, mode, clock and control combinations")
    out_checks=out/"checks"
    out_checks.mkdir(parents=True,exist_ok=True)
    summary=out/"tables/summary.csv"
    header,summary_rows=_csv(summary)
    by_id={r["run_id"]:r for r in summary_rows}
    if set(by_id)!=accepted or len(by_id)!=len(summary_rows):
        raise ValueError("Summary differs from the frozen cohort")
    datasets=[]; runs=[]; raw={}; identity_tables={}
    ref_fields={"source":text("实验论文"),"figure":text("原文图号"),"condition":text("训练会话"),
                "quantity":text("视频运动学指标"),"value_ms":number("ms","图示会话均值"),
                "reading_precision_ms":number("ms","纵轴读图精度"),"unit_of_analysis":text("汇总层级"),"observation":text("读数来源")}
    datasets.append(dict(id="video_reference",kind="raw",origin="external",path="data/behavior_reference.csv",
         description="训练小鼠会话 10，图 2D 两种时长。",fields=ref_fields,run_ids=[],
         key_columns=["source","condition","quantity"],expected_groups={"quantity":["swing","stance"]},
         source_ref="docs/research/figure_plan.md",evidence_type="digitized_figure",data_use="开发选择节律和外部描述性比较"))
    for row in rows:
        d=Path(row["directory"]);rid=row["run_id"];prefix=rel(d)
        record=json.loads((d/"run.json").read_text()); runs.append(dict(run_id=rid,record=prefix+"/run.json"))
        identity_tables[rid]=rel(d/record["graph"]/"cells.csv")
        event=json.loads((d/"raw/events.json").read_text())
        if event["td1"]:
            err=event["td1"]["x_mm"]-event["td1"]["wheel_mm"]-event["target_rung"]*cfg["rung_pitch_mm"]
            if not math.isclose(err,float(by_id[rid]["error_mm"]),abs_tol=1e-7):
                raise ValueError(f"{rid}: summary endpoint differs from first sustained touchdown")
        elif by_id[rid]["error_mm"].strip():
            raise ValueError(f"{rid}: numeric endpoint without completed next support")
        sources = {
            "signal":("signals.npz","多时钟尖峰、运动单位、四足轨迹、轮位与肌电。",
                     dict(spike_time_ms=number("ms","升序发送时刻"),spike_gid=number("gid","对应细胞表"),
                          t_ms=number("ms","身体样本时刻"),x_mm=number("mm","四足切向足垫中心"),
                          load_N=number("N","各足垂向载荷"),emg=number("normalized EMG","各肌整流包络"))),
            "event":("events.json","原生交换时钟确认的触地、分派、下一承重和目标杆号。",
                     dict(td0=text("所选左前足接触和确认时标"),td1=text("下一次持续承重或空值"),
                          target_rung=number("rung id","分派前冻结的目标杆"))),
            "terminal":("terminal.json","外侧核至丘脑传递的运行时剂量测量。",dict(post_100ms=text("计数和电导核面积"))) }
        raw[rid]={}
        for role,(filename,description,fields) in sources.items():
            did=role+"_"+rid
            raw[rid][role]=did
            datasets.append(dict(id=did,kind="raw",origin="model",path=prefix+"/raw/"+filename,
                run_ids=[rid],description=description,fields=fields,identity_table=identity_tables[rid]))
    datasets.append(dict(id="primary_module_readout",kind="raw",origin="model",
        path="results/"+primary+"/raw/module_metrics.csv",run_ids=[primary],
        fields=dict(quantity=text("预登记量"),value=number("见各行 unit","实际读数"),unit=text("逐行单位")),
        description="主试次六项预登记观测。",key_columns=["quantity"]))
    datasets.append(dict(id="trials",kind="table",origin="model",path=rel(summary),run_ids=sorted(accepted),
        input_data_ids=[v for r in raw.values() for v in r.values()],description="每个完整分派的主要终点、神经读数及配对对照。",
        fields=_summary_fields(header),key_columns=["run_id"],expected_groups={"run_id":sorted(accepted)}))
    pop_path=out/"tables/population_rates.csv"
    expected_pops=list(json.loads((project/"model/neural_parameters.json").read_text())["populations"])
    datasets.append(dict(id="population_rates",kind="table",origin="model",path=rel(pop_path),run_ids=sorted(accepted),
        input_data_ids=[r["signal"] for r in raw.values()],description="各试次、每个已建群在安静和稳速窗内的全群平均放电率。",
        fields=dict(run_id=text("主试次编号"),population=text("群体名"),
                    quiet_2_6s_Hz=number("Hz","2–6 s 内按全群细胞平均"),stable_11_15s_Hz=number("Hz","11–15 s 内按全群细胞平均")),
        key_columns=["run_id","population"],expected_groups={"run_id":sorted(accepted),"population":expected_pops}))
    probe_ref,probe_id=_record_probe(project,out,plan["model_version"])
    runs.append(dict(run_id=probe_id,record=probe_ref))
    datasets.append(dict(id="receiver",kind="raw",origin="model",path="results/receiver_probe.json",run_ids=[probe_id],
                         description="逐源计数配平的丘脑接收夹具，经等值重放验证。",
                         fields=dict(cases=text("每一刺激波形、步长及接收状态的输入、面积与输出列表"))))
    donors=[run_id(s,"MP",2,"base") for s in cfg["development_seeds"]]
    t_ref,t_id=_record_probe(project,out,plan["model_version"],donors)
    runs.append(dict(run_id=t_id,record=t_ref))
    datasets.append(dict(id="timing_task",kind="raw",origin="model",path="results/timing_replay.json",run_ids=[t_id],
                         input_data_ids=[raw[r][k] for r in donors for k in ("signal","event")],
                         description="三组开发种子在相同扰动下的逐源计数配平回放。",
                         fields=dict(cases=text("各类回放的源计数、跨区、肌电及下一承重"))))
    figures=[]; method_figures=[]
    for entry in figure_entries:
        fid=entry["id"]; index=int(fid[1:]); file=Path(entry["file"]).name
        png=out/"figures"/file
        with Image.open(png) as im:
            if min(im.size)<250 or len(im.convert("L").getcolors(256))<4:
                raise ValueError(f"Empty or unexpectedly small rendering: {png}")
        files=[rel(png)]
        for extra in (png.with_suffix(".svg"),docsdir/"figures"/file):
            if extra.is_file(): files.append(rel(extra))
        fig=dict(id=fid,files=files,caption=entry["title"],design_ref="docs/research/figure_plan.md",command=CMD)
        if index==0:
            method_figures.append(dict(**fig,code="analysis/plots.py",kind="method_schematic",
                input_refs=["model/neural_kernel.c","model/body_kernel.c","model/protocol.py"]))
            continue
        def sources(rids,keys):
            return [raw[r][k] for r in rids for k in keys]
        zero=run_id(101,'MP',0,'base')
        dev=[r["run_id"] for r in rows if r['seed'] in cfg['development_seeds'] and r['grid']=='base' and r['control']=='live']
        conf=[r["run_id"] for r in rows if r['seed'] in cfg['confirmation_seeds'] and r['mode']=='MP']
        timing=[r["run_id"] for r in rows if r['seed']==101 and r['mode']=='MP' and r['amp'] in (0,2)]
        rezero=[r['run_id'] for r in rows if r['mode']=='MP' and r['amp']==0 and r['grid']=='base']
        settings={
          1:(sources([primary],["signal"]),"种子 101 完整模式，稳速窗和全程轮速。","plots"),
          2:(["trials","video_reference"],"零扰动、完整模式、基础格点，每种子一次。","plot_external"),
          3:(sources([primary,zero],["event","signal"]),"种子 101，+2 与零位移的分派及群体脉冲。","plot_receiver"),
          4:(sources([zero,primary,run_id(101,'MP',-2,'base')],["signal","event"]),"种子 101，完整模式，正负分别减零参照。","plots"),
          5:(["trials"],"全部开发种子，三模式在 ±2 mm 上配同种子零参照。","plots"),
          6:(["trials"],"冻结后种子完整模式，熟悉及新条件；保留无结果状态。","plots"),
          7:(["trials"],"第一个开发种子，单因素时钟和感觉/运动回放对照。","plots"),
          8:(["receiver"],"同一接收细胞夹具多个电导/时序，报告首发及缺失。","plot_receiver"),
          9:(["timing_task"],"三个开发种子分别配对四种终末时序；仅检验模型内反事实。","plots")}
        ids,selection,code=settings[index]
        selection_runs={1:[primary],2:rezero,3:[primary,zero],4:[primary,zero,run_id(101,'MP',-2,'base')],
                        5:dev,6:conf,7:timing,8:[probe_id],9:[t_id]}[index]
        figures.append(dict(**fig,data_ids=ids,selection=selection,code="analysis/"+code+".py",
            selected_run_ids=selection_runs,identity_table_refs=sorted({identity_tables[x] for x in selection_runs if x in identity_tables})))
    data_by_id={d["id"]:d for d in datasets}
    data_ids=list(dict.fromkeys(d for f in figures for d in f["data_ids"])) + ["population_rates"]
    def sha_refs(refs): return {r:file_sha(project/r) for r in sorted(set(refs))}
    required_refs=[data_by_id[d]["path"] for d in data_ids if data_by_id[d]["origin"]=="model"]
    check_path=out_checks/"analysis_check.json"
    main_record=json.loads((Path(main["directory"])/"run.json").read_text())
    dump(check_path,dict(schema_version=1,check_id="published_endpoint_and_render",status="passed",
         command=CMD,run_ref=rel(Path(main["directory"])/"run.json"),run_id=primary,model_version=plan['model_version'],
         module_ids=["observation"],step_ids=["analyze"],config_ref=main_record["config_ref"],
         config_sha256=main_record["config_sha256"],code_sha256=sha_refs(["analysis/conformance.py","analysis/metrics.py"]+
            [f["code"] for f in figures]),data_sha256=sha_refs(required_refs+[s for f in figures for s in f["files"]]),
         metrics=[dict(name="recomputed_or_confirmed_missing_endpoints",actual=len(rows),expected=len(accepted),unit="runs"),
                  dict(name="nonempty_data_figures",actual=len(figures),expected=9,unit="figures")]))
    engineering="docs/research/engineering_check.json"
    def step(identity,title,deps,ids,fids,check,obs):
        return dict(id=identity,title=title,depends_on=deps,method_ref="docs/model_spec.md",required=True,status="complete",
                    data_ids=ids,figure_ids=fids,input_refs=["model/config/model.json","docs/model_spec.md"],check_refs=[check],observation=obs)
    steps=[step("build","建图与模块接口",[],["primary_module_readout"],[],engineering,"按真实图和执行结果核对六项观测。"),
           step("simulate","真实运行与闭环",["build"],["primary_module_readout",raw[primary]["signal"],raw[primary]["event"]],[],engineering,"60 s 闭环产生运动单位、承重与反馈。"),
           step("analyze","计算终点及逐题结果图",["simulate"],data_ids,[f["id"] for f in figures],rel(check_path),"按事件和目标杆重新求每个试次的误差；与主表核准。")]
    results=[dict(id="closed_loop",question=plan["review"]["questions"][0]["text"]+"（仿真比较）",required=True,
                  status="complete",data_ids=data_ids,figure_ids=[f["id"] for f in figures],figure_required=True),
             dict(id="animal_prediction",question="独立清醒小鼠上是否支持跨区与行为预测？",required=False,status="pending",
                  reason="待留出动物投射、肌电、杆力与落点的同步测量。",data_ids=[],figure_ids=[])]
    axes={
        "execution":("completed","冻结配置下的模拟组合及闭环输出已经计算。",[rel(check_path),engineering]),
        "calibration":("not_satisfied","步周期受到节律参数约束；载荷时长与视频站立期定义需要同步标定。",["data/behavior_reference.csv"]),
        "independent_evaluation":("not_evaluated","冻结后波形与种子属于计算重复，配对健康动物数据尚缺。",["docs/model_spec.md"]),
        "scientific_answer":("partially_answered","模式比较和计数匹配夹具给出模型内结果；动物因果作用未验证。",[rel(summary)]),
        "delivery":("complete","发布可重绘数据、方法、参数、程序和图文结果。",[rel(docsdir/"results.md")])}
    manifest=dict(schema_version=2,plan_id=plan["plan_id"],model_version=plan["model_version"],analysis_id="healthy_rung_engineering",
        report=rel(docsdir/"results.md"),command=CMD,statistical_unit="计算图种子。动物样本量为零。",
        runs=runs,datasets=datasets,figures=figures,method_figures=method_figures,construction_steps=steps,results=results,
        review_contract="zm-neuron-review/2",completion_review=dict(
          axes={k:dict(status=v[0],assessor="工程输出与证据分层复核",reason=v[1],evidence_refs=v[2]) for k,v in axes.items()},
          delivery=dict(report_ref=rel(docsdir/"results.md")),independent_animal_count=0,
          decision=dict(action="continue",next_action="采集同协议健康动物资料，校准并在留出动物上验证。")))
    supplement=project/"results/contact_refinement.json"
    if supplement.is_file():
        manifest["supplementary_diagnostics"]=[dict(path=rel(supplement),sha256=file_sha(supplement),
            code="tools/refine_contact.py",description="固定运动单位的细化审查；结果中另有输入及源文件哈希。")]
    dump(out/"analysis.json",manifest)
    return manifest


def audit_native(project, upstream):
    """Run the pinned, unmodified upstream checker; retain its stdout and provenance."""
    project=Path(project).resolve()
    upstream=Path(upstream).resolve()
    rev=subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()
    if rev!=PIN:
        raise ValueError(f"Expected zm_neuron_network {PIN}, got {rev}")
    scripts=["scripts/check_outputs.py","scripts/check_records.py"]
    for script in scripts:
        if subprocess.check_output(["git","-C",str(upstream),"show",f"{PIN}:{script}"])!=(upstream/script).read_bytes():
            raise ValueError(f"Checker differs from pinned commit: {script}")
    path="analysis/output/analysis.json"
    argv=[sys.executable,str(upstream/scripts[0]),"--project",str(project),"--analysis",path]
    run=subprocess.run(argv,text=True,capture_output=True)
    receipt=json.loads(run.stdout)
    receipt["upstream_commit"]=PIN
    receipt["checker_sha256"]={s:file_sha(upstream/s) for s in scripts}
    receipt["analysis_sha256"]=file_sha(project/path)
    receipt["invocation"]=argv
    dump(project/"analysis/output/checks/upstream_outputs.json",receipt)
    if run.returncode:
        raise ValueError("; ".join(receipt["issues"]))
    return receipt


if __name__=="__main__":
    import argparse
    cli=argparse.ArgumentParser(description="Run the unmodified pinned upstream output contract.")
    cli.add_argument("--skill",type=Path,required=True,help="Local git checkout of zmneuron/zm_neuron_network")
    args=cli.parse_args()
    checked=audit_native(Path(__file__).resolve().parents[1],args.skill)
    print(f"{checked['status']}: {checked['datasets_checked']} datasets, {checked['figures_checked']} data figures")
