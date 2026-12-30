# TUS 模块文档要求与当前实现审计

审计日期为 2026-12-29，工作树为 `/root/work/DN_SCA_TUS_full_network_rebuild`，分支为 `codex/full-network-rebuild-20261219`。

## 文档角色区分

### 用户当前请求

用户请求将两份附件作为当前项目的 TUS 重构依据，并要求按其中的实施任务书推进代码审计、机制接口、竞争路线、测试和真实数据接入准备。用户要求不能把工程结果写成真实疾病、TUS 疗效或治疗剂量。

### 附件一：实施任务书

`TUS模块重构_Codex执行提示词.md` 是规范性实施指令。它规定了建议的 Phase 0–7、接口形态、四类候选机制、三类外侧核细胞独立响应、五条竞争路线、四状态交换、单位约束、测试门和交付格式。文档中的目录名、类名、函数签名和测试名明确写作目标设计，不能当作当前仓库已经存在的事实。

### 附件二：原始证据审计报告

`SCA_LCN_TUS_原始证据审计与模型重构报告.md` 是科学依据和证据边界。它区分了直接小鼠 LCN 证据、邻近小脑或其他脑区证据、机制代理和未知项。报告中的文献参数属于原研究条件，不能直接转成当前小鼠外侧核的压力、温升、电导、治疗剂量或 SCA 参数。

附件里的“现在开始执行”属于任务书内部指令。实际执行仍受当前工作树、真实数据缺口、已有核心文件和审查记录约束。

## 当前代码核对

| 要求 | 当前实际状态 | 证据等级 | 决定 |
|---|---|---|---|
| legacy signed-current 兼容层 | `full_network/tus_bidirectional.py` 保留 `CellTypeTransfer` 和显式 synthetic opt-in | 工程 | Keep，禁止生物学解释 |
| nominal/relative 声学数据隔离 | `full_network/tus.py`、声学 provenance 和校准 gate 已存在 | 工程 | Keep，绝对压力和温升仍 blocked |
| 三类 DN 独立资产 | `mechanisms/schema.py` 要求三个独立 cell_type 和 parameter_family_id | 工程 schema | Keep，真实响应面未授权 |
| `g_fast_exc`、`g_K_mech`、`g_GABA_tonic` 方程 | `mechanisms/equations.py` 提供 nS×mV=pA 的 reference equation | 数学/工程 | Keep，不能写成实测通道参数 |
| fast/K/tonic/sensory 状态 | `stimulation/mechanistic.py` 和 `mechanistic_runtime.py` 有独立状态、route 和消融 | hypothesis-only 工程接口 | Revise，仍无 LCN 真实校准 |
| direct/sensory/off-focus/sham | `full_network/route_controls.py` 和 manifest 已有四路线 | 工程竞争路线 | Keep |
| thermal 路线 | canonical manifest 未注册。cycle-101 新增隔离 `thermal_route.py`，缺温升、细胞响应面或后端时 fail-closed | 工程契约 | Revise/blocked，不加入 canonical route |
| canonical backend capability | `backend_capability.py` 只读核对当前 Python/C ABI，确认 signed-current、图突触电导事件和显式逐 GID 连续 TUS conductance 入口 | 工程 source audit | Keep transport，校准仍 blocked |
| DD/UD/DU/UU | `full_network/mechanism.py` 已有交换和输入身份检查 | 工程分解 | Keep，机制不可辨识仍保留 |
| 真实 calibrated prediction | 没有真实压力、个体 3D 声场、温升、逐细胞 transfer 或动物数据 | 未获得 | Stop |
| SCA profile | `SCA_unspecified`，无亚型、病程和同类 LCN 数据 | 未获得 | Stop |

文档中 cycle-110 至 cycle-120 的 `blocked_backend_capability` 描述是对应周期的历史快照。当前版本已在 cycle-120/121 接入逐 GID continuous conductance transport，当前状态是 `ready_conductance_transport` 的工程能力。该更新不等于声学标定、三类 LCN transfer 或生物学验证，当前复核应以 cycle-125/126/127 收据为准。

## 本轮实际操作

1. 将两个附件原文复制到项目根目录，文件名为 `TUS模块重构_Codex执行提示词.md` 和 `SCA_LCN_TUS_原始证据审计与模型重构报告.md`。原文未改写。
2. 新增隔离的 `thermal_route.py` 和对应单元测试。该模块只验证温度 provenance，始终在缺少细胞响应面或后端适配器时返回 blocked，不生成 pA、nS 或神经元输出。
3. 聚焦 TUS 机制回归为 81 passed。新增 thermal route 测试为 4 passed。
4. 一次引用不存在测试文件的命令失败已保存，见 `cycle_101/tus_document_audit_01/FAILED_ATTEMPT_focused_pytest_missing_file.md`。
5. 独立 thermal recheck 通过，见 `cycle_101/tus_document_audit_01/independent_thermal_recheck.log`。
6. backend capability unit test 为 3 passed，独立 source scan 为 PASS。当前 ABI 明确标记 `BACKEND_UNSUPPORTED_CONTINUOUS_TUS_CONDUCTANCE`。

## 当前不能宣称的内容

- 没有三类外侧核细胞的真实 TUS response surface。
- 没有脑内 P+/PNP、温升时间序列或个体声场配准。
- 没有 calibrated direct-LCN 作用、SCA 机制、疗效、治疗剂量或行为闭环验证。
- 历史审计阶段的 canonical runner 尚未接收 `g_fast_ns`、`g_k_us_ns` 和 `g_gaba_tonic_ns` 作为连续外部电导。cycle-121 已补上显式 adapter→runner 调用链，但 reference equations、工程 transport 和机制 runtime 的通过结果仍不能替代声学标定、细胞 transfer 或生物学验证。
- 公开邻近脑区或其他物种文献没有被映射为当前外侧核参数。

## cycle-125 当前工程指针

`MultiChannelSynapticPlan` 已进入 DD/UD/DU/UU 的工程输入轴，native backend
在 `record_inputs=True` 时可返回逐 GID、逐通道 EPSC/IPSC charge 和 refractory
accounting。当前收据为
`research/full_network_rebuild_20261219/cycle_125/multichannel_exchange_01/receipt.json`，
跨模块 focused regression 为 105 passed，并有独立重复。该实现只证明数据包递送、
时间轴和来源审计合同，`source_attribution` 仍为
`none_without_pathway_identity`。它不提供真实突触共同时间轴、MF/PC/IO/local/NO
来源、SCA 机制、TUS 细胞 transfer、剂量或疗效证据。三窗口最新协调收据为
`multi_window/coordination_audit_174/receipt.json`，全局边界未改变。

cycle-126 只读再审纠正了两个陈旧研究审计脚本。多目标 synthetic route 现在显式记录 representative-only opt-in，连续电导 adapter 的 `ready_conductance_transport` 只按工程 transport 处理，thermal route 继续 fail-closed。该纠偏没有修改 canonical TUS 代码，也没有提升生物学证据等级。

## 恢复 thermal 路线所需最小证据

需要同一探头和驱动链的温度时间序列、校准哈希、个体声场配准、Lat_E/Lat_I_local/Lat_I_NO 的身份解析、细胞特异温度响应数据、温度匹配的 active sham，以及动物级独立留出。满足前仍不得把 thermal 作为 canonical 生物机制或治疗路线。

## cycle-101/102 工程补充

cycle-101 新增的 `mechanisms/reference_integrator.py` 是隔离的 exact exponential/Euler conductance-LIF 数学参考。初始测试的两个不一致断言已保留并纠正，修正后为 5 passed，独立闭式解复算通过。该 integrator 没有接入 canonical runner。

cycle-102 保留 cycle-20 旧冻结并建立 12 项资产的当前工程源冻结。新冻结通过 6 项冻结测试、独立 SHA-256 复核和 `py_compile`，合并 TUS/机制回归为 107 passed。冻结只确认源码 provenance，不增加生物学证据等级。全量单元回归的 `3188 passed, 41 failed, 14 errors` 已单独记录，失败主要源于缺少历史开放数据和组织学/SCA1 原始资产，不被解释为 TUS 机制结果。

窗口三对 cycle-102 provenance 补充材料完成独立只读复核，原始 stdout、退出码、12 项资产哈希和 SHA256SUMS 均匹配，状态为 `PASS`。这只确认工程审计链闭合，未改变任何生物学阻断条件。

cycle-103 补全六候选竞争机制规范化矩阵，cycle-104 完成 EPSC/IPSC、动物级 holdout、行为接口和机制交换联合回归，cycle-105 建立十项目标完成度矩阵。三轮均有独立收据和哈希核对。它们只提高工程可追溯性和接口验证，不能解除真实 SCA、声学、逐细胞 transfer 或行为闭环阻断。

cycle-106 当前源码双向 TUS route probe 通过窗口三独立复核。该 probe 只证明同一 scaffold 下三个 DN target 的 synthetic excite/inhibit signed-current 符号控制和 sham/active 时间门，不能支持脑内压力、细胞 transfer、剂量或疗效结论。

## cycle-109 复审补充

1. 当前 M0/M1/M2 时间步审计已把 `final_model/model_hierarchy.py` 加入源码哈希。该修改只改善 provenance。
2. 当前源码重跑的 TUS 最高风险审计保留 8 项风险。旧 `route_controls.py` 哈希不再作为当前源码证据。
3. 当前工作树分群机制交换已实际输出四个细胞群和四个放电终点。合成 D/U 输入轴的波形哈希不同，但单目标细胞输入未改变群体 `delta_input`。该现象被记录为群体输入设计限制，不能用于排除突触机制。
4. cycle-109 integration receipt 和 192 项聚焦回归通过。所有结果仍属于工程证据，真实 SCA、细胞特异 TUS transfer、声学剂量和行为闭环保持 blocked。

## cycle-110 机制后端适配补充

新增 `src/dn_sca_tus/full_network/mechanistic_backend_adapter.py` 和对应测试。该模块只接受 conductance-only waveform，不接受 membrane current 字段。当前 backend capability 通过 source-level 检查确认没有连续 TUS conductance receptor，因此返回 `blocked_backend_capability` 和空 packet，不进行 legacy signed-current fallback。

本轮实际运行：

- `scripts/research/audit_mechanistic_backend_adapter.py`：全部 7 个审计条件通过。
- `tests/unit/test_mechanistic_backend_adapter.py`：3 passed。
- backend、mechanism、TUS、thermal、reference integrator 和 runner 聚焦回归：115 passed。
- `cycle_110/mechanistic_backend_adapter_audit_01/independent_recheck.json`：source hash、blocked 状态和全局边界复核通过。
- `cycle_110/integration_audit_02/receipt.json`：7 个整合工程门通过。

该补充只闭合软件适配边界，不能证明连续电导已经进入网络膜电位，也不能支持真实 LCN 细胞响应、SCA 机制、TUS 剂量、疗效或行为结论。恢复 canonical conductance transport 需要后端 receptor 实现、单位和时间步独立复算、回滚方案，以及之后的真实声学和逐细胞生理校准。

## cycle-111 ready-branch gate tightening

窗口一、二、三的独立复核发现 ready 分支的潜在缺口。主窗口已收紧 `mechanistic_backend_adapter.py`：只允许三个 canonical DN cell type，要求每条波形与 `runtime_plan.dt_ms` 一致，并声明 `G_FAST`、`G_K_US`、`G_GABA_TONIC` receptor semantics。当前 backend 仍然在更早的 capability gate 被阻断，因此本修改不产生网络输出。

`cycle_111/mechanistic_backend_adapter_audit_03/`、独立复核和 `integration_audit_02/` 全部通过。新增后的聚焦回归为 125 passed。三个窗口的复核认为该修改不影响 M0/M1/M2、四态 SCA 交换或四条 canonical TUS 路线。ready backend 测试仍使用合成 capability report，不能替代真实后端集成。

## cycle-112 backend capability comment guard

backend capability audit 由简单字符串包含改为去除 C 注释后按真实标识符扫描，避免注释中的 `g_fast_ns` 等字段名误报连续 conductance 能力。新增反例测试后，adapter/backend 聚焦回归为 126 passed。**在 cycle-112 当时** backend 为 `continuous_external_conductance=false`，该字段是历史快照，当前状态以 cycle-120/121 之后的 `ready_conductance_transport` 为准。

## cycle-113 current full-network smoke

当前 runner 在三个时间步实际运行了四个条件，固定图为 2,576 个 reduced units、70,876 条动态边和 46,540 条注册核心边。`SCA_unspecified` 下 H/D 逐事件一致，TUS 仍是 synthetic engineering gain，行为接口保持缺测。该运行确认工程可执行性和时间步合同，不提供疾病或疗效证据。

## cycle-115 当前状态补充

cycle-115 将最新 adapter 测试和路径隔离结果重新封装为可追溯收据。适配器测试 7 passed，相关 TUS/机制/runner/thermal/readout 聚焦回归 267 passed。`regression_01/source_hashes.json` 绑定 adapter、adapter test 和 stdout，`command_receipt.json` 记录 canonical Python 3.10.12、完整命令和 exit code 0。`integration_audit_03` 核对这些字段、manifest、路径隔离、independent recheck、adapter blocked 和 thermal blocked 均通过。

该补充只闭合工程 provenance，不把旧 EX conductance 解释为三类 LCN 机械电导，也不把 signed current 解释为真实超声电流。连续 TUS conductance、压力、温升、细胞特异 transfer、SCA 亚型、疗效和行为闭环仍未验证。

## cycle-118 多目标突触重放 guard

当前 backend 的 waveform ABI 只能审计一个目标 GID。cycle-117 grouped exchange 已显示 D/U 轴不同但群体 `delta_input=0`，因此 cycle-118 在 `CommonSynapticDrive` 中加入 `target_local_ids` 并对多目标 tuple fail-closed。没有 native multi-channel waveform backend 时，不允许隐式广播单细胞波形。focused regression 285 passed，data-pipeline regression 506 passed，三窗口复核和整合审计通过。

该修改没有改变单目标路径，也没有证明突触输入贡献、PC-loss、SCA 机制或 TUS 疗效。恢复条件是 native multi-channel ABI、共同时间轴的多细胞实测 EPSC/IPSC、动物身份 sidecar 和独立留出。

## cycle-119 多通道计划接口补充（2026-12-29 19:07 UTC）

cycle-118 已证明当前 backend 只能审计一个 waveform GID。主窗口先新增 `MultiChannelSynapticPlan` 作为 ABI 的显式工程合同。cycle-124 又新增独立 `neural_advance_multi` C 入口、`NeuralCircuit.advance_multi_synaptic` wrapper 和 runner `multi_synaptic_plan` 调用链。每个 local ID 绑定独立的 `CommonSynapticTimeAxis`，并强制共同 animal、recording、condition、split、clock 和 evidence label。接口逐 GID 传递 EPSC、IPSC 与 total inward-positive 数组，保存各通道源哈希、数组哈希、charge 和 refractory raster。

cycle-119 的历史对象不会调用 canonical runner，receipt 仍保留 `delivery_status=blocked_native_backend`。当前 cycle-124 只有 capability 明确为 `native_multi_channel_waveform=true` 时才提交 C backend，receipt 使用 `ready_native_engineering_transport` 并记录 `NeuralCircuit.advance_multi_synaptic`。该新增能力只证明工程递送和逐通道审计，不提供真实突触来源或生物学验证。

该接口只解决数据递送的 provenance 和广播风险，不证明多细胞突触贡献、PC→DN 抑制减少、SCA 机制或 TUS 疗效。生物学使用仍需要共同时间轴的真实多细胞 EPSC/IPSC、身份 sidecar 和动物级独立留出。

## cycle-120 原生连续电导传输

主窗口实现了独立的 `neural_advance_conductance` ABI，逐 GID 接收 `g_fast`、`g_K` 和 `g_GABA` 波形及反转电位，并在调用前完成严格的形状、GID、有限性、非负性和 refractory audit 检查。旧 signed-current `neural_advance` 入口保持不变，adapter 不执行 signed-current fallback。双 GID、零电导等价和非法 packet 测试均通过，TUS/机制聚焦回归为 151 passed。

`backend_capability` 现在报告连续电导 transport 可用。这只代表数值后端能力，不能提升声学、细胞响应、SCA、剂量、疗效或行为证据。历史窗口收据中的旧 backend hash 保留为历史记录，当前源哈希和 cycle-120 独立整合见 `research/full_network_rebuild_20261219/cycle_120/integration_audit_05/receipt.json`。另新增 phase-locking 的粗时间步拒绝测试，防止未经载频分辨率检查输出 `phase_locking_value`。

## cycle-121 superseding status

cycle-120 后端源代码已经加入 `neural_advance_conductance`，cycle-121 又完成了
adapter→runner 的实际调用链。较早章节中“canonical runner 尚未接收连续电导”
以及“backend capability=false”的描述保留为历史审计快照，不应覆盖当前状态。
当前事实是：`BackendCapabilityReport.continuous_external_conductance=true`，
`FullNetworkRunner.run_raw(..., conductance_binding=...)` 会把三个 canonical DN
cell-type waveform 展开为逐 GID packet 并逐 neural step 调用原生 ABI。该能力只属于
工程 transport，`calibrated_prediction`、三类 LCN response、声学剂量和生物学验证
仍 blocked。

cycle-121 同时完成了 sensory route 的 `IO_L` uncovered ledger 和 PC→LCN 三因子
独立声明接口。`sensory_auditory` 仍只有代表性 `MF_L` smoke，`IO_L` 没有 target-specific
声场或细胞 transfer。PC 三因子仍是 hypothesis-only，旧 shared wrapper 仅作为历史
兼容 fixture。最终工程收据见 `research/full_network_rebuild_20261219/cycle_121/integration_audit_11/receipt.json`，当前 broad regression 为 `2777 passed`。

## cycle-127 路线合同审计

为避免五条竞争作用路线分散在不同脚本中，新增 `full_network/tus_route_catalog.py`。该模块只提供路线合同和 manifest 覆盖审计：

- `sham`、`direct_lcn`、`sensory_auditory` 和 `off_focus` 与当前 manifest 的四条 canonical route 一一对应。
- `sensory_auditory` 与 `off_focus` 的 `representative-only` 状态被显式记录，不能将 synthetic target 当作完整声场覆盖。
- `thermal` 保留为 `isolated_thermal_contract`，`manifest_registered=false`、`status=blocked`，并列出温度 trace、校准、细胞热响应面和后端适配器四项缺口。
- `require_executable_route("thermal")` 在执行前抛出 fail-closed 错误，目录审计不产生 pA、nS 或神经元输出。

`audit_tus_five_route_catalog.py`、`tests/unit/test_tus_route_catalog.py` 及既有 TUS route/thermal 回归共 47 项聚焦测试通过，当前独立复核收据为 `cycle_127/tus_route_catalog_02/receipt.json`，早期 `tus_route_catalog_01` 保留为历史收据。这次修改的决定是路线目录 **Keep（工程）**，thermal **Revise/blocked**，TUS 剂量和疗效仍 **Stop**。它不提高声学、SCA、细胞 transfer 或行为证据等级。

## cycle-129 current supersession

cycle-129 对实际机制协议做了 provenance 复核。runtime 现在把协议状态传递到 adapter，收据明确区分工程 transport ready 和来源 hypothesis-only blocked。组合工程回归为 `368 passed`，最新协调收据为 `multi_window/coordination_audit_186/receipt.json`。该更新不改变原始数据、manifest、SCA profile 或 TUS 路线，也不提升任何生物学证据等级。

## cycle-130 numerical audit

cycle-130 对 `g_fast`、`g_K_US` 和 `g_GABA_tonic` 同时存在时的 native/reference 多步数值一致性做了独立复核，6 项通过。一次阈值复位边界差异和两次测试构造失败均保留在 cycle-130 收据中。该审计支持工程方程合同，不替代真实细胞响应校准。

## cycle-130 current regression pointer

当前组合工程回归为 `370 passed`，额外覆盖 Euler solver 的三通道 conductance 数值一致性。该结果不改变 hypothesis-only、SCA_unspecified 或 TUS 生物学验证边界。

最新协调审计为 `multi_window/coordination_audit_187/receipt.json`，三个窗口均通过，未提升任何生物学证据等级。

最新协调审计为 `multi_window/coordination_audit_188/receipt.json`，三个窗口均通过，未提升 TUS 生物学证据等级。

## cycle-137 再验收状态

2026-12-30 的任务书关键路径聚焦回归为 101 passed。完整单元回归首次暴露了当前 freeze/matrix 的 provenance 哈希漂移，刷新当前（非历史）冻结文件后，TUS focused suite 加冻结/矩阵检查为 105 passed。该修复没有改变源码动力学、manifest 或证据等级。当前仍保持 `calibrated_prediction=blocked`、`SCA_unspecified`、`real_samples=0` 和 `biological_validation=false`。

## cycle-138 工程增补

新增 `src/dn_sca_tus/stimulation/state_bank.py` 作为机制状态所有权合同。它只登记工程运行状态，不给任何机制增加生物学证据。状态键固定为 `(run_id, neuron_id, mechanism_id)`，重复注册和缺失状态失败关闭，checkpoint 使用深复制避免别名。`CellConductanceWaveform` 同步改为只读值对象，避免导出或绑定后的原位波形修改。当前 runtime 尚按细胞类型预计算值波形，动态逐 GID producer 尚未接入登记器，仍标记为后续接口任务。

cycle-138 任务书接口补齐：`MechanismStateBank` 现在同时暴露 `initialize`、`advance`、`reset`、`snapshot`、`restore`，并保留 `create`、`step` 兼容调用。测试覆盖三类 LCN 目标和三种机制的 9 个独立状态实例。当前状态仍是工程接口完成，动态逐 GID producer 尚未接入。
