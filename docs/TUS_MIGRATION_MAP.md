# TUS 模块迁移图（Phase 0 重构审计）

审计范围为当前工作树 `/root/work/DN_SCA_TUS_full_network_rebuild`，审计日期为 2026-12-29。原始仓库和历史结果未覆盖。当前真实动物数据为零，`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。

## 当前实际调用层

| 层 | 实际文件 | 当前状态 | 迁移判断 |
|---|---|---|---|
| 旧声学暴露与时间轴 | `src/dn_sca_tus/full_network/tus.py` | `AcousticExposure`、脉冲时间轴和相对场先验已存在。用户 mV 资料不会被转换为 Pa。 | 保留为 legacy/engineering 层 |
| 旧双向接口 | `src/dn_sca_tus/full_network/tus_bidirectional.py` | `CellTypeTransfer` 为每个目标返回 signed pA。缺失 transfer、缺少标定和 synthetic opt-in 有 fail-closed。 | 保留兼容，不升级为机制证据 |
| 机制响应 schema | `src/dn_sca_tus/mechanisms/schema.py` | 三类 DN、三个电导机制、证据等级、响应凸包和 blocked 状态已实现。 | 可作为机制 registry 基础 |
| 机制方程 | `src/dn_sca_tus/mechanisms/equations.py` | `g_fast`、`g_K`、`g_GABA_tonic` 使用反转电位计算瞬时电流。 | reference integrator 已存在 |
| 独立 reference integrator | `src/dn_sca_tus/mechanisms/reference_integrator.py` | 对恒定电导区间提供 exact exponential LIF 与 Euler 对照，支持 fast/K/tonic GABA、外部电流和独立 trace。 | 工程数学参考，不能作为生物学验证 |
| 机制运行时 | `src/dn_sca_tus/stimulation/mechanistic.py`、`mechanistic_runtime.py` | 具备 fast、potassium/AHP、tonic GABA、局部抑制、感觉路线和消融。资产均为 hypothesis-only 或 blocked。 | 工程 runtime 已存在 |
| thermal route contract | `src/dn_sca_tus/full_network/thermal_route.py` | 只校验温度 trace、校准 provenance 和目标。缺少细胞热响应面或后端适配器时始终返回 blocked，不产生 pA/nS。 | 隔离工程契约，未注册到 canonical manifest |
| backend capability audit | `src/dn_sca_tus/full_network/backend_capability.py` | 只读核对 Python/C ABI、receptor ports、状态槽位和 signed-current 路径。当前连续 TUS 电导能力为 true，来自显式 `neural_advance_conductance`。 | 工程 source audit，校准仍 blocked |
| mechanism runtime → backend adapter | `src/dn_sca_tus/full_network/mechanistic_backend_adapter.py` | 将 `g_fast_exc`、`g_K_mech` 和 `g_GABA_tonic` 封装为只读 conductance packet。缺少能力时仍 blocked，绝不做 signed-current fallback。 | 工程 transport ready，校准与生物验证仍 blocked |
| canonical full-network runner | `src/dn_sca_tus/full_network/runner.py`、`full_network/backend/neural.py` | runner 旧 signed-current 入口不变。`conductance_binding` 显式展开三类 DN packet 并逐 neural step 调用独立逐 GID 连续电导 ABI，默认路线仍关闭。 | transport ready，calibrated prediction blocked |
| NEST/BSB 旧运行时 | `legacy_runtime/run_batch_tus.py` | 旧脚本仍包含历史参数和依赖。当前 Python 3.9 导入会遇到旧式类型注解错误。 | 不在本轮机制重构中修改 |

## 当前模式边界

- `off` 和旧 signed-current engineering 路径可以继续做回归。
- `hypothesis_only` 机制 runtime 可以运行显式 synthetic/hypothesis 资产，并输出电导波形和感觉路线。
- `calibrated_prediction` 没有真实同物种、同细胞类型的标定数据，必须保持 blocked。
- 机制 runtime 运行通过只证明接口、方程、时间轴和消融合同，不能证明 DN 机械通道或 TUS 疗效。

## 当前后端能力矩阵

| 能力 | 结果 |
|---|---|
| 旧 signed-current API | 已实现并有回归收据 |
| 三类 DN 独立 response asset | 已实现，真实资产数为零 |
| fast/K/GABA reference conductance | 已实现于机制 runtime |
| 连续 TUS 电导直接进入 canonical full-network Vm | 已实现显式 `conductance_binding` 调用链和逐 GID ABI，默认路线关闭 |
| PC/MF/IO 感觉输入路线 | 机制 runtime 有独立 hypothesis 路线，canonical 网络未完成生物标定接入 |
| direct/sensory/off-focus/sham 路由合同 | 已实现为工程竞争路线 |
| thermal route contract | 已实现为隔离 fail-closed contract，未接入 canonical runner |
| 压力和温升标定 | 未完成，blocked |
| 真实 DN 细胞 transfer | 未完成，blocked |
| SCA 亚型响应 | 未完成，blocked |

## Phase 0 发现的问题

1. 机制测试在 Python 3.9 环境中使用 `zip(..., strict=True)`，导致证据凸包检查在测试收集后失败。已在 `src/dn_sca_tus/stimulation/mechanistic.py` 中做最小兼容修复，并保留显式长度检查。
2. 机制 runtime 相关测试在 `PYTHONPATH=src` 下通过。一个历史控制测试依赖 `legacy_runtime/run_batch_tus.py`，其导入链在 Python 3.9 触发旧式 `dict | None` 类型注解错误。该历史依赖未被修改，保留为单独失败记录。
3. canonical full-network 的历史 TUS 结果字段仍保留 signed-current 兼容语义。cycle-121 已增加独立 `conductance_binding` 路径，机制 conductance packet 与 signed-current 仍不得视为同一机制。

## 最小后续迁移

1. 已实现只读 backend capability check 和显式 `neural_advance_conductance` 入口，保持旧 signed-current ABI 不变。
2. 已通过双 GID、零输入、非法 packet 和 refractory audit 测试，新增细胞响应与声学校准仍不能自动进入 canonical route。
3. 只有真实压力、温升、三类细胞 transfer 和独立留出通过后，才可考虑 `calibrated_prediction`。
4. 真实压力、温升和 DN 细胞响应数据进入前，禁止开启 `calibrated_prediction`、剂量筛选或疗效结论。

## cycle-101 reference integrator recheck

`reference_integrator.py` 的首轮测试保留在
`research/full_network_rebuild_20261219/cycle_101/reference_integrator_01/initial_test.stdout`。
其中两个断言与方程不一致，已修正为稳态方向检查和二阶误差比例检查。修正后单元测试为 5 passed，独立闭式解复算为 PASS，`py_compile` 通过。该模块仍然不接入 canonical C backend，不能把其输出解释为真实 TUS 电导或神经元响应。

## cycle-102 当前工程源冻结

`research/full_network_rebuild_20261219/cycle_141/per_gid_state_path_01/freeze_manifest_current_20261230_cycle141.json` 是当前 15 项工程资产的 provenance 冻结。cycle-138、cycle-102 和 cycle-20 的旧冻结保持不变并继续作为漂移历史记录。当前冻结不等同于生物学预注册，不开启校准预测、SCA 机制、TUS 剂量、疗效或行为结论。

## cycle-110 backend adapter

`cycle_110/mechanistic_backend_adapter_audit_01/` 记录旧的 backend blocked 状态。cycle-120 新增 `neural_advance_conductance` 后，adapter 在满足 capability 和 packet 合同的情况下返回 conductance-only binding，仍不能把 conductance 转换成 signed current。cycle-120 独立复核和最新 151 项聚焦、2754 项宽回归见 `research/full_network_rebuild_20261219/cycle_120/`，结果仍是工程证据。

## cycle-111 adapter gate tightening

ready 分支现在要求准确的三类 canonical cell type、统一 `dt_ms`，以及 `G_FAST`、`G_K_US`、`G_GABA_TONIC` receptor semantics。当前 backend 已提供这些工程 transport semantics，但 ready 不等于声学标定、细胞机制识别或疗效验证。

## cycle-112 backend capability false-positive guard

`backend_capability.py` 在扫描连续 TUS conductance 标识符前先剥离 C 注释，并有测试证明注释字段不会打开 capability。该修改只收紧 source audit，不改变当前 backend blocked 状态。

## cycle-113 current smoke

`cycle_113/current_smoke_01/` 保存当前 manifest 下三种时间步、四个条件的实际工程运行。它可用于复现 runner 和固定图合同，但 synthetic gain、neutral disease profile 和缺失行为数据均禁止生物学解释。

## cycle-119 多通道 replay 迁移补充

当前 `CommonSynapticDrive` 仍是单目标 canonical backend 路径。为避免把一个细胞的 EPSC/IPSC 波形静默广播到群体，新增 `MultiChannelSynapticPlan` 作为 future ABI packet contract。它保存逐 `local_id` 的 common-clock axis、cell identity、源/数组哈希和显式 inward-positive components，但不会调用现有 C backend。

当前能力审计仍为 `native_multi_channel_waveform=false` 的等价 fail-closed 状态。只有在后端明确暴露多通道提交和逐通道审计接口后，才允许把该计划接入网络。cycle-119 的 receipts 和回滚说明见 `research/full_network_rebuild_20261219/cycle_119/`。

## cycle-121 当前覆盖

cycle-110 至 cycle-120 中关于“adapter ready 但未进入 canonical runner”的描述保留为
历史审计快照。当前 `expand_binding_to_network_packet` 和
`FullNetworkRunner.run_raw(..., conductance_binding=...)` 已通过
`cycle_121/integration_audit_11/receipt.json` 的工程门。该更新没有把 synthetic/hypothesis
packet 变成默认路线，也没有解除绝对声压、温升、细胞 transfer、SCA 或行为验证阻断。
