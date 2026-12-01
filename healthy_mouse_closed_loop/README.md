# 健康小鼠横档轮精确落足闭环模型

**交付目标为中等规范构建档（standard）的可复核工程闭环。** 在等效头固定鼠的四足承重模型上，左前足实际接触后驱动横档轮作一次位移。实验比较基础传入、逐源慢率及完整尖峰时序怎样改变运动丘脑、肌肉募集和下一次落点。70 次各 60 s 的注册运行已保存，并另做受体、整环时序和接触精度回放。健康生理基线冻结仍需独立小鼠。

[离线图文报告](docs/results.html) · [可编辑报告](docs/results.md) · [目标、任务与验收](docs/model_spec.md) · [逐试次主表](analysis/output/tables/summary.csv) · [完整结果图](analysis/output/figures) · [运行索引](results/index.json)

## 本版实际实现

|内容|代码、输入与证据|
|---|---|
|任务、因果时钟、支撑判据、离线评分|[协议](model/protocol.py)、[单次运行](model/run.py)、[有效任务配置](model/config/model.json)|
|细胞、投射、递质、汇聚与侧别|[神经接口](model/neural.py)、[C99 神经求解器](model/neural_kernel.c)、[骨架来源](model/scaffold_provenance.json)、[神经方程和边界](docs/neural.md)|
|肌肉、双相肌电、四肢、轮面接触与感觉|[身体接口](model/body.py)、[力学求解器](model/body_kernel.c)、[单位和简化](docs/body.md)|
|参数、来源与建网规范|[逐字段参数表](docs/research/parameter_mapping.csv)、[86 项覆盖](docs/element_coverage.csv)、[6 项模块合同](model/module_contracts.json)、[来源与适用条件](docs/research/sources.md)|
|记录与复核|[运行配置和原始记录](results)、[产物清单](analysis/output/analysis.json)、[数值与图件核查](analysis/output/checks/upstream_outputs.json)、[工程验收](docs/research/engineering_check.json)、[两次重建逐文件比对](docs/research/independent_reproduction.json)|

目录可单独复制。仿真从包内逐边骨架 model/scaffold_edges.npz 构建，分析直接读取包内原始记录。tools/extract_scaffold.py 仅用于从原项目重新提取地址，届时需原 HDF5 和 BSB 环境。历史运行记录含当时的工作目录和解释器身份，数据与源码在本目录内按相对路径解析。

## 在本机复核

在本独立目录中运行。需要 Python 3.10 或以上、C99 编译器 cc、NumPy；绘图另需 Matplotlib、Pillow 和 Noto Sans CJK SC 中文字体。内核按源码内容在用户临时目录编译。本次使用 Linux ARM64。父项目已提供环境，可以把下列 python 换成 ../.venv/bin/python。

~~~bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m model.run --seed 101 --mode MP --amplitude 2 --output /tmp/rung-trial-new
python -m analysis.run --dest /tmp/rung-report-new
~~~

最后一条命令从交付的原始记录重新生成主表、九幅结果图、一幅方法图及离线报告。--dest 使用新的输出目录，独立阅读文件为其中的 docs/results.html。已完成的单次运行不会被覆盖。附加检验可分别复算。

~~~bash
python -m analysis.receiver_probe /tmp/rung-vl-replay.json
python -m analysis.timing_replay --jobs 4 --output /tmp/rung-terminal-replay.json
python tools/refine_contact.py --output /tmp/rung-contact-refinement.json
python tools/check_construction.py --out /tmp/rung-engineering.json
~~~

## 从零生成全套输出

以下命令适用于保留源码、已注册方案、内置骨架、外部摘要与参考回执的新副本。在交付目录执行同一批次时，会校验并复用已完成且身份一致的记录，损坏或不匹配的记录会报错。批次含 6 个计算种子，建议预留约 2 GB 存储，可根据主机调整并发数。

~~~bash
python -m model.batch --jobs 4
python -m analysis.receiver_probe results/receiver_probe.json
python -m analysis.timing_replay --jobs 4
python tools/refine_contact.py
python -m analysis.run
~~~

如需运行原规范的校验器，取固定提交后执行下列命令。项目内已有检查回执，可直接离线查看。

~~~bash
git clone https://github.com/zmneuron/zm_neuron_network /tmp/zm-rung-standard
git -C /tmp/zm-rung-standard checkout 40b2f430c57292a9dbce764a5e106722b3f61bb9
python -m analysis.conformance --skill /tmp/zm-rung-standard
python /tmp/zm-rung-standard/scripts/check_project.py --project . --phase delivery
~~~

## 读取试次

目录 s101_MP_pos2_base 表示种子 101、完整时序传递、+2 mm 指令和基准时钟。run.json 保存身份、输入和原始文件摘要。config_used.json 保存实际参数。raw/signals.npz 含四足的 2 ms 力学与肌电样本、神经求解器原始尖峰时标和身份、每个交换块的 4×4 运动单位输入计数。raw/events.json 分开首次触及、持续承重和预登记目标杆。raw/terminal.json 核对到达及送入 VL 的权重总量与电导积分。图的 cells.csv、pathways.csv 和逐边文件位于 run.json 的 graph 字段所指目录，相同连线图只保存一次。相同种子的不同条件共享历史。生理独立动物数为零。

~~~python
import json
from pathlib import Path
import numpy as np

trial = Path("results/s101_MP_pos2_base")
events = json.loads((trial / "raw/events.json").read_text())
config = json.loads((trial / "config_used.json").read_text())
td1 = events["td1"]
pitch = config["protocol"]["rung_pitch_mm"]
if td1 is not None:
    error_mm = td1["x_mm"] - (events["target_rung"] * pitch + td1["wheel_mm"])
    print(f"{error_mm:.3f} mm")
with np.load(trial / "raw/signals.npz", allow_pickle=False) as raw:
    print(raw["t_ms"].shape, raw["spike_time_ms"].shape)
~~~

## 采用边界

本版点模型保留 19 条既有小脑化学投射的逐接触身份，简化了单细胞兴奋性、IO 电耦合及身体动力学。同源同计数的时序改动在模型中能改变丘脑反应，完整闭环的着地点对时钟与承重识别仍敏感。外侧核的投射掩码、丘脑输入阻抗、肌肉募集和接触时间须在同任务小鼠上标定。后续 SCA 与超声可复用接口及观测定义，健康模型的生理冻结须先满足独立检验。原规范另外设有完整科研研究的前置登记合同，本轮使用的是工程闭环登记；完整科研完成标志仍未取得。

[原规范逐层判定](docs/research/conformance.md) · [从空分析目录复算的回执](docs/research/rebuild_receipt.json) · [步长与固定运动输出回放](results/contact_refinement.json)

运行全批次和生成报告后，可执行以下核查重建结果索引，并比较两份独立分析输出。

~~~bash
python -m analysis.run --dest /tmp/rung-independent-report
python tools/check_delivery.py --rebuilt /tmp/rung-independent-report
~~~
