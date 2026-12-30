# TUS 模块重构任务书逐项实施审计（cycle-132 最终修正版）

生成时间：2026-12-30T00:53:40.656669+00:00

本审计按附件任务书的 Phase 0–7 逐项核对当前工作树。附件任务书是实施规范，证据报告是证据边界。路径均来自当前源码和现有收据。

## 总结

- 所有列出的工程证据路径均存在。
- 当前工程状态为 `partial_with_receipts`，`scientific_completion=false`。
- 本审计没有新增仿真、真实数据或科学主张。

## 阶段结果

| 阶段 | 状态 | 关键阻断 | 证据 |
|---|---|---|---|
| Phase 0 | `engineering_complete` | 原始仓库存在既有 untracked 目录，不能称 clean checkout | `docs/TUS_MIGRATION_MAP.md`、`docs/TUS_MODULE_REFACTOR_AUDIT_20261229.md`、`research/full_network_rebuild_20261219/cycle_101`、`research/full_network_rebuild_20261219/cycle_119` |
| Phase 1 | `engineering_complete_calibration_blocked` | calibrated_prediction blocked；真实细胞 transfer 缺失 | `src/dn_sca_tus/full_network/tus_bidirectional.py`、`src/dn_sca_tus/full_network/mechanistic_backend_adapter.py`、`src/dn_sca_tus/full_network/backend_capability.py`、`src/dn_sca_tus/full_network/backend/neural_kernel.c`、`research/full_network_rebuild_20261219/cycle_129/adapter_provenance_current_01/receipt.json` |
| Phase 2 | `engineering_complete_acoustic_blocked` | 缺绝对压力、个体三维场、温升和声学配准 | `src/dn_sca_tus/acoustics/schema.py`、`src/dn_sca_tus/acoustics/service.py`、`src/dn_sca_tus/acoustics/sampling.py`、`research/full_network_rebuild_20261219/multi_window/window_03_tus/acoustic_calibration_requirements.md`、`research/full_network_rebuild_20261219/cycle_130/path_isolation_current_02/receipt.json` |
| Phase 3 | `hypothesis_only_blocked` | 没有小鼠外侧核三类细胞逐细胞 response surface | `src/dn_sca_tus/mechanisms/equations.py`、`src/dn_sca_tus/stimulation/mechanistic.py`、`src/dn_sca_tus/mechanisms/reference_integrator.py`、`research/full_network_rebuild_20261219/multi_window/window_03_tus/bidirectional_transfer_matrix.md` |
| Phase 4 | `engineering_gate_complete_data_blocked` | 亚型、年龄、病程、细胞身份和真实记录缺失 | `src/dn_sca_tus/full_network/calibration_contract.py`、`models/full_network/subtype_intake_v2.template.json`、`models/full_network/animal_data_templates/projection_identity.sidecar.template.json`、`research/full_network_rebuild_20261219/cycle_130/goal_completion_audit_current_01/receipt.json` |
| Phase 5 | `engineering_complete_biological_attribution_blocked` | 真实共同时间轴和突触来源身份缺失；thermal route fail-closed | `src/dn_sca_tus/full_network/tus_route_catalog.py`、`src/dn_sca_tus/full_network/mechanism.py`、`src/dn_sca_tus/full_network/synaptic_replay.py`、`research/full_network_rebuild_20261219/cycle_125/multichannel_exchange_01/receipt.json`、`research/full_network_rebuild_20261219/cycle_127/tus_route_catalog_02/receipt.json` |
| Phase 6 | `engineering_interface_only` | 没有动物数据、视频数据、身体动力学或真实独立留出 | `src/dn_sca_tus/full_network/endpoints.py`、`src/dn_sca_tus/full_network/beam.py`、`models/full_network/animal_data_templates/README.md`、`research/full_network_rebuild_20261219/cycle_19/behavior_holdout_audit_01/receipt.json` |
| Phase 7 | `engineering_complete_science_incomplete` | 工程回归不能替代生物学验证 | `research/full_network_rebuild_20261219/cycle_130/combined_regression_after_reference_02/receipt.json`、`research/full_network_rebuild_20261219/cycle_130/conductance_reference_recheck_01/independent_seed_recheck.json`、`research/full_network_rebuild_20261219/multi_window/coordination_audit_189_cycle131_corrected/receipt.json`、`scripts/run_canonical_python.sh` |

## 统一恢复条件

1. 获得亚型、年龄、病程和外侧核细胞身份。
2. 以同制备真实 PC-evoked IPSC、局部 IPSC、MF-EPSC、F-I 和自发放电建立动物级训练、校准和独立留出。
3. 完成绝对声压、个体三维声场、温升、听觉 active-sham 和三类细胞 transfer 标定。
4. 冻结模型结构、参数权限、预处理、读出和随机种子后，才运行 DD/UD/DU/UU 生物学预测。
5. 行为闭环需要视频、身体动力学和独立动物级关联验证。

## cycle-137 再验收补充

2026-12-30 01:06–01:25 UTC 对任务书关键路径进行了独立聚焦回归。初次 TUS 任务书套件为 101 passed。完整单元回归原始结果为 3334 passed、44 failed、14 errors，其中直接涉及当前 TUS 冻结的失败是 stale source/evidence hash。刷新当前 freeze manifest 和 current goal matrix 的哈希后，TUS focused suite 加 freeze/matrix/preregistration checks 为 105 passed。

历史冻结文件仍保留并继续报告 drift。缺失的历史开放数据、旧只读权限快照以及非本轮资料包没有被填充为合成数据，也没有被计入真实样本。cycle-137 的完整回归原始日志和修复后收据分别位于 `research/full_network_rebuild_20261219/cycle_137/full_unit_regression_01/`、`cycle_137/tus_taskbook_reacceptance_01/` 和 `cycle_137/tus_taskbook_reacceptance_02/`。

本补充不改变全局状态：`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

## cycle-138 状态所有权与波形不可变性修复（2026-12-30 01:36 UTC）

针对任务书要求的细胞级机制状态隔离，新增 `src/dn_sca_tus/stimulation/state_bank.py`。`MechanismStateBank` 使用 `(run_id, neuron_id, mechanism_id)` 唯一键，拒绝空键和重复注册，提供逐状态 `step`、`reset`、深复制 `snapshot/restore` 以及可追溯收据。新增测试覆盖两个神经元状态互不影响、重复键失败、缺失状态失败、快照恢复和 NumPy 状态无别名。

`CellConductanceWaveform` 现在在构造时复制 NumPy 缓冲区，检查有限性、等长、严格递增时间和非负电导，并将全部数组设为只读。该修复防止 adapter 或收据生成后原位修改波形而破坏 provenance。

cycle-138 聚焦回归为 **94 passed**，独立子集复算为 **29 passed**，`py_compile` 和 `git diff --check` 均通过。收据、stdout、退出码和 SHA-256 位于 `research/full_network_rebuild_20261219/cycle_138/state_bank_repair_01/`。新的当前工程冻结为 `freeze_manifest_current_20261230.json`，13 项资产逐项匹配。历史 cycle-102、cycle-137 和 cycle-20 文件未被覆盖，旧冻结漂移仍可追踪。

该修复只完成状态所有权与值对象不可变性合同。当前 runtime 仍按细胞类型预计算值波形，未来若改为动态逐 GID 机制产生器，必须在产生器入口为每个注册神经元创建并使用 `MechanismStateBank`。因此本轮没有打开 SCA 病理机制、超声剂量、细胞转移函数、疗效或行为结论。

cycle-138 最终一致性收据为 `research/full_network_rebuild_20261219/cycle_138/state_bank_repair_01/final_consistency_receipt.json`。当前分支、manifest、13 项工程冻结资产、三个窗口交接和全局边界一致，`scientific_claims_unlocked=false`。

cycle-138 进一步补齐任务书生命周期接口 `initialize/advance`，并加入三类 LCN × 三机制共 9 个独立状态实例测试。更新后的 TUS/状态聚焦回归为 96 passed，独立子集为 31 passed。该结果仍只证明工程状态隔离与 API 合同，不证明三类细胞的真实超声响应不同。

任务书生命周期接口补齐后的最新边界：`MechanismStateBank` 的 `initialize/advance/reset/snapshot/restore` 已具备，三类 LCN × 三机制的 9 个实例测试已通过。当前仍不将预计算 cell-type waveform 解释为逐细胞动态状态。

cycle-139 任务书生命周期再审计收据为 `research/full_network_rebuild_20261219/cycle_139/taskbook_lifecycle_reaudit_01/receipt.json`。Phase 1 state registry 标为 engineering_complete，Phase 3 仍 hypothesis-only blocked，Phase 4 仍 data blocked，Phase 5 仍 biological attribution blocked，Phase 7 仍 science incomplete。

cycle-139 状态接口更新后的四条件 full-network smoke 通过，固定图为 2,576 单元、50 通路、70,876 生成边和 46,540 注册核心边。行为仍是 `incomplete=true`。该运行使用合成工程暴露值，只是回归证据。

cycle-139 对动物级拆分、holdout freeze/access、测量 provenance、条件预测和 EPSC/IPSC replay 接口完成 544 项回归。接口通过不等于已有真实动物留出，真实样本仍为零。

cycle-139 对 DD/UD/DU/UU 交换、机制竞争接口和 EPSC/IPSC replay 完成 381 项聚焦回归。该工程结果不替代真实共同时间轴、来源身份和动物级独立留出。

cycle-139 对 TUS 路线目录、声学 provenance、正式 calibration gate、native conductance 和参考积分器完成 87 项回归。相对声场仍未转换为绝对压力，thermal 仍未进入 canonical manifest。

cycle-139 固定架构和 Golgi 合同回归为 330 passed。Golgi 上游连接参数仍缺失并保持 blocked，未因工程测试通过而自动添加连接。

## cycle-140 当前冻结指针修复与全量回归分类（2026-12-30 02:17 UTC）

本轮未改变模型动力学、网络连接、疾病 profile 或 TUS transfer。聚焦回归先发现一个 provenance 失败，原因是测试仍指向 cycle-102 的历史冻结，而 cycle-138 已建立并复核了包含状态登记器的新当前冻结。历史冻结仍原样保留，测试指针改为 `cycle_138/state_bank_repair_01/freeze_manifest_current_20261230.json`。

修复后的 TUS 核心聚焦套件为 334 passed、0 failed、13 warnings。独立 preregistration 复核为 2 passed。`py_compile` 通过。修改收据位于 `research/full_network_rebuild_20261219/cycle_140/tus_reacceptance_01/`。

全量单元回归的原始结果为 3347 passed、42 failed、14 errors、13 warnings。失败分类收据位于 `research/full_network_rebuild_20261219/cycle_140/full_regression_classification_01/receipt.json`。失败主要来自历史开放数据和资料包缺失、旧 provenance 哈希、只读权限快照及历史运行目录缺失。它们没有被合成数据填充，也没有被改写成当前 TUS 核心失败。当前 TUS 核心失败在修复后为零。

本轮仍保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。工程回归不打开疾病机制、声学剂量、疗效或行为结论。

三窗口协调审计 `coordination_audit_202` 通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。历史 TUS fraction mismatch 仍记录为三个 stale artifact，当前 smoke contract 保持一致。

## cycle-141 逐 GID 状态路径补充（2026-12-30 02:33 UTC）

本轮新增了一个显式可选的逐 GID conductance stateful transport replay path。每个注册 GID 对 `g_fast_exc`、`g_K_mech` 和 `g_GABA_tonic` 各有独立状态，状态键为 `(run_id, neuron_id, mechanism_id)`。调用者必须提供唯一 `run_id`，可选的一阶 `tau_ms` 必须显式声明。

默认 runtime 没有改变。未传入 `MechanismStateBank` 时仍然使用 `precomputed_cell_type_waveform`。传入 state bank 后，packet receipt 标记 `per_gid_stateful_transport_replay`，并记录状态数、机制集合和时间常数。该路径的目标仍是已声明 waveform 的工程传输，不是由声学场实时推断细胞机制。

cycle-141 TUS 聚焦回归为 **338 passed、0 failed、13 warnings**，独立复核为 **22 passed**，`py_compile` 通过。新当前冻结为 `cycle_141/per_gid_state_path_01/freeze_manifest_current_20261230_cycle141.json`，包含 15 项工程资产。cycle-138、cycle-102 和 cycle-20 冻结均未覆盖。

该补充不改变 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。真实细胞 transfer、声学标定、疾病参数和行为闭环仍然阻断。

### cycle-141 全量兼容性回归

逐 GID 状态路径加入后，全量单元回归为 3352 passed、41 failed、14 errors、13 warnings。失败分类收据位于 `research/full_network_rebuild_20261219/cycle_141/full_regression_classification.json`。53 项属于历史开放数据或资料缺失，2 项属于旧 provenance 漂移，当前 TUS 核心失败为零。该结果没有改变科学证据等级。

### cycle-141 实际 runner smoke

在合成、明确标注 engineering-only 的 1 ms 运行中，逐 GID stateful packet 通过实际 `FullNetworkRunner.run_raw -> NeuralCircuit.advance_conductance` 调用链。目标 GID 为 374，机制状态为 1122 个，10 个 tick 全部递送，`backend_call_verified=true`。该 smoke 只证明传输和状态登记，不证明声学标定或生物学机制。

## 最终一致性补充

cycle-141 最终收据位于 `research/full_network_rebuild_20261219/cycle_141/per_gid_state_path_01/final_verification_01/receipt.json`。扩展聚焦套件 67 passed，其中三类真实 response-surface 模板的 fail-closed 门测试 6 passed。`py_compile` 与 `git diff --check` 通过，freeze 15/15 资产和 receipt pins 14/14 通过。三个模板仍为空、`template_only`、`blocked_missing_dn_cell_data`，没有填入合成校准参数。
