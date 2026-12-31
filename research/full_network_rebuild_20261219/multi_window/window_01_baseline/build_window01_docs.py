#!/usr/bin/env python3
"""Materialize the window-one audit documents from local receipts only."""
import json, subprocess, sys
from pathlib import Path
OUT=Path(__file__).resolve().parent
PARENT=Path('/root/work/DN_SCA_TUS_full_network_rebuild')
SRC=PARENT/'src/dn_sca_tus/full_network'
manifest=json.load(open(SRC/'manifest_v2.json'))
params=json.load(open(SRC/'backend/neural_parameters.json'))
arch=json.load(open(OUT/'architecture_probe_receipt.json'))
phys=json.load(open(OUT/'physiology_readout_receipt.json'))
ind=json.load(open(OUT/'independent_recalculation.json'))
target={'MF_L','Granule_L','Golgi_L','Basket_L','Stellate_L','PC_L','Lat_E_L','Lat_I_local_L','Lat_I_NO_L','IO_L'}

def fmt(x):
    if x is None:return '未定义'
    if isinstance(x,float):return f'{x:.6g}'
    return str(x)

rows={r['population']:r for r in arch['population_rows']}
lines=[]
lines += ['# 窗口一健康基线、皮层架构与连接完整性审计','',
'## 审计边界','',
'本审计只在窗口一目录写入结果，并只读主工作树的固定源码与 manifest。当前全局状态保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。所有数值都是 reduced-network engineering smoke 或软件合同检查，不能写成健康动物生理验证。', '',
'主窗口输入已读取并记录为以下快照。`cycle_15/decision_status_20261228.md` 将 cortex-integrated baseline 标为 Revise，`cycle_17/decision_status_20261228.md` 将 Golgi 环路标为 `Revise, blocked`。顶层 `final_audit.md` 和 `optimization_log.md` 均保持“工程证据与生物学验证分离”的边界。', '',
'## 入口、进程与复现','',
f'- manifest: `/root/work/DN_SCA_TUS_full_network_rebuild/src/dn_sca_tus/full_network/manifest_v2.json`，输入哈希见 `architecture_probe_receipt.json`。',
'- 运行入口：`dn_sca_tus.full_network.FullNetworkRunner.run_raw`，只读使用 `mode=MP`、`membrane_solver=exponential_midpoint`、`exchange_ms=0.5 ms`。',
'- Python：`/root/.cache/dn-sca-tus-arm64/bin/python3.10`，命令保存在 `run_command.txt`。',
'- 进程快照保存在 `process_snapshot.txt`。窗口一脚本运行结束时没有残留的 `run_window01_audit.py` 进程。主机仍有窗口二审计与其他项目进程，它们未被本窗口操作。',
'- 独立复算：`independent_recalculation.json` 重新加载 8 个事件文件并按固定 GID roster 重算群体计数，8/8 通过。', '']
lines += ['## 固定图摘要','', '| 项目 | 值 |', '|---|---:|']
for k in ('model_id','version','seed','dt_ms','registered_core_edges','registered_core_pathways','dynamic_backend_edges','dynamic_backend_pathways','disease_profile','real_samples','animal_count','biological_validation'):
    lines.append(f'| {k} | `{manifest[k]}` |')
lines += ['', '## 目标群体入度、出度和动态状态','',
'入度和出度以 native graph 的实际地址边计数。平均入度/出度可由总边数除以群体 count 得到。动态列来自 200 ms H_sham/D_sham 的 native source-port observer，按受体端聚合。受体端聚合不能把共享 EX/IN 端口的贡献唯一归因到某一条通路。', '',
'| 群体 | 单元数 | 入边 | 出边 | 入通路数 | 出通路数 | 200 ms H_sham 尖峰 | 200 ms H_sham 端口动态 |', '|---|---:|---:|---:|---:|---:|---:|---|']
for p in target:
    r=rows[p]
    h=next((x for x in phys['runs'] if x['condition']=='H_sham' and x['seed']==23 and abs(x['dt_ms']-0.1)<1e-9),None)
    sc=h['population_spike_counts'][p] if h else None
    dyn=next((x for x in h['dynamic_event_summary']['rows'] if x['population']==p),{}) if h else {}
    ports=dyn.get('port_positive_bins',{})
    lines.append(f"| {p} | {r['count']} | {r['indegree_edges']} | {r['outdegree_edges']} | {r['n_in_paths']} | {r['n_out_paths']} | {sc} | EX bins={ports.get('EX','—')}, IN bins={ports.get('IN','—')}, SLOW bins={ports.get('SLOW','—')} |")
lines += ['', '### 逐通路参数（目标群体相关）','', '| 通路 | 源→靶 | 边数 | 极性 | 延迟 ms | 峰值 nS | 端口 | 地址来源 |', '|---|---|---:|---|---:|---:|---|---|']
for x in arch['pathway_rows']:
    if x['source'] in target or x['target'] in target:
        lines.append(f"| {x['name']} | {x['source']}→{x['target']} | {x['edge_count_native']} | {x['sign']} | {fmt(x['delay_ms'])} | {fmt(x['peak_nS'])} | {x['port']} | {x['source_type']} |")
lines += ['', '## Golgi_L 结构缺口','',
'native graph 明确得到 `Golgi_L` 入度 0、出度 4,000。当前只有 `Golgi_L→Granule_L` 抑制边（50×4,000 地址边），没有 `MF_L→Golgi_L` 或 `Granule_L→Golgi_L`。因此 Golgi 只能靠人工/外部电流激活，不能作为当前健康颗粒层的动态门控环。', '',
'四个 200 ms H/D smoke 组合在 `Golgi_L` 均为 0 尖峰，且 H_sham 与中性 D_sham 的全群事件和 Golgi 结果逐组合一致。这是当前中性工程条件的负结果，不能解释为动物 Golgi 静默。', '',
'文献边界已经按主窗口资料核对。Nakanishi 2009（DOI 10.1016/j.neuroscience.2009.01.028）和 Geminiani et al. 2019（DOI 10.3389/fncom.2019.00035）支持 Golgi 细胞、颗粒细胞及颗粒层门控的连接类别。Ankri et al. 2015（DOI 10.7554/eLife.06262）提示核团抑制输入也可调节 Golgi 活动。当前工作区没有与本项目物种、年龄、小叶、记录温度和记录模式逐字段对齐的 MF→Golgi/Granule→Golgi 原始连接概率、诱发波形、权重和时延。上述 DOI 不能直接填入当前模型参数。', '',
'通过条件是同物种/同年龄范围/同小叶的 Golgi 身份确认、MF→Golgi 和 Granule→Golgi 的诱发 EPSC 峰值/电荷/失败率/连接概率/延迟、Golgi 自发 spike/F-I/被动参数以及动物级留出复核同时达标。任一来源无法区分、只能人工直流驱动或没有留出约束，都维持 blocked。', '']
lines += ['## 健康 baseline smoke 结果','',
'实跑组合为 seed 23、29 × dt 0.1、0.05 ms × H_sham、D_sham，共 8 个 200 ms 运行，全部返回 canonical backend。D_sham 只作为 `SCA_unspecified` 中性工程负对照。', '',
'| 条件 | seed | dt ms | 总尖峰 | Golgi | Granule | PC | Lat_E | Lat_I_local | Lat_I_NO | IO |', '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for x in phys['runs']:
    c=x['population_spike_counts']; lines.append(f"| {x['condition']} | {x['seed']} | {x['dt_ms']} | {x['n_spikes']} | {c['Golgi_L']} | {c['Granule_L']} | {c['PC_L']} | {c['Lat_E_L']} | {c['Lat_I_local_L']} | {c['Lat_I_NO_L']} | {c['IO_L']} |")
lines += ['', '### 事件指标、F-I、被动参数和反跳','',
'`physiology_readout_receipt.json` 保留每群体的 firing rate、ISI-CV、CV2、长暂停比例及有效分母。静默或不足 3 个尖峰的指标保留为 `null`，没有填零。EPSC/IPSC 统计来自工程端口的 EX/IN/SLOW 正事件 bins、峰值和面积汇总，`measured_EPSC_IPSC=false`。', '',
'F-I、有效输入电阻、膜时间常数和反跳是在固定图内给首个目标单元施加合成直流的 embedded engineering probe。Golgi、Lat_E 和 PC 的 F-I 曲线已运行 0–200 pA。Golgi 在 0/50 pA 不放电，在 100/150/200 pA 分别出现 11/20/27 个尖峰（300 ms）。Golgi 的有效输入电阻探针约 123.94 MΩ，时间常数拟合未得到可接受的单指数，反跳为 0。PC 反跳探针得到 13 个事件，Lat_E 反跳为 0。Lat_E 的被动差分为负，说明网络耦合与脉冲状态污染该 probe，不能当作 patch-clamp 输入电阻。', '',
'这些结果只证明当前工程单元可以被数值电流驱动，以及某些读出在固定网络内可计算。它们没有物种、年龄、核团细胞身份、温度、记录模式或动物分母，因此不能升级为健康生理验证。', '']
lines += ['## 时间步、随机种子、初始条件与失败保存','',
'- 时间步：0.1 与 0.05 ms 均完成 200 ms H/D smoke。差异应按每个群体和指标在收据中查看，不能把一次短窗相同计数当作收敛证明。',
'- 随机种子：23 与 29 固定结构 seed=20261219，保留单元初态/偏置随机化的工程差异。它们不是动物重复。',
'- 初始条件：当前运行使用 native 默认随机初始膜电位。`Golgi_L` 仍无入度，初态改变无法制造图上上游连接。专门的初始条件敏感性尚未具备可比较的生理目标，因此不做优化选择。',
'- 失败/阴性：请求的 M3 当前源码未实现，记录在 `physiology_readout_receipt.json` 的 `M3.status=not_implemented_in_current_source`。`Golgi_L` 0 入度、0 动态尖峰、Lat_E 负输入电阻拟合、Golgi tau 未定义和全局生物学门未打开均保留为阴性结果。没有把失败结果删除或改写为成功。', '']
lines += ['## M0/M1/M2/M3 比较','',
'当前源码的 `final_model.model_hierarchy` 只有 M0_null、M1_LIF 和 M2_AdEx。M0 是外部参考指标的零条件效应模型，M1 是导电型 LIF，M2 是导电型 AdEx。它们使用相同合成事件轴、导纳单位、时间步、观察窗和 seed=23。没有独立观测目标，因此只做描述，不选择模型，也不能估计参数可辨识性。M3 在当前 source tree 不存在，不能凭空补写。', '',
'| 模型 | 预测能力 | 参数可辨识性 | 数值稳定性 | 当前决策 |', '|---|---|---|---|---|',
'| M0_null | 只重复参考向量，不响应事件条件 | 无法由当前数据辨识 | 不是动态求解器 | 保留为零条件效应参考 |',
'| M1_LIF | 在本合成事件轴下 0 Hz，CV/长暂停未定义 | 无观测目标，不能评分 | 与 M2 共用 dt/seed 合同，工程上可运行 | 保留为 DN-focused calibration 候选 |',
'| M2_AdEx | 在本合成事件轴下 0 Hz，CV/长暂停未定义 | 无观测目标，不能评分 | 与 M1 共用 dt/seed 合同，工程上可运行 | 保留为 DN-focused calibration 候选 |',
'| M3 | 当前未实现 | 不适用 | 不适用 | 失败记录，禁止伪造 |']
lines += ['', '## 参数证据登记原则','',
'`baseline_parameter_matrix.md` 对每个群体内在参数和每条目标通路列出当前值、DOI/图表、物种年龄、核团与细胞身份、温度、记录模式及外推限制。凡当前源码没有逐字段原始记录者均明确标为“未登记”，而不是用邻近论文补齐。', '',
'## 核心代码修改决定','',
'本窗口没有修改共同 manifest、runner、疾病模块或 TUS 核心模块。当前建议主窗口**暂不整合核心代码修改**。Golgi 修复只应在隔离分支生成 MF→Golgi、Granule→Golgi 候选接口、单元测试和回滚方案，待连接数据进入后再由主窗口审查。具体方案见 `golgi_reconstruction_plan.md`。', '',
'## 结论','',
'当前可保留的是固定 reduced scaffold、事件时间轴、受体端口统计接口、M0/M1/M2 的 DN-focused calibration 层和可复算的工程 smoke。不能保留为健康小脑皮层生理验证的是 Golgi 门控、细胞级 EPSC/IPSC、F-I/输入电阻/膜时间常数的动物解释、M3 预测和任何 SCA/TUS 机制结论。']
(OUT/'baseline_audit.md').write_text('\n'.join(lines)+'\n')

# Parameter matrix. The evidence columns are deliberately explicit about missing fields.
pm=['# 窗口一参数证据矩阵','',
'说明：当前值来自工程源码，不是动物参数。DOI 只登记主窗口已经核对到的直接或邻近证据。图号/表号、物种、年龄、核团、细胞身份、记录温度和记录模式若未在当前 source card 中逐字段提供，写为“未登记”，不作推断。外推限制用于阻止把结构先验直接提升为 SCA/TUS 拟合参数。','',
'## 群体内在参数','', '| 群体 | C pF | gL nS | EL mV | Vth mV | Vreset mV | refractory ms | bias pA | tau_ex ms | tau_in ms | tau_slow ms | DOI | 图/表 | 物种/年龄/核团/身份 | 温度/记录模式 | 外推限制 |', '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|']
for p in target:
    a=params['populations'][p]
    doi='10.1523/JNEUROSCI.2789-11.2011; 10.1007/s12311-020-01179-7' if p=='PC_L' else ('10.1242/dmm.049514' if p.startswith('Lat_') or p=='IO_L' else '10.3389/fncom.2019.00035; 10.1016/j.neuroscience.2009.01.028')
    pm.append(f"| {p} | {a[1]} | {a[2]} | {a[3]} | {a[4]} | {a[5]} | {a[6]} | {a[7]} | {a[8]} | {a[9]} | {a[10]} | {doi} | 未登记 | 未登记 | 未登记 | 工程 LIF 值；不能直接映射到目标物种、年龄或 SCA 亚型 |")
pm += ['', '## 目标通路参数','', '| 通路 | 源→靶 | 边数 | 极性 | 延迟 ms | 峰值 nS | DOI | 图/表 | 物种/年龄/核团/身份 | 温度/记录模式 | 外推限制 |', '|---|---|---:|---|---:|---:|---|---|---|---|---|']
for x in arch['pathway_rows']:
    if x['source'] in target or x['target'] in target:
        if 'Golgi' in x['name'] or x['source'] in {'MF_L','Granule_L'}:
            doi='10.1016/j.neuroscience.2009.01.028; 10.3389/fncom.2019.00035'
        elif x['source']=='PC_L' and x['target'].startswith('Lat'):
            doi='10.1523/JNEUROSCI.0401-14.2014; 10.7554/eLife.91483'
        elif x['source']=='IO_L' or x['target']=='IO_L': doi='未找到匹配的当前目标核团定量原始记录'
        else: doi='未登记'
        pm.append(f"| {x['name']} | {x['source']}→{x['target']} | {x['edge_count_native']} | {x['sign']} | {x['delay_ms']} | {x['peak_nS']} | {doi} | 未登记 | 未登记 | 未登记 | reduced scaffold 地址、权重和时延是工程合同；邻近文献不能提供本模型定量值 |")
pm += ['', '## 被动、F-I 和突触读出参数','', '| 参数 | 当前状态 | DOI/图表 | 物种/年龄/核团/身份 | 温度/记录模式 | 外推限制 |', '|---|---|---|---|---|---|',
'| 自发率、ISI-CV、CV2、长暂停 | 已对 8 个 synthetic runs 计算，静默指标保留未定义 | 未登记匹配的健康外侧核原始记录 | 未登记 | 未登记 | engineering smoke，不是健康生理验证 |',
'| F-I | 固定图内首个单元直流探针 | Shakkottai 2011、Bushart 2021 仅为 PC/SCA 竞争背景 | 未登记 | 未登记 | 不能把嵌入网络 probe 当作 patch F-I |',
'| 输入电阻、膜时间常数 | Golgi/PC/Lat_E 工程探针，部分 tau 未定义 | 未登记 | 未登记 | 未登记 | 需要同制备 current-clamp/voltage-clamp 原始波形 |',
'| 反跳放电 | PC probe 13 spikes，Golgi/Lat_E 0 | 未登记 | 未登记 | 未登记 | 不能升级为细胞身份或疾病表型 |',
'| EPSC/IPSC | 端口 EX/IN/SLOW 工程事件统计，`measured_EPSC_IPSC=false` | Husson 2014 可作正常 PC→CN 来源先验；Golgi 连接见 Nakanishi 2009 | 未登记 | 未登记 | 需原始波形、液接修正、串联电阻、身份和动物级留出 |']
(OUT/'baseline_parameter_matrix.md').write_text('\n'.join(pm)+'\n')

gp='''# Golgi_L 上游重构计划（窗口一隔离版）

## 当前结构事实

canonical manifest 与 native graph 都显示 `Golgi_L` 入度为 0，出度为 4,000。现有 `Golgi_L→Granule_L` 为 0.2 nS、2 ms、抑制性、4,000 条工程地址边。`MF_L→Golgi_L` 与 `Granule_L→Golgi_L` 没有注册边。200 ms seed=23/29、dt=0.1/0.05 ms 的 H_sham 与中性 D_sham 均没有 Golgi 尖峰。

## 文献证据边界

- Nakanishi 2009, DOI 10.1016/j.neuroscience.2009.01.028：支持颗粒细胞与 Golgi 细胞的兴奋/抑制连接类别和 GABA 门控。当前 source card 未给出本模型的连接概率、权重、延迟、物种年龄、温度或记录模式逐字段映射。
- Geminiani et al. 2019, DOI 10.3389/fncom.2019.00035：支持在小脑点神经元模型中单列 Golgi、颗粒、Purkinje 和深部核类别。它不是本项目同物种同年龄的原始连接参数。
- Ankri et al. 2015, DOI 10.7554/eLife.06262：提示核团抑制输入可以调节 Golgi 活动。它不决定本模型是否加入核团到 Golgi 的边。

上述证据只打开“需要补测和审查”的连接类别，不授权自动补边。

## 最小补测

1. 同物种、同年龄范围、同小叶、同记录温度下确认 Golgi 与颗粒身份。
2. 分别记录 MF→Golgi 和 Granule→Golgi 诱发 EPSC 的峰值、电荷、上升/衰减时间、失败率、连接概率和延迟，并保留动物 ID、刺激时间轴和原始波形哈希。
3. 对同批 Golgi 记录自发率、ISI-CV、F-I、输入电阻、膜时间常数和反跳。以动物为统计单位。
4. 通过通路阻断、细胞标记或记录后身份确认区分 MF 与 Granule 来源。无法区分时只能登记匿名兴奋性输入。

## 隔离 patch、测试和回滚

- 只在隔离分支新增 `MF_Golgi_candidate`、`Granule_Golgi_candidate` 接口和候选参数文件。不得直接修改共同 manifest、runner、疾病模块或 TUS 核心模块。
- 新增测试应覆盖边数/方向/端口/延迟、零输入负对照、事件置乱、等电荷对照、Golgi→Granule 抑制方向、缺失身份 fail-closed 和动物级 train/validation/holdout 分割。
- 回滚方案是删除隔离 patch 并恢复当前 canonical manifest 与 `neural_parameters.json` 的 SHA-256。当前窗口不生成可整合 patch，因为缺乏连接参数和原始波形。

## 通过和否定条件

通过必须同时满足 Golgi 不再是无入度群体、实测/留出自发和诱发响应在预声明容差内、Granule 抑制方向可复现、输入身份与动物级分割可追溯。来源身份不可区分、只能人工直流驱动或加入边后改变结果但没有独立数据约束时，状态保持 `blocked_missing_connection_parameters`。

## 当前建议

主窗口暂不修改核心代码。先收集最小数据，再由主窗口决定是否把 Golgi 环路提升为 cortex-integrated baseline。任何补边都不能用于激活 SCA profile 或 TUS 疗效推断。
'''
(OUT/'golgi_reconstruction_plan.md').write_text(gp)

handoff='''# 窗口一 → 主窗口交接

日期：2026-12-28 UTC。窗口一所有文件位于本目录，未修改共同 manifest、runner、疾病模块或 TUS 核心模块。

## 可保留模块

- 固定 reduced scaffold 的 22 群、2,576 单元、50 通路、70,876 生成边和 46,540 注册核心边合同。
- native graph 入度/出度审计、事件时间轴、受体端口统计和 8 组可复算的 200 ms engineering smoke。
- M0_null、M1_LIF、M2_AdEx 的 DN-focused calibration 层及其“无观测目标不选模”的合同。
- EX/IN/SLOW 事件统计接口，前提是继续标注 `measured_EPSC_IPSC=false`。

## 必须修改或补证模块

- `Golgi_L` 上游结构必须补充 MF→Golgi 与 Granule→Golgi 的来源、地址规则、连接概率、权重和延迟，或明确保留匿名输入模型。
- 健康 cortex-integrated baseline 需要同制备、同核团、同细胞身份的单细胞 F-I、输入电阻、膜时间常数、反跳、自发 spike、MF-EPSC、PC-evoked IPSC 和局部 IPSC。
- M3 若仍是研究要求，需要主窗口提供正式定义、参数、事件接口和独立测试。当前源码没有 M3，本窗口不伪造。

## 缺失数据

- `real_samples=0`、`animal_count=0`，没有健康或 SCA 动物电生理、EPSC/IPSC 原始波形、年龄/温度/记录模式完整元数据。
- 没有同物种同年龄小脑皮层 MF/Granule→Golgi 连接概率和诱发波形。
- 没有可用于模型选择的独立观测目标和动物级留出。

## 通过条件

1. Golgi 不再是无入度群体，且两类上游输入有可追溯来源与身份。
2. 健康单细胞和突触读出在预注册容差内通过独立动物级留出。
3. 时间步、随机种子和初始条件敏感性在冻结图和预声明窗口内通过。
4. 任何模型选择都使用独立观测目标，不用 engineering smoke 评分。

## 否定条件

- 继续把 Golgi→Granule 作为“完整颗粒层环路”。
- 把 200 ms synthetic smoke、F-I probe、端口 EX/IN 统计或 D_sham 负对照写成健康生理验证。
- 用邻近论文、转录组倍数、公开深部核均值或二维超声 mV 图补齐缺失参数。
- 在没有原始波形和动物分层前激活 SCA 亚型参数、PC-loss 定量归因或 TUS 疗效结论。

## 是否建议修改核心代码

当前不建议主窗口直接修改核心代码。只建议在独立分支生成候选 patch、测试和回滚方案，等待最小连接数据后再审查。窗口一已保存负结果、M3 未实现失败记录、8 个事件文件、独立复算和输入哈希，主窗口可直接复核。
'''
(OUT/'handoff_window01_to_main.md').write_text(handoff)

print('docs written')
