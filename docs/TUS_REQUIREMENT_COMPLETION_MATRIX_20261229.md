# TUS/SCA-LCN 重构要求完成矩阵

本矩阵将附件任务书、原始证据审计报告和当前工作树收据逐项对齐。状态只代表当前证据强度。

状态含义：

- **通过（工程）**：源码和测试覆盖了软件合同。
- **部分完成**：接口存在，但关键能力或数据缺失。
- **阻断**：当前不能安全执行，已 fail-closed。
- **未执行**：需要真实动物、声学或温度资料。

## Phase 0–7

| 要求 | 状态 | 当前证据 | 缺口或恢复条件 |
|---|---|---|---|
| Phase 0 实际源码调查 | 通过（工程） | `docs/TUS_MIGRATION_MAP.md`、`docs/TUS_MODULE_REFACTOR_AUDIT_20261229.md` | 原始仓库仍有既有 untracked 目录，不能称完全 clean |
| 旧 `CellTypeTransfer` 兼容 | 通过（工程） | `src/dn_sca_tus/full_network/tus_bidirectional.py`、TUS regression | 输出仍是 engineering signed-current surrogate |
| 分层模式和 fail-closed | 通过（工程） | `backend_capability.py`、`mechanistic_backend_adapter.py`、`neural_advance_conductance`、promotion tests | calibrated prediction 仍 blocked |
| 声学名义/相对/标定分离 | 通过（工程） | `tus.py`、acoustic provenance audits | 绝对压力、个体 3D field、温升缺失 |
| 统一脉冲时间轴 | 通过（工程） | `tus.py`、route/timing tests、cycle-113 smoke | 载频相位不在 LIF 步长上解析 |
| 三类 DN 独立机制资产 | 通过（工程） | cycle-119 cell asset independence receipt | 三类均 hypothesis-only/blocked |
| `g_fast_exc` / `g_K_mech` / `g_GABA_tonic` 方程 | 通过（数学/工程） | `mechanisms/equations.py`、reference integrator、native conductance backend tests、cycle-121 adapter→runner receipt | 已接入工程膜更新和显式 runner 调用链，仍无声学/细胞校准 |
| sensory drive 独立路线 | 部分完成 | `stimulation/mechanistic.py`、route controls、cycle-121 IO_L coverage guard | 听觉/体感响应尚无 LCN 细胞实测约束；当前只能代表性 MF_L smoke，IO_L 明确未覆盖 |
| direct/sensory/off-focus/sham | 通过（工程） | route isolation、transfer、target coverage receipts、cycle-121 fail-closed guard | 不能解释为脑内直接作用；多目标 field map 仍缺失 |
| thermal route | 阻断 | `thermal_route.py`、thermal tests | 需要温度时间序列和细胞热响应面 |
| DD/UD/DU/UU | 通过（工程交换） | `full_network/mechanism.py`、`MultiChannelSynapticPlan`、cycle-125/129 receipts | 工程输入轴已进入逐 GID native transport，但真实突触来源、细胞身份和动物级留出缺失，生物机制贡献仍不可辨识 |
| EPSC/IPSC common-clock | 通过（工程） | `synaptic_replay.py`、cycle-117/119 regressions | 真实多细胞共同时间轴数据为 0 |
| native multi-channel EPSC/IPSC replay | 通过（工程递送） | `MultiChannelSynapticPlan`、`NATIVE_MULTICHANNEL_ABI_SPEC.md`、cycle-124 native ABI receipt | `neural_advance_multi` 已实现逐 GID current transport 和 charge/refractory audit，但真实共同时间轴数据、身份和独立留出仍缺失 |
| animal-level split/holdout | 通过（工程接口） | cohort/holdout/identity tests | 无真实动物可执行独立预测 |
| 主要电生理读出 | 通过（工程接口） | endpoints、readout tests | 未获得真实 LCN 生理分布 |
| 行为接口 | 部分完成 | behavior/body/beam interfaces | 没有身体动力学和真实行为闭环 |
| 测试与独立复核 | 通过（工程） | cycle-130 combined regression (`370 passed`)、cycle-130 provenance and numerical receipts、coordination audit 188 | 工程通过不等于生物验证 |

## 最终交付项

| 交付项 | 状态 | 位置或证据 |
|---|---|---|
| 科学问题与独立论证 | 部分完成 | `docs/FINAL_MODEL_REAUDIT_20261219.md`、evidence report |
| LCN 电生理文献调研 | 部分完成 | `SCA_LCN_TUS_原始证据审计与模型重构报告.md` |
| SCA 亚型与病程选择 | 阻断 | `SCA_unspecified`，无亚型匹配资料 |
| TUS 机制与证据边界 | 部分完成 | evidence report、TUS audit |
| 原模型漏洞与修复 | 通过（工程审计） | `final_audit.md`、`optimization_log.md` |
| 模型重构技术方案 | 通过（工程方案） | `docs/FINAL_FULL_NETWORK_REBUILD_SPEC.md`、`TUS_MIGRATION_MAP.md` |
| 数学方程和参数来源 | 部分完成 | mechanisms schema/equations、parameter status |
| 可辨识性和敏感性 | 部分完成 | competing mechanisms、identifiability receipts |
| 真实数据采集需求 | 通过（方案） | animal data templates、open data validation plan |
| 行为学统计方案 | 部分完成 | behavior/body/beam interfaces |
| 模型验证与独立复算 | 通过（工程） | cycle-101–119 receipts |
| 竞争机制及反例 | 部分完成 | cycle-17/18 and grouped exchange receipts |
| 多角色科研审查 | 通过（审查链） | `multi_window/` handoffs and coordination audits |
| 最小补充实验清单 | 通过（方案） | `final_audit.md`、`FINAL_STATUS.md` |
| 完整重构代码 | 部分完成 | reduced full-network scaffold and TUS interfaces |
| 单元/集成测试 | 通过（工程） | cycle-119 288/509/90 and integration 9/9 |
| 原始/派生数据索引 | 部分完成 | data cards, source inventories, receipts |
| 参数来源数据库 | 部分完成 | assets and parameter-status reports |
| 全部仿真结果和绘图 | 未执行 | 真实科学结果未生成，工程 smoke 已封存 |
| 独立轻量复现包 | 部分完成 | reproducibility docs and canonical wrapper |
| 环境依赖与一键命令 | 通过（工程） | `scripts/run_canonical_python.sh`、environment files |
| 版本记录和验收结果 | 通过（工程） | cycle logs and integration receipts |

## 当前最高优先级

1. 保持 `SCA_unspecified`，不要把 hypothesis assets 转为疾病参数。
2. 在真实多细胞共同时间轴数据到来前，只保留 `MultiChannelSynapticPlan` 的 provenance 和 fail-closed 行为。
3. 取得绝对声压、温升、个体 3D 声场和三类细胞 transfer 后，再实现连续电导 backend 的生物校准入口。
4. 真实数据进入后，先按动物切分冻结模型，再做 DD/UD/DU/UU 和独立留出。


## cycle-121/122 superseding pointer

当前工程收口以 `research/full_network_rebuild_20261219/cycle_125/multichannel_exchange_01/receipt.json` 和 `multi_window/coordination_audit_174/receipt.json` 为准。cycle-125 跨模块 focused regression 为 `105 passed`，但证据等级仍为 `engineering_only`。cycle-121 broad regression `2777 passed` 保留为历史工程收据。

本指针覆盖文档中较早的 cycle-119 数字，不改变任何科学边界。连续 TUS conductance transport 已有逐 GID ABI 及 adapter→runner 调用链，native multi-channel current transport 已有独立 ABI，但仍没有声学标定、三类 LCN 细胞 transfer 或真实共同时间轴突触数据。`sensory_auditory` 只有代表性 `MF_L` synthetic smoke，`IO_L` 仍 uncovered。PC→LCN 三因子接口仍是 hypothesis-only，SCA subtype、thermal、TUS dose/efficacy 和 behavior closed loop 仍 blocked 或关闭。

全局状态继续 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

## cycle-124 current pointer

native multi-channel EPSC/IPSC transport 的工程状态以 `cycle_124/native_multichannel_abi_01/receipt.json` 为准，当前主窗口冻结版本 `neural_kernel.c` SHA-256 为 `e4de94a95be82d24073b2ad461487dd53c85556a2624cdd46eaa0a25b15e71dd`。`passed=true` 只覆盖逐 GID transport、charge/refractory audit、cross-ABI guard、精确时钟和 active-TUS 隔离。窗口早期的旧 hash 收据保留为 stale artifacts，不作为当前版本证据。真实 EPSC/IPSC、突触来源、SCA、TUS、剂量/疗效和行为验证门仍关闭。

## cycle-125 current pointer

native multi-channel transport 已接入 DD/UD/DU/UU 的工程输入轴，`record_inputs=True` 的 source audit 也已恢复。当前收据为 `cycle_125/multichannel_exchange_01/receipt.json`，跨模块 focused regression 为 105 项，两次独立运行一致，C `-Werror` 通过，补充 runner/endpoint/identity/readout 回归为 257 项。该更新不改变真实数据门：共同时间轴 EPSC/IPSC、细胞身份、突触来源、动物级独立留出、SCA 亚型和 TUS 标定仍缺失。`delta_input` 保持 engineering-only，不能作为 MF/PC/IO/local/NO 机制证据。

cycle-126 route re-audit 进一步确认 representative-only synthetic opt-in、bidirectional sign gate、conductance-only adapter 边界和 thermal fail-closed。该收据只属于工程 provenance，不能替代真实声学标定或细胞响应数据。

## cycle-127 路线目录补充

`tus_route_catalog.py` 统一登记 `sham`、`direct_lcn`、`sensory_auditory`、`off_focus` 和 `thermal` 五条竞争路线。前四条仍是 canonical manifest 的可执行路线，`thermal` 仅作为独立 blocked contract 保存。路线目录审计和单元测试共 47 项通过，当前复核收据位于 `research/full_network_rebuild_20261219/cycle_127/tus_route_catalog_02/receipt.json`，早期 `tus_route_catalog_01` 保留为历史收据。

这一轮只改善路线枚举、状态和覆盖缺口的可追溯性。`sensory_auditory` 与 `off_focus` 的代表性 synthetic smoke 不等于目标群体的实测声场覆盖，`thermal` 也没有获得任何温度驱动。五路线均继续继承 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。

## cycle-129 current superseding pointer

当前工程收口已推进到 `research/full_network_rebuild_20261219/cycle_129/combined_regression_01/receipt.json`，组合回归为 `368 passed`。实际机制协议的 adapter provenance 收据位于 `cycle_129/adapter_provenance_current_01/receipt.json`，明确记录 `ready_conductance_transport` 与 `blocked_hypothesis_only / hypothesis_only` 的双重状态。最新三窗口协调收据为 `multi_window/coordination_audit_186/receipt.json`。

本轮只修复来源状态传递和审计脚本陈旧断言，没有新增真实动物、声学压力、温升、细胞特异 transfer、SCA 亚型或行为数据。DD/UD/DU/UU 现在具备工程级 native multi-channel 输入交换，但 `delta_input` 仍不能归因于 MF、PC、IO、local 或 NO，也不能作为 SCA 或 TUS 机制验证。全局边界继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。

## cycle-130 numerical consistency supersession

新增 `cycle_130/conductance_reference_recheck_01/receipt.json`，在明确亚阈值条件下验证三类 TUS conductance 的 native C 多步更新与独立参考积分器一致，6 项测试通过。加入该测试后组合工程回归为 `369 passed`。该数值证据只支持数学和软件合同，不提高 SCA、TUS 细胞 transfer、剂量/疗效或行为证据等级。

## cycle-130 current numerical pointer

当前组合工程回归已更新为 `370 passed`，并覆盖 exponential-midpoint 与 Euler 两种 native conductance solver 的三通道参考积分器一致性。收据见 `research/full_network_rebuild_20261219/cycle_130/combined_regression_after_reference_02/receipt.json`。该结果仍是工程证据，不能替代真实细胞、声学或动物级验证。

cycle-130 还完成 3 个独立计算 seed × 2 个 native solver 的参考积分器复算，最大误差 `2.84e-14 mV`。这只验证数值实现一致性，不提供真实细胞或声学证据。

最新三窗口协调收据已更新为 `multi_window/coordination_audit_187/receipt.json`，三个窗口和 manifest 哈希均通过。

cycle-130 TUS path-isolation 审计与独立 source-hash recheck 通过，确认 legacy signed-current、synthetic conductance、ready conductance transport 和 thermal blocked contract 没有串线。该结果只属于工程 provenance。

最新协调收据为 `multi_window/coordination_audit_188/receipt.json`，三个窗口和 manifest 哈希均通过。

## cycle-131 当前收口指针

三个窗口的当前一致性收据和交接文件已通过 schema-aware 主协调，收据为 `research/full_network_rebuild_20261219/multi_window/coordination_audit_189_cycle131_corrected/receipt.json`。附件任务书和原始证据报告已在独立工作树根目录核对，任务书的目录/接口属于目标设计，原始证据报告明确真实动物数据为零。cycle-131 没有打开 calibrated prediction、SCA mechanism、TUS dose/efficacy 或 behavior validation 门。

## cycle-140 复核补充

| 要求 | 当前状态 | 证据 | 边界 |
|---|---|---|---|
| 当前 TUS 工程冻结与测试指针一致 | engineering_complete | `cycle_140/tus_reacceptance_01/patch_review.md`、`pytest_after_fix.stdout` | 历史冻结保持漂移审计用途 |
| TUS 核心回归 | 334 passed | `cycle_140/tus_reacceptance_01/` | 工程合同，不是生物验证 |
| 全量回归失败可追溯 | classified | `cycle_140/full_regression_classification_01/receipt.json` | 历史原始数据缺口没有被填充 |
| 三窗口交接一致 | passed | `multi_window/coordination_audit_202/receipt.json` | manifest 未变化 |
