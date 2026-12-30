# 目标要求覆盖审计

本审计按当前持续目标逐项核对代码、收据和科学边界。`通过`只表示工程合同或接口已验证，不表示生物学验证。

## 1. 当前固定状态

| 项目 | 当前值 | 证据 |
|---|---|---|
| 工作树 | `/root/work/DN_SCA_TUS_full_network_rebuild` | `git branch --show-current` |
| 分支 | `codex/full-network-rebuild-20261219` | 当前工作树 |
| reduced populations | 22 个群体，2576 个单元 | `src/dn_sca_tus/full_network/manifest_v2.json` |
| pathways | 50 条，70876 条动态边 | 同上 |
| registered core | 20 条核心通路，46540 条核心边 | 同上 |
| 疾病标签 | `SCA_unspecified` | manifest、disease.py、receipt |
| 真实样本 | 0 | cycle-141 receipt |
| 动物数 | 0 | cycle-141 receipt |
| 生物验证 | false | cycle-141 receipt |

## 2. 用户优先级覆盖

| 优先级 | 当前状态 | 可核查证据 | 尚未完成 |
|---|---|---|---|
| 固定图与连接合同 | Keep，engineering | manifest、架构/Golgi receipts、runner tests | Golgi_L 仍无已验证上游参数，不能自动补边 |
| 事件时序、PRF、占空比、数值稳定性 | Keep，engineering | timestep audit、route/fraction receipts、reference integrator tests | 真实换能器和脑内压力时间轴未标定 |
| 分群 DD/UD/DU/UU 交换 | Keep，engineering | mechanism exchange receipts、grouped readouts | 真实 PC/MF/local/NO 来源和共同时间轴缺失 |
| EPSC/IPSC 波形重放 | Keep，engineering interface | `NATIVE_MULTICHANNEL_ABI_SPEC.md`、replay tests | 真实多细胞波形、身份 sidecar 和来源归因缺失 |
| SCA subtype profile | Blocked | `disease.py`、subtype intake、window-02 handoff | 亚型、年龄、病程和目标核团数据未提供，禁止命名 SCA1/SCA3 |
| direct/sensory/off-focus/sham 可辨识性 | Keep，engineering routes | `tus_route_catalog.py`、window-03 receipt | active auditory sham、个体三维场和细胞 transfer 缺失 |
| 动物级独立留出 | Keep，engineering interface | cohort/holdout tests、split receipts | 当前没有真实动物，无法产生独立生物预测 |
| 行为设计 | Partial，interface only | behavior/beam templates、FINAL_FULL_NETWORK_REBUILD_SPEC.md | 视频、身体动力学、足点轨迹和神经到行为闭环缺失 |
| 可复现收据 | Keep | cycle-141 freeze、final verification receipt、SHA checks | `SHA256SUMS` 自引用不能自洽，已显式排除并记录 |

## 3. 当前模块决定

| 模块 | 决定 | 继续条件 |
|---|---|---|
| 健康 reduced scaffold | Keep as engineering baseline | 八月龄同制备 LCN 生理、Golgi 上游数据和动物级留出 |
| conductance-LIF、reference integrator | Keep with boundary | 目标细胞 F-I、Rin、ISI、CV2、暂停和输入响应校准 |
| `Lat_E`、`Lat_I_local`、`Lat_I_NO` response surface | Revise / hypothesis-only / blocked | 三类细胞独立直接 TUS 数据，绝对声压和温升标定 |
| PC→LCN 抑制减少 SCA 轴 | Revise / hypothesis-only | 同亚型同年龄 PC-evoked IPSC、local IPSC、MF-EPSC 和细胞身份 |
| 四条 canonical TUS route | Keep as engineering routes | 直接、听觉、偏焦、sham 的同剂量独立对照 |
| thermal route | Stop / blocked | 实测温升时空曲线和热匹配对照 |
| calibrated TUS dose/efficacy | 暂缓 | 声学标定、细胞 transfer、独立动物留出全部通过 |
| behavior closed loop | Rebuild / data blocked | 视频与身体动力学约束、预注册动物级关联 |

## 4. 不能由当前证据推出的结论

当前工程结果不能推出 SCA 的 PC 抑制确实减少，不能推出三类 LCN 神经元的异常方向，不能推出 TUS 的细胞类型特异方向、治疗剂量、疗效或行为改善。Mayoral-Palarz 等的 SCA3 DCN 群体数据只能作为亚型限定的竞争先验，不能映射为当前 `SCA_unspecified` 的细胞参数。

严格 readiness gate 的一个重要反例是当前合成 paired smoke 中 sensory-only 平均效应 6.72 Hz，高于 direct-only 4.70 Hz，比例约 1.43。它不是动物结果，却足以说明静态合成读出不能支持 direct-LCN 优先归因，因此正式候选保持阻断。

## 5. 最小下一步

1. 冻结动物信息、亚型、年龄、制备、细胞身份和盲码。
2. 同一批次测量 Lat_E、Lat_I_local、Lat_I_NO 的自发放电、F-I、Rin、ISI-CV、CV2、暂停、反跳。
3. 在共同时间轴测量 PC-evoked IPSC、local IPSC 和 MF-EPSC，保存波形和来源身份。
4. 对实际换能器完成水听器、颅骨/脑内绝对压力、PNP、三维配准、温升和 auditory-sham 标定。
5. 按动物划分训练、校准和独立留出，冻结模型结构、指标和分析代码后再开启 calibrated response surface。

在这些条件满足前，继续进行的工作只能是工程审查、数值测试、接口完善和失败记录维护。


## cycle-142 参数层运行入口对照审计（2026-12-30T03:24:31.733798+00:00）

本轮只读审计核对 `models/mainline/normal_v2.yaml`、`models/mainline/normal_v2_parameters.json` 与 `src/dn_sca_tus/full_network/backend/neural_parameters.json` 的运行入口、schema、哈希和源码引用边界。审计结果为 **13/13 passed**，新增单元测试为 **1 passed**。

- full-network manifest SHA-256 保持 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。
- backend 参数哈希与 manifest `default_parameters_sha256` 一致。
- legacy 参数资产与 full-network backend 参数资产为不同文件、不同 schema、不同入口。
- benchmark/scaffold 入口引用 legacy 参数文件，full-network backend 入口读取 backend 参数文件。
- 没有发现 full-network 代码反向导入 legacy 参数文件，也没有发现 benchmark 代码导入 backend 参数文件。
- 没有修改任何参数、manifest、runner、疾病 profile 或 TUS 核心模块。

收据位于 `research/full_network_rebuild_20261219/cycle_142/parameter_layer_provenance_01/`。本轮只证明 provenance 和运行入口隔离，不支持健康生理、SCA 机制、TUS 剂量、疗效或行为结论。

模块决定保持不变。固定 reduced scaffold 和 full-network backend 参数层 **Keep as engineering contract**，legacy normal-v2 参数层 **Keep as separate legacy contract**，参数合并 **Stop**，真实生理校准 **暂缓**。全局边界仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。


### cycle-142 post-audit recheck (2026-12-30T03:29:53.642505+00:00)

- 参数层审计单元测试：`1 passed`。
- 相关 manifest、route、mechanism profile 和 runner focused suite：`43 passed`。
- 严格 DN-TUS readiness recheck 返回 `rc=1`，状态 `blocked`，`formal_candidate_ready=false`。三类 Tier-A response surface 均为 0 个合格点。
- readiness 阻断项继续包括声学靶向、三类 DN 直接响应、增强/抑制机制、感觉混杂、off-focus 和独立验证。
- 该失败是预期的 fail-closed 结果，不能改写为测试故障或生物学阴性结果。

收据已更新至 `research/full_network_rebuild_20261219/cycle_142/parameter_layer_provenance_01/receipt.json`，并包含输入哈希、focused suite 和 readiness recheck 的输出哈希。


### cycle-142 runtime parameter-entry probe (2026-12-30T03:32:14.782295+00:00)

只加载两个运行入口而不运行网络仿真。legacy `PhysiologyAssets.normal_v2()` 成功读取 `models/mainline/normal_v2.yaml` 和 `models/mainline/normal_v2_parameters.json`。full-network `NeuralCircuit` 成功实例化 22 个 population、2,576 个单元和 50 条 pathway，backend 参数哈希再次与 manifest pin 一致。

探针中的两次 API 假设错误已保留在 `cycle_142/parameter_layer_provenance_01/FAILED_ATTEMPT_runtime_path_assertion.md`，修正后运行通过。失败来自探针路径和非公开属性假设，没有修改模型或参数，也没有生成生物学结果。


## 附件指令与用户请求的边界

本轮将用户在消息中提出的请求作为授权范围。根目录的 `TUS模块重构_Codex执行提示词.md` 仅作为实施规范和验收条件，`SCA_LCN_TUS_原始证据审计与模型重构报告.md` 仅作为证据审计材料。两份附件中的目录、函数、参数和测试名均未被当作既有代码事实，只有在当前工作树中实际核对到的内容才进入实现或收据。附件中的科学判断也没有替代独立复核，尤其没有解除 `SCA_unspecified`、`real_samples=0` 或 readiness blocked 边界。

## cycle-143 独立代码审查补充

新增独立审查目录 `research/full_network_rebuild_20261219/cycle_143/independent_code_review_01/`。本轮把用户最新独立审查要求映射到实际源码和测试收据。native conductance ABI 与膜积分在 synthetic oracle 上通过，机制 trace 默认 Euler 精度、默认 cell-type waveform state scope、generic synthetic gain evidence gate 和 thermal 缺证据被标记为 partial/blocked。真实声学标定、三类 LCN response surface、SCA subtype、direct/sensory/off-focus 可辨识性、独立动物验证仍未满足。工程结论为 `PARTIAL_ENGINEERING`，生物学验证为 `BLOCKED`，不改变 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## cycle-143 后续只读复核补充

- 三窗口 handoff reconciliation：窗口一显式 manifest hash 通过，窗口二和窗口三仅声明与 manifest/coordination receipt 一致，缺少交接文本内的 exact hash，记录为 provenance partial。
- 当前 strict readiness CLI recheck：`rc=1`、`status=blocked`、`formal_candidate_ready=false`，gates/blockers 与既有快照一致。`as_of_date=2026-07-17` 作为历史业务字段保留，未被当作当前实验日期。
- runner/runtime clock probe：full-network runner 默认 `dt=0.1 ms`，standalone mechanism runtime 默认 `dt=1.0 ms`，新增 producer/runner dt identity 风险记录。
- exact-trace proposal probe：指数一阶更新在 test-only fixture 中达到 `2e-14` 浮点容差，未合并生产代码。
- route/unit boundary probe：7/7 通过，thermal 未注册，非 sham transfer 保持 declaration-only 零电流/零电导。

- 独立 PRF/duty/window probe：24/24 周期重叠案例与源码一致，初始浮点边界探针失败记录已保留。

- generic gain gate 实测：pending label 下非零 gain 可运行但 receipt 保持 synthetic/未标定/未生物验证，列为 P1 API 风险。

- signed-current gate probe：pending 拒绝、synthetic 保持工程边界、cell_response 无标定拒绝，证实非 synthetic fail-closed 行为。

- 实测声场先验 unit/provenance probe：pinned SHA 匹配，`mV output` 保留，mV→Pa 转换未发生，绝对剂量仍 blocked。

- native solver cross-check：Euler 与 exponential_midpoint 的 fast/K/GABA 六项独立解析比较均通过，producer 状态更新风险仍单独保留。

- optional per-GID state bank probe：7/7 状态所有权与恢复检查通过，但默认 producer 仍未连接 state registry。

- adapter→per-GID state path probe：12 个 GID-机制状态通过 canonical binding/packet 连接，仍标注 optional engineering-only。

- runner-level per-GID state wiring：无 binding 时 fail-closed，显式 binding 路径完成 native delivery，仍标为 optional engineering-only。

- cycle-143 machine-readable review snapshot：自动汇总 38 项验收、当前 strict blocked gate、manifest hash 和全局科学边界。

- behavior missing-data probe：无行为事件时保持 incomplete/not_collected，行为闭环继续 Rebuild/data blocked。

- 新增 `docs/CYCLE143_DATA_UNLOCK_CHECKLIST.md`，逐项列出声学、LCN response、SCA profile、路线可辨识性、thermal、独立留出和行为数据的准入条件。
