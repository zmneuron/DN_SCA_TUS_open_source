# TUS 模块重构当前交付报告

生成时间为 2026-12-30。本文只描述独立工作树 `/root/work/DN_SCA_TUS_full_network_rebuild` 的当前状态。原始仓库 `/root/work/DN_SCA_TUS_open_source` 未修改，未推送 GitHub。

## 文件角色区分

用户请求要求在现有小脑网络项目中实际完成 TUS 模块审计、重构、测试和证据记录。根目录中的两个附件承担不同角色。

- `TUS模块重构_Codex执行提示词.md` 是实施规范。它规定了代码审计、接口、机制模块、竞争路线和测试门槛。它不是当前代码状态的证明。
- `SCA_LCN_TUS_原始证据审计与模型重构报告.md` 是证据边界和文献台账。它区分直接证据、代理证据和未知项。它不是动物实验结果。
- 两个文件已按附件原文放入独立工作树根目录。SHA-256 分别为 `8f35b3dd9190171be571ae1e0942ad7e0f2910ad360909be6e559545968ca0d5` 和 `d022137b08b9ff2d8fcdbddb4393e44f8179e3af1d112ddd438fe60881338483`。

## 当前工程结构

固定 reduced scaffold 保持 22 个群体、2576 个网络单元、50 条通路、70876 条动态边和 46540 条注册核心边。当前 smoke 条件为 `H_sham`、`D_sham`、`H_TUS` 和 `D_TUS`。`D_sham` 和 `D_TUS` 使用 `SCA_unspecified` 中性 profile，不代表某个具体亚型。

TUS 机制层包含以下独立工程接口。

- `g_fast_exc`
- `g_K_mech`
- `g_GABA_tonic`
- 独立 sensory drive
- `direct-LCN`、`sensory-auditory`、`off-focus`、`sham` 路线
- thermal 路线保持 fail-closed，未进入 canonical manifest
- DD、UD、DU、UU 机制交换
- PC、MF、IO 输入固定和分路消融接口
- EPSC/IPSC replay、动物级 split 和留出接口
- `(run_id, neuron_id, mechanism_id)` 状态登记器和只读 waveform 值对象

默认 runtime 仍按 cell type 预计算 waveform，再向注册 GID 扩展。cycle-141 增加了显式可选的逐 GID stateful transport replay path。该路径在调用者提供 `MechanismStateBank` 和唯一 `run_id` 时为每个 GID 建立三类机制状态，但仍以已生成 waveform 作为目标。它不是由声学场实时推断细胞机制的生物物理模型。

## 实际完成的工程修改

- 保留 legacy `CellTypeTransfer` 和 signed-current 回归边界
- 增加连续 conductance-only ABI，禁止自动回退到 signed current
- 增加三类 LCN 的独立 channel assets、reversal potentials 和 evidence hull
- 增加机制状态登记器，支持 initialize、advance、reset、snapshot、restore
- 使 `CellConductanceWaveform` 复制并锁定 NumPy 缓冲区，防止 provenance 之后的原位修改
- 增加五路线目录、thermal blocked contract、双向 transfer 和机制交换
- 增加声学 field provenance、calibration contract、backend capability 和条件预测边界
- 增加动物级数据分割、EPSC/IPSC replay、readout 和行为数据导入接口
- 增加任务书 Phase 0–7 审计、窗口协调审计、失败记录和独立复算收据

## 当前测试与收据

- TUS 核心聚焦回归在 cycle-141 逐 GID 状态路径后为 **338 passed、0 failed、13 warnings**
- 独立复核为 **22 passed**
- 实际 runner smoke 递送 374 个目标 GID、1122 个机制状态和 10 个 tick，`backend_call_verified=true`
- cycle-139 全量回归原始结果为 **3347 passed、42 failed、14 errors、13 warnings**
- 全量失败已分类保存。53 项属于历史开放数据或资料目录缺失，3 项属于旧 provenance 或冻结资产漂移，当前 TUS 核心失败为 0。没有生成合成数据来填补这些失败。
- 三窗口协调审计 `multi_window/coordination_audit_202` 通过
- 当前 manifest SHA-256 为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`

主要证据位置如下。

- `research/full_network_rebuild_20261219/cycle_140/tus_reacceptance_01/`
- `research/full_network_rebuild_20261219/cycle_140/full_regression_classification_01/receipt.json`
- `research/full_network_rebuild_20261219/cycle_140/final_consistency_receipt.json`
- `research/full_network_rebuild_20261219/cycle_139/full_network_smoke_state_bank_recheck_01/smoke_receipt.json`
- `docs/TUS_EXECUTION_COMPLETION_AUDIT_20261230.md`
- `research/full_network_rebuild_20261219/final_audit.md`

## 模块决定

| 模块 | 决定 | 当前含义 |
|---|---|---|
| 固定 reduced scaffold | Keep | 可作为工程基线，未证明完整小脑生物学正确 |
| conductance-LIF 与 legacy 接口 | Keep with boundary | 数值和兼容合同通过，legacy 仍是工程 surrogate |
| 三类 LCN response model | Revise | 只能 hypothesis-only，缺少目标细胞 response surface |
| PC→LCN 抑制减少 SCA 轴 | Revise | 竞争性假设，不能命名为 SCA1 或 SCA3 |
| direct、sensory、off-focus、sham | Keep as engineering routes | 路线可运行，实际细胞方向和剂量未标定 |
| thermal route | Stop / blocked | 缺温升轨迹、热匹配和细胞热响应面 |
| calibrated TUS prediction | 暂缓 / blocked | 缺绝对压力、个体三维声场、细胞 transfer 和独立动物留出 |
| 行为闭环 | Rebuild / data blocked | 只有导入和汇总接口，没有视频、身体动力学和真实关联 |

## 科学结论边界

当前全局字段固定为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。

工程 smoke 使用的相对或合成暴露只用于检查连接、时间轴、数值和收据。它不能证明疾病放电异常、PC 抑制减少、超声双向调控方向、治疗剂量、疗效或运动改善。

现有文献支持把 PC、MF、IO、局部抑制、内在兴奋性、听觉和热路线作为竞争机制。文献不足以为八月龄、具体 SCA 亚型小鼠外侧核三类细胞提供共同的校准 response surface。没有真实数据前，任何机制归因都保持 blocked 或 hypothesis-only。

## 恢复校准所需的最低数据

1. 确定 SCA 亚型、年龄、病程、性别和细胞身份方法。
2. 在同制备条件下取得 PC-evoked IPSC、local IPSC、MF-EPSC、F-I、Rin、自发放电和刺激前后时序。
3. 对换能器和颅骨完成绝对压力、PNP、三维个体配准、温升和 active auditory-sham 标定。
4. 以独立动物划分训练、校准和留出数据，冻结模型结构、评价指标和预处理。
5. 取得行为视频和足点轨迹后，才建立神经输出到行为的因果闭环。

## 可复现入口

```bash
cd /root/work/DN_SCA_TUS_full_network_rebuild
./scripts/run_canonical_python.sh -m pytest -q \
  tests/unit/test_dn_tus_preregistration.py \
  tests/unit/test_dn_tus_mechanistic_runtime.py \
  tests/unit/test_mechanism_state_bank.py \
  tests/unit/test_mechanistic_backend_adapter.py \
  tests/unit/test_tus_bidirectional.py \
  tests/unit/test_tus_route_catalog.py
```

完整回归的原始日志和失败分类已封存，不建议在缺失历史资料时重复运行大规模回归。

## cycle-141 状态更新

逐 GID 状态路径已接入可选 conductance packet。完整 TUS 聚焦回归为 338 passed、0 failed、13 warnings，独立复核为 22 passed。当前工程冻结为 `research/full_network_rebuild_20261219/cycle_141/per_gid_state_path_01/freeze_manifest_current_20261230_cycle141.json`，包含 15 项资产。该路径仍是 engineering-only，默认 runtime 行为没有变化。

## 最终一致性核对

最终收据为 `research/full_network_rebuild_20261219/cycle_141/per_gid_state_path_01/final_verification_01/receipt.json`。`py_compile`、`git diff --check` 和扩展最终套件 75 passed（其中状态/adapter/runner 原子子集 33 passed、模板门 6 passed、readiness/机制验证 14 passed），freeze 资产 15/15、receipt pins 14/14 通过。`SHA256SUMS` 的自引用条目按设计排除，其余条目 5/5 通过。该核对只确认工程 provenance，不改变生物学证据等级。

严格 readiness gate `cycle_141/response_surface_readiness_gate_01/readiness.json` 返回 `status=blocked`、`formal_candidate_ready=false`。三类 Tier-A response surface 均为 0 点，当前合成 paired smoke 中 sensory-only 平均效应为 6.72 Hz，direct-only 为 4.70 Hz，感觉路线不能被排除为主要解释。该结果加强了 direct-LCN 归因的阻断，不能被写成真实动物效应。

gate 的源报告已在 `cycle_141/local_provenance_rebind_01/` 做本地快照和逐字节核对，严格 readiness recheck 结果不变。该操作只消除对原始仓库绝对路径的运行时依赖，没有增加实验或生物学证据。
