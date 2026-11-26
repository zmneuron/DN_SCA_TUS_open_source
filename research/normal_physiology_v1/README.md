# 零超声正常生理：真实诊断与待补证据

2026-10-11。当前状态为 **32 项真实 NEST 诊断完成，G2 未通过，未冻结新的正常候选**。全部使用未修改的 Normal V2 配置与参数，超声关闭。未进行拟合，没有人为调参以使诊断通过。

## 已执行的协议

| 协议 | 数量 | 实际执行内容 |
|---|---:|---|
| 内在活动 | 15 | DN_E、DN_I_NO、DN_I_local、PC、IO，各相对原基线施加 −50、0、+50 pA；3 s，排除前 0.5 s |
| 抑制后恢复 | 4 | 三类 DN 与 IO；恢复窗随实际输入连接延迟平移，禁止与抑制期重叠 |
| PC→DN 突触 | 9 | 三类 DN 各测 10、50、100 ms 输入间隔；实际使用配置中的 NEST 突触，记录 Vm／I_syn |
| PC 时序及连接切断 | 4 | 同步比例 0、0.5，各与 PC→DN_E 权重置零配对；每个 PC 每秒 50 个事件，含 50 ms pause |

所有响应保留 Vm、I_syn、I_AHP、Ca_real 和 spikes，并记录配置、参数及代码哈希；见 [paired_diagnostics/diagnostic_status.json](paired_diagnostics/diagnostic_status.json) 和 [diagnostic_metrics.csv](paired_diagnostics/diagnostic_metrics.csv)。`response.npz` 为实际轨迹，旁边的 `response.json` 包含刺激和来源说明。`diagnostics/` 中另有 3 个先导输出，不纳入 32 项配对集合。

## 当前观测及解释范围

以下只是单细胞／小回路诊断，不是独立生理验收区间。

| 细胞类型 | −50 pA 放电率（Hz） | 原基线（Hz） | +50 pA（Hz） |
|---|---:|---:|---:|
| DN_E | 34.8 | 50.4 | 67.2 |
| DN_I_NO | 0 | 20.0 | 36.4 |
| DN_I_local | 0 | 9.6 | 65.6 |
| PC | 54.0 | 57.2 | 62.0 |
| IO | 0.4 | 2.0 | 17.2 |

PC→三类 DN 的这 9 项诊断均出现负的突触电流；PC→DN_E 在 50 ms 双脉冲条件的最小 I_syn 为 −5.8641 pA、估计最大电导为 0.25285 nS。这核对了现有实现的方向，尚未完成实验 IPSC 核函数拟合或 paired-pulse/train/recovery 验证。

PC→DN_E 未切断时，当前输入探针的 pause 前／期间率为 40／60 Hz；连接切断后相应窗口为 60／40 Hz。切断条件中也出现短窗波动，说明不能把单次窗口差异直接解释为 PC 因果传递。后续须加入无 pause、时序打乱、共同输入控制及足够长的条件匹配观测。当前输入匹配每个 PC 的事件数，**没有声称 ISI 分布完全匹配**。

IO 反跳诊断的短基线窗没有 spike，因此 `rebound_ratio=NaN`；这保留为不可估计，不能用零或无穷大冒充反跳强度，也不能由此要求所有细胞具有强反跳。现有 `g_Ca_T=0`，点模型的 `Ca_real` 状态不能直接解释成绝对胞内钙浓度。

## 数据目标与科学验收

[physiology_targets.csv](physiology_targets.csv)从已有 v71 来源审计提取 11 条非超声先验，保留物种、年龄／制备、细胞身份、协议与迁移边界。验收上下界和训练／留出分组尚未定型，当前合格独立目标数为 0。没有把文献描述中的单个数字直接设为合格阈值。

[metric_capabilities.json](metric_capabilities.json)区分点模型可测指标与不支持指标。模型可以报告 rate、ISI、pause、条件性恢复及内部状态；不能据此验证生物动作电位宽度、绝对钙浓度或仅凭名称识别 SK／CaT 电流。DN_I_local 身份仍缺独立依据；NO 参考必须包含投射身份，不能与普通 GAD 阳性细胞直接等同。

[G2_normal_report.json](G2_normal_report.json)明确记录尚缺：

1. 按参考域建立条件匹配的原始目标、单位及不确定性，并在校准前冻结训练／独立留出。
2. 补 MF、NO、local 突触，以及列车、恢复和实验核函数比较。
3. 补 PC–DN–IO 全回路时序、源切断、时序／连接打乱和共同输入控制。
4. 预先固定评估预算，以实际模拟输出执行分层拟合；禁止按期望治疗改善拟合正常模型。
5. 对最终候选做独立生理验证、数值时间步长收敛和零超声检查，随后才能冻结候选。

完整正常网络的一次工程运行已通过软件检查与原有放电率守卫；其四项独立生理验证仍缺证据，不能覆盖上述缺口。疾病对象仍为第三阶段定型项，本目录不选择 SCA 亚型，也不构成 SCA 治疗或功能获益证据。

入口代码为 `src/dn_sca_tus/benchmark/physiology.py`；有界执行脚本为 `scripts/research/run_zero_ultrasound_diagnostics.py`。脚本识别已完成且来源相同的响应并复用，来源变化时拒绝覆盖旧数据。
