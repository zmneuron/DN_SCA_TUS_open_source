# 零超声正常生理优化：突触初始化、波形分解和时序对照

2026-10-11。已完成 **64 项固定诊断条件**：36 项突触协议、24 项 PC 时序／共同输入对照、4 项核函数时间步长比较。主执行新模拟 62 项，复用本轮两个相同输入的先导结果；目录另保留一个早期读出探针。44 项相关回归测试通过。**G2 仍未通过，正常参数与编译模块未改变。**

本轮推进计划 S2-02／03／04 的可执行诊断，补充数值检查；没有进行生物参数拟合、疾病对象选择或超声优化。阶段状态见 [G2_normal_report.json](G2_normal_report.json)，项目最新入口见 [modeling_revision_status.json](../modeling_revision_status.json)。上一版 32 项诊断与报告保留。

## 发现和修正的测量问题

**1. 首次无响应不能当作正常稳态突触响应。** 当前 PC→DN_E、MF→DN_E 快／慢支路的初始 `x=0`。NEST 3.9.0 的 `tsodyks2_synapse` 对第一个事件直接使用配置的 `x/u`，不会因为已静置很久而更新状态。本轮三个启动探针的首个电导响应均为零。改变 `U` 也不会自动把初始 `u` 改成同一个值。

新版协议分别测量启动状态与条件脉冲后的恢复状态。恢复协议在 100 ms 给出条件脉冲，再等待至少 `max(1000 ms, 10×tau_rec)`，随后测单脉冲、间隔 50 ms 的双脉冲、50 Hz×20 脉冲列车及 1000 ms 恢复。实际 `x/u/U/weight/tau_rec/tau_fac` 均从 NEST 读回；基础模型的初始值没有被暗中覆盖。

**2. 总电流峰值不能直接给出重叠响应的 PPR。** 新版直接记录四个受体的 NEST alpha 核状态，按实际输入中继事件和突触延迟，分解每个脉冲的电导幅度。首次响应为零时，PPR 保留为不可估计。电流另以各受体 `g×(E_rev−Vm)` 重建核对，没有用电流峰值替代释放幅度。

| 当前配置的 PC 通路 | alpha 时间常数（ms） | 恢复后首个幅度（nS） | 50 ms PPR |
|---|---:|---:|---:|
| PC→DN_E | 2.5 | 0.4000 | 0.8161 |
| PC→DN_I_NO | 1.14 | 0.0750 | 0.8161 |
| PC→DN_I_local | 25.0 | 0.0100 | 0.8161 |

三条通路的 STP 参数相同，所以分解后的 PPR 相近；它们的波形宽度不同。MF→DN_E 快／慢支路的 PPR 分别为约 1.047 和 0.683，反映当前不同的 facilitation 设置。完整 11 条连接的结果见 [synapse_summary.csv](synapse_summary.csv)。

这些值核验当前实现，不是新的实验事实。NO 的 `tau_syn2=1.14 ms` 与 local 的 `25 ms` 仍保留；alpha 核时间常数与实验单指数 IPSC 衰减常数不能直接互换，也没有据此交换两个参数。

## PC 时序与共同输入对照

每个条件为 20 条 PC 输入、8 s 模拟，前 2 s 为启动段，后续六个 1 s 周期各有一个预定事件窗口。固定三个计算种子 `26101101–26101103`，不按结果追加种子。

- 对比无 pause、共同 50 ms pause、各 PC 独立循环移位，以及 PC→DN 权重置零。
- 各 PC 都有 400 个指定源事件。pause 移除的事件移至评分窗外；循环移位保持每个 PC、每个周期的事件数和环形 ISI 分布。无 pause 与 pause 的 ISI 分布不同，跨周期边界的 ISI 也不声称相同。
- 每组再交叉“无共同 MF 驱动／有共同 MF 驱动”。共同驱动由五条 MF 输入在事件时刻产生固定短列车，同时使用模型已有快、慢支路。
- PC 切断时只将其权重设零，保留输入生成器和共同 MF 输入。原始核状态证实：切断时 PC 抑制电导为零，同一 seed 下各 PC 干预的 MF 快／慢电导逐点相同。见 [control_input_audit.json](control_input_audit.json)。

主要指标采用事件到达时间定义的前／期间／后半开窗口。报告每个 seed 内六次窗口的平均值，再作种子内配对差；六次窗口不作为独立动物或六个独立模型。

在三个计算种子中：

- 无共同 MF 输入时，`pause−无pause` 的校正增量为 **3.33–13.33 Hz**。
- 有共同 MF 输入时，切断 PC 通路后，事件期间相对前窗仍增加 **26.67–40.00 Hz**；`pause−无pause` 的配对增量为 **3.33–16.67 Hz**。

因此，当前模型的时序窗口变化可以包含明显的共同输入成分。只能按匹配对照评价 PC 贡献，不能由总放电增加推断 PC、DN 超声或治疗因果。见 [timing_summary.csv](timing_summary.csv) 和 [paired_timing_contrasts.csv](paired_timing_contrasts.csv)。这仍是单个 DN 的合成输入实验，尚未验证完整 PC–DN–IO 回路。

## 验证、复用与证据边界

- [44 项相关测试](pytest_final.log)覆盖重叠波形分解、零首响应、初始化、事件数、环形 ISI、时间窗与已有正常模型检查；不是全仓库测试。
- NEST 事件律与测得电导幅度的最大误差为 **3.10×10⁻¹³ nS**；核函数最大相对残差为 **2.81×10⁻¹³**；电流重建最大误差为 **5.68×10⁻¹⁴ pA**。这些是实现一致性检查，不是生理验收。
- 四项 `dt=0.1/0.05 ms` 比较保持物理中继延迟不变。分解幅度最大差约 **7.72×10⁻¹⁴ nS**；NO 的离散采样峰值仍有约 `4.44×10⁻⁵ nS` 的差异。见 [numerical_kernel_checks.csv](numerical_kernel_checks.csv)。没有将核函数检查推广成随机放电或完整网络收敛通过。
- [固定执行合同](execution_contract.json)和[执行账本](execution_ledger.json)保留条件、来源哈希、执行成本与失败状态；禁止自动重试和追加种子。再次执行验证为 **0 次新模拟、64 项复用**，原始文件和账本不变，见 [reuse_verification.json](reuse_verification.json)。
- [31 个受保护资产核对通过](protected_assets_verification.json)，v1 报告保持不变。原始轨迹位于 `responses/` 和两个被复用的 `pilots/` 目录；每项 `response.json` 链接实际 NPZ 和哈希。

当前仍没有条件匹配的独立训练／留出目标。DN_I_local 身份、NO 投射匹配、完整回路特异性、最终候选神经元／网络收敛均待完成，因此不拟合正常参数、不冻结新候选、不进入疾病和超声结论升级。下一步应先完成分参考域的实验波形／放电目标合同，再将这些真实测量作为校准和验证入口。

## 入口与复核

新功能实现于 `src/dn_sca_tus/benchmark/physiology_controls.py`。旧 `physiology.py` 仅增加可选状态记录接口，原调用的默认参数不变。本轮新版矩阵的入口是以下脚本；原有 v1 基准命令仍保留其原协议。

```bash
cd /root/work/DN_SCA_TUS_open_source
source scripts/activate_arm64_env.sh
python scripts/research/run_physiology_controls.py --output research/normal_physiology_v2
```

相同合同会核对原始哈希并复用；修改代码或合同后会拒绝覆盖旧运行。前后代码快照和补丁见 [source_before.json](source_before.json)、[source_after.json](source_after.json)、[changes.patch](changes.patch)；全交付索引见 [artifact_manifest.json](artifact_manifest.json)。
