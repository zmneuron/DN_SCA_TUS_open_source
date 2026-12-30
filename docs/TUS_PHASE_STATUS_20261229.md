# TUS 模块 Phase 0–7 实施状态（2026-12-29）

本文只报告当前工作树中的实际实现和收据。附件《TUS模块重构_Codex执行提示词.md》是实施规范，《SCA_LCN_TUS_原始证据审计与模型重构报告.md》是证据边界。两份附件中的目标接口不能当作仓库既有事实。

全局状态保持：

```text
SCA_unspecified
real_samples=0
animal_count=0
biological_validation=false
scientific_completion=false
```

## 阶段矩阵

| 阶段 | 当前实际产物 | 工程状态 | 科学状态 | 继续条件 |
|---|---|---|---|---|
| Phase 0 仓库调查与迁移 | `docs/TUS_MIGRATION_MAP.md`、`docs/TUS_MODULE_REFACTOR_AUDIT_20261229.md`、cycle-101 至 cycle-119 收据 | 完成 | 未提升 | 后续核心修改继续绑定源码和收据 |
| Phase 1 分层接口与兼容模式 | `tus_bidirectional.py`、`mechanistic_backend_adapter.py`、`backend_capability.py`、`backend/neural_kernel.c` 的 `neural_advance_conductance` | 完成，legacy signed-current 与显式逐 GID conductance transport 并存 | calibrated blocked | 仍需声学标定、细胞 transfer 和独立留出 |
| Phase 2 声学资料与时间轴 | `tus.py`、acoustic provenance、route/时间测试 | 工程验证通过 | 绝对压力、3D 个体声场、温升缺失 | 水听器、驱动链和个体配准 |
| Phase 3 三类细胞机制 | `mechanisms/schema.py`、`stimulation/mechanistic.py`、reference integrator | hypothesis-only 接口 | 无 LCN 逐细胞 response surface | 三类身份匹配的 pre/during/post 数据 |
| Phase 4 参数权限与数据表 | parameter status、subtype intake、clamp/identity sidecar | 工程 gate 完成 | 无真实参数可拟合 | 亚型、年龄和动物级资料 |
| Phase 5 路线与四态交换 | direct/sensory/off-focus/sham、DD/UD/DU/UU | 工程测试通过；TUS conductance transport 与 native multi-channel current transport 均有隔离 ABI | grouped exchange 仍需要真实共同时间轴和动物级留出，不能做机制归因 | 多细胞真实 synaptic replay 和独立留出 |
| Phase 6 记录和统计接口 | firing rate、ISI-CV、CV2、pause、EPSC/IPSC、行为输入接口 | 工程接口完成 | 无动物级验证 | 真实记录和预注册分析 |
| Phase 7 测试与校验 | cycle-115 至 cycle-121 聚焦回归、协调审计和独立复核 | 通过 | 不等于生物学验证 | 保留 blocked 和失败记录 |

## cycle-120 新增内容

新增 `neural_advance_conductance`、`neural_check_conductance_interval` 和 `neural_clear_conductance`。每个 GID 接收独立的 `g_fast`、`g_K`、`g_GABA` 波形和反转电位，调用前完成 GID、形状、单位、有限性和 refractory audit 校验。旧 signed-current ABI 未改变，也没有 fallback。`tests/unit/test_native_conductance_backend.py` 与 TUS 聚焦回归通过，150 项测试结果和整合收据见 `cycle_120/`。

该实现只把连续电导数值送入工程膜更新，不能被解释为真实超声作用。`backend_capability` 现在报告 `continuous_external_conductance=true`，而校准、三类 LCN response surface、SCA profile、剂量/疗效和行为证据仍关闭。cycle-120 最新聚焦回归为 151 passed，宽回归为 2754 passed。

## cycle-121 sensory route IO_L coverage guard

`sensory_auditory` 在 manifest 中声明 `MF_L` 与 `IO_L`，但当前
`AcousticExposure` 仍是单 target 对象。`route_controls.py` 现在在所有
synthetic route receipt 中写出 declared、representative 和 uncovered target
ledger。多目标 synthetic route control 默认在创建 runner 前拒绝，只有显式
`allow_representative_only_synthetic=True` 才能作为工程代表性 smoke 运行。
因此 `IO_L` 不会再被隐式当作已经获得声学覆盖。`cycle_121/sensory_io_coverage_01/`
的 19 项单元测试、route audit、独立 verifier 和直接 smoke 均通过，且保留了
首次未加 opt-in 的预期失败记录。该修复只收紧工程 provenance，不改变
manifest、参数、SCA 或 TUS 生物学证据等级。

## cycle-121 adapter→runner call-chain integration

窗口一指出仅有 ABI 和 adapter ready 状态并不能证明生产 runner 使用了
`advance_conductance`。主窗口新增 `expand_binding_to_network_packet` 和
`FullNetworkRunner.run_raw(..., conductance_binding=...)` 的显式调用链。三个
canonical DN cell types 先展开到注册 GID，再逐 neural step 进入原生连续电导
ABI。与 signed-current 或 generic TUS gain 混用、缺失 ready binding、时间轴不完整
和 sham route 都会在状态改变前拒绝。`cycle_121/conductance_runner_integration_01/`
的 3 项集成测试、直接 runner receipt 和独立复核通过。该工程能力不提升
声学、SCA 或 TUS 生物学证据等级。

## cycle-119 新增内容

`MultiChannelSynapticPlan` 为未来多细胞 EPSC/IPSC replay 提供显式 packet 合同。每个 `local_id` 有独立 common-clock axis、cell ID、EPSC/IPSC 数组哈希和源哈希。计划对象会拒绝重复目标、元数据不一致、phase encoder 和截断窗口。

当前对象不会调用 C backend。receipt 写入 `native_backend_required=true` 与 `delivery_status=blocked_native_backend`。cycle-119 的计划审计记录了以下 backend capability 快照：

```text
continuous_external_conductance=true
legacy_signed_current=true
receptor_ports=(EX, IN, SLOW, LATIN, G_FAST, G_K_US, G_GABA_TONIC)
```

cycle-119 工程结果：

- `tests/unit/test_synaptic_replay.py`：21 passed
- focused TUS/runner regression：288 passed
- data-pipeline regression：509 passed
- `cycle_119/multichannel_plan_recheck_01/receipt.json`：独立复核通过
- `multi_window/coordination_audit_169/receipt.json`：三窗口协调通过
- `cycle_119/integration_audit_01/receipt.json`：7 项整合门通过

## 仍然 blocked 的关键项

1. 当前虽已有显式连续电导传输 ABI 和 native multi-channel current transport，但没有经声学标定和细胞数据约束的三类 LCN response surface，不能用于 calibrated prediction。
2. 当前没有三类小鼠外侧核细胞的真实 TUS response surface，不能指定细胞特异方向或数值。
3. 当前已有逐 GID native multi-channel current transport，但没有共同时间轴的真实多细胞 EPSC/IPSC 数据。工程 packet 的 `delta_input` 仍不能解释为突触贡献已得到生物学验证。
4. 当前没有确定 SCA 亚型、八月龄病程匹配数据或动物级独立留出，PC→DN 抑制减少仍是 hypothesis-only。
5. 当前没有绝对声压、温升、个体 3D 声场、听觉 active-sham 或行为闭环数据，不能讨论治疗剂量和疗效。

## 可恢复门槛

恢复多细胞 replay 的生物学使用需要共同时间轴的逐细胞 EPSC/IPSC、动物和细胞身份 sidecar、动物级 split/holdout 以及独立数值复算。native ABI 已通过工程 smoke，但满足这些数据条件前，不得将工程 packet 写成 SCA 机制验证。恢复连续 TUS 生物预测需要声学/温升标定、三类细胞 transfer、单位/时间步收敛和独立留出。满足这些条件前，不得将工程 smoke 或合成 plan 写成 SCA、TUS 或行为验证。

cycle-119 另行重跑 TUS mechanism/thermal domain regression：`90 passed`。它只确认现有 hypothesis-only、route、promotion、legacy 和 thermal fail-closed 合同未被多通道计划破坏。

三类机制资产的 cycle-119 独立审计 `cell_asset_independence_01/receipt.json` 通过。三个 asset ID、parameter family、source list 均不同，但三者都仍是 `hypothesis_only` 和 `blocked_hypothesis_only`，没有任何 formal-ready 资产。

## cycle-121/122 当前指针

较早的 cycle-120/121 数字保留为历史收据。当前工程收口以
`research/full_network_rebuild_20261219/cycle_125/multichannel_exchange_01/receipt.json`
和 `multi_window/coordination_audit_174/receipt.json` 为准。cycle-125 跨模块
focused regression 为 `105 passed`，补充兼容性回归为 `257 passed`。该结果只确认工程回归和 provenance，不能打开
三类 LCN transfer、SCA subtype、声学剂量、TUS 疗效或行为验证。全局边界仍为
`SCA_unspecified`、`real_samples=0`、`animal_count=0`、
`biological_validation=false`、`scientific_completion=false`。

EPSC/IPSC native ABI 的接口边界仍保存为 `docs/NATIVE_MULTICHANNEL_ABI_SPEC.md`。TUS 连续电导 ABI 的实际实现和边界见 `docs/NATIVE_TUS_CONDUCTANCE_ABI_SPEC_20261229.md`。两者均禁止 signed-current fallback。前者已在 cycle-124 实现逐 GID 工程递送，并在 cycle-125 接入四状态输入轴和显式 `synaptic_readouts`。二者都只提供工程传输能力。


本轮文档纠偏后的直接回归为 `59 passed`，并由独立重复命令再次得到 `59 passed`。该回归只覆盖工程合同，不构成生物学验证。

## cycle-127 五路线目录（当前指针）

新增 `src/dn_sca_tus/full_network/tus_route_catalog.py`，将五条竞争路线登记为统一的、可审计的路线合同：

| 路线 | 当前工程状态 | 是否进入 canonical manifest | 证据边界 |
|---|---|---:|---|
| `sham` | executable | 是 | 只表示无主动 TUS 路线 |
| `direct_lcn` | executable | 是 | 逐 GID conductance transport 可运行，细胞 transfer 未标定 |
| `sensory_auditory` | executable_representative_only | 是 | 仅允许显式 representative-only synthetic opt-in，`IO_L` 仍 uncovered |
| `off_focus` | executable_representative_only | 是 | 多群体场图仍缺失，只能作为代表性工程路线 |
| `thermal` | blocked | 否 | 缺温度时间序列、热标定、细胞热响应面和后端适配器 |

`audit_tus_five_route_catalog.py` 和 `tests/unit/test_tus_route_catalog.py` 共 47 项测试通过。该目录只登记路线和执行边界，不创建温度到电流/电导的映射，不改变 manifest、疾病 profile、声学参数或任何生物学证据等级。thermal 必须继续保持 isolated blocked，直到温升、个体声场和细胞特异热响应资料同时满足恢复门槛。

## cycle-124 native multi-channel current transport

`MultiChannelSynapticPlan` 已从 delivery-only 合同升级为可进入 canonical backend 的工程 transport。当前入口为 `neural_advance_multi`、`NeuralCircuit.advance_multi_synaptic` 和 `FullNetworkRunner.run_raw(..., multi_synaptic_plan=...)`。它保留逐 GID EPSC/IPSC 数组、逐通道 signed/absolute charge 和 refractory raster，并拒绝与 TUS conductance、signed-current 或 active TUS exposure 混用。duration/dt 使用 picosecond clock，避免 0.1 ms 浮点取模误拒绝。

cycle-124 最终主窗口收据为 `research/full_network_rebuild_20261219/cycle_124/native_multichannel_abi_01/receipt.json`，当前 `passed=true`，kernel SHA-256 为 `e4de94a95be82d24073b2ad461487dd53c85556a2624cdd46eaa0a25b15e71dd`。该收据只属于 `engineering_only`。真实共同时间轴突触数据、细胞身份、MF/PC/IO/local/NO 来源、SCA 机制、TUS 疗效和行为结论仍未验证。

cycle-124 复核还增加了 animal identity sidecar 与目标群体的 expected-postsynaptic gate。该 gate 仅防止跨细胞类型投递，真实突触来源、SCA 机制和 TUS 作用方向仍未打开。

## cycle-125 multi-channel four-state exchange integration

`MultiChannelSynapticPlan` 现在实际接入 `NetworkState`、`_run_state` 和 `exchange_origin` 的 DD/UD/DU/UU 交换。交换 receipt 对 DD/DU、UD/UU 分别核对逐通道输入哈希和 resolved GID，仅把输入包差异用于工程 `delta_input`。native multi ABI 也显式接收并核对端口 stats 指针，因此 `record_inputs=true` 的四状态运行可以完成常规 source audit。

`cycle_125/multichannel_exchange_01/receipt.json` 在 canonical Python 3.10.12 下记录 40 项 mechanism-exchange 子套件，跨模块 focused regression 共 105 项，两次独立命令结果一致，C `-Wall -Wextra -Werror` 通过。该结果不提供真实共同时间轴数据、突触来源、SCA 机制、TUS 反应或行为证据。multi-channel `delta_input` 继续标为 `engineering_only`，不能归因于 MF、PC、IO、local 或 NO。

## cycle-126 TUS route audit correction

旧路线审计中的两个陈旧断言已在研究脚本中纠偏并保留原失败记录。双向 synthetic 多目标控制现在必须显式传入 `allow_representative_only_synthetic=True`，未传时按 coverage guard fail-closed。路径隔离审计接受当前 `ready_conductance_transport`，同时核对 `transport_is_membrane_current=false` 和 `legacy_signed_current_fallback=false`。`cycle_126/tus_route_reaudit_02/receipt.json` 的四项路线审计通过，相关单元测试为 42 passed。该轮只改变审计脚本和文档准确性，未提升声学、细胞 transfer、SCA 或疗效证据。

## cycle-129 provenance and regression update

cycle-129 修复了机制 runtime 没有把协议 `blocked_hypothesis_only` 状态传递到 conductance adapter 的问题。当前实际协议收据同时保留 `ready_conductance_transport` 和 `source_status=blocked_hypothesis_only`。native multi-channel、四态交换、runner、TUS route、synaptic replay 和选择性审计组合回归为 `368 passed`。这些结果只属于工程验证，不能打开 SCA 病理、TUS 细胞 transfer、剂量/疗效或行为证据门。

## cycle-130 numerical consistency update

新增 native C 与独立参考积分器的三通道多步一致性测试，6 项通过。组合工程回归更新为 `369 passed`。阈值复位和不应期继续由 native backend 单独处理，不能用无尖峰参考方程替代。该更新不打开任何生物学验证门。

## cycle-130 current numerical pointer

exponential-midpoint 和 Euler 两种 native conductance solver 的三通道参考积分器测试均通过。当前组合工程回归为 `370 passed`，证据等级仍为 `engineering_only`。

最新三窗口协调收据为 `multi_window/coordination_audit_187/receipt.json`，窗口边界和工程证据等级未改变。

最新协调收据为 `multi_window/coordination_audit_188/receipt.json`，TUS route 边界和证据等级不变。

## cycle-131 current superseding pointer

cycle-131 三窗口只读一致性复核和主协调收口已完成。当前主窗口收据为 `research/full_network_rebuild_20261219/multi_window/coordination_audit_189_cycle131_corrected/receipt.json`，最终一致性审计为 `research/full_network_rebuild_20261219/cycle_131/final_consistency_audit_03/receipt.json`。两者只确认工程 provenance、文件哈希和 fail-closed 边界，不提升任何 SCA、TUS、剂量、疗效或行为证据。全局状态仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

## cycle-137 更新

任务书关键路径独立验收为 101 passed。完整单元回归记录为 3334 passed、44 failed、14 errors，直接 TUS 冻结失败经核查为 stale hash。刷新 current freeze/matrix 后，TUS focused suite 加 current freeze/matrix/preregistration 检查为 105 passed。失败的历史冻结和缺失历史数据继续保留，不被改写成通过。

### cycle-138 状态所有权修复

状态登记器和 waveform 不可变性已通过 94 项聚焦回归及 29 项独立子集复算。该项状态为 `engineering_complete`，但不改变 Phase 3 的 `hypothesis_only_blocked`、Phase 4 的数据阻断或 Phase 7 的 `scientific_completion=false`。动态逐 GID producer 尚未使用 state bank，不能将本轮工程修复解释为细胞级生物学验证。

cycle-138 后续补充：任务书列出的 state lifecycle 已完整命名，三类 LCN × 三机制状态独立性测试通过。该工程补充不改变真实数据阻断和 `scientific_completion=false`。

### cycle-140 当前冻结指针修复

cycle-140 发现测试仍指向 cycle-102 历史冻结，导致当前 preregistration 检查误报漂移。测试现指向 cycle-138 的 13 项资产当前冻结，历史冻结未覆盖。修复后 TUS 核心聚焦回归为 334 passed、0 failed、13 warnings，独立 preregistration 复核为 2 passed。该修复只属于 provenance 工程层，不提升任何生物学证据等级。
