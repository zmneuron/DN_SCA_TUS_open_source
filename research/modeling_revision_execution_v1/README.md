# DN–SCA–TUS 建模修改与验证：首批执行报告

2026-10-11。对应 `research/modeling_revision_plan_20261011` 的五阶段计划。

**第一阶段工程修复与验证已完成，第二阶段已完成首批真实零超声诊断，正常生理科学验收仍未通过。** SCA 亚型、物种／品系、基因型与病程维持未定，第三阶段定型；没有默认选择 SCA1。第三至五阶段尚未启动。

本报告记录实际执行。原计划中的 `stage_gates.json` 保留为计划合同；观测状态见 [execution_stage_status.json](execution_stage_status.json)，24 项工作的实施状态见 [work_package_status.csv](work_package_status.csv)。

## 已落地的修改

| 项目 | 实现与影响 | 证据 |
|---|---|---|
| 记录与统计 | H5 保存实际记录 GID 和覆盖时间；保留全沉默记录器；完整记录群体作分母，使用固定半开时间窗；不可估计的 ISI 指标为缺失值。旧记录只有证明全群体记录后才补沉默数，无法恢复的个体 GID 不伪造。 | `analysis/recording.py`、`analysis/core.py`、`benchmark/metrics.py`；[软件反例](analysis_regression_cases.json) |
| 生理验收 | 软件完整性、放电率守卫、生理、疾病、直接归因和功能分层。CSV 存在或 `not_available` 不构成生理通过。生理入口要求实际响应、哈希匹配原始记录和带来源的独立目标。 | `validation/physiology.py`、`validation/core.py`；[验收检查](validation_contract_report.json) |
| 消融 | 在所有生成器组合完成后关闭最终效应器；实现 direct/sensory 总支路与局部抑制响应开关；网络层加入 local→DN_E 切断。快速效应器阻断与上游 AHP 状态阻断区分。 | `stimulation/mechanistic_runtime.py`、`simulation/runner.py`；[消融验证索引](ablation_matrix.json) |
| 反转电位 | 选中机制的电位覆盖通道默认值，显式写入实际 NEST 神经元并逐个读回；记录有效参数。 | `legacy_runtime/run_batch_tus.py`；[NEST 读回](reversal_readback_report.json) |
| 暴露合同 | 场文件与协议哈希、源压力语义、载频和时序关联。没有经过验证的缩放时，源压力不匹配直接报错；正式暴露拒绝解析 fixture。 | `stimulation/exposure.py`、`acoustics3d/runtime_export.py`；[暴露报告](exposure_contract_report.json) |
| 候选与执行来源 | 显式能力代替文件名判断；检查父资产哈希、scaffold 嵌入模型／突触配置；运行键包括有效输入、仿真代码、模块和软件版本；复用前核对原始 H5，保留失败成本。 | `simulation/contracts.py`、`simulation/identity.py`；[候选合同](candidate_capability_contract.json) |
| 真实生理入口 | 内在活动、反跳、PC→DN 突触和 PC 时序协议使用实际 NEST 响应。旧合成 PC→DN 时间序列和 STP 公式保留为明确命名的 fixture。 | `benchmark/physiology.py`、`benchmark/protocols.py` |
| 校准目标 | 禁用以参数在区间内的位置冒充误差的 synapse/network 优化；提供要求实际原始响应、固定评估上限及失败记录的目标函数。尚未运行生物拟合。 | `benchmark/calibration.py` |

## 已完成验证

- **104 项相关测试通过，0 失败、0 跳过**；12 条第三方弃用警告。见 [最终日志](pytest_final.log) 和 [JUnit](pytest_final.xml)。这是 14 个受影响测试文件，不是全仓库测试。此前审计中未完成的 21 项 WHS 检查本轮未执行。
- **真实 NEST 3.9.0 三类 DN 检查通过**：快速通道关闭后实际膜电流归零；AHP 通道实际生效；`E_K_US = −90 mV` 逐细胞读回；all-off 与 sham 的 Vm、spikes 相同。固定 1 nS 电流关系最大误差 0 pA。原始小细胞轨迹见 [nest_integration.json](nest_integration.json)。
- **完整 Normal V2 网络只补跑一次**，seed `26101101`；软件和原有放电率守卫通过，四项独立生理验证缺失，`scientific_gate_pass=false`。见 [full_network_smoke.json](full_network_smoke.json)。单个计算种子不能替代跨种子稳定性或动物重复。
- 原正常／疾病配置、参数、scaffold、被快照覆盖的声场、NESTML 和编译模块校验一致。逐文件证据见 [protected_assets_verification.json](protected_assets_verification.json)。`model_registry.yaml` 的变动为能力元数据。

第一阶段的工程结论见 [G1_engineering_report.json](G1_engineering_report.json)。通过 G1 允许进入正常生理验证，不构成正常生理或治疗模型通过。

## 历史结果处置

审查 **149 个运行目录**：127 个有原始 H5；125 个可重分析，2 个因请求时间窗超过实际记录长度被拒绝，22 个无原始输出。本次历史重分析没有重新模拟网络，也没有覆盖旧结果。

[重分析差异](reanalysis_changes.csv)包含 10,695 项前后比较。例如同一历史运行 `results/mechanistic_ahpoff_burnin_n10_20260717/20260717T090823Z-research-normal_v2_dn_tus_mechanistic` 的第一个重复，IO 群体率由 0.92053 修正为 0.78571 Hz，IO 沉默比例由 0 修正为 0.46429；PC 率由 58.45012 修正为 58.36111 Hz。这些是分母／时间窗修正后的统计变化，不是新的生物效应。

[affected_runs.csv](affected_runs.csv)另列注入影响：

- 43 个运行识别出实际注入会改变，需要有条件地选择性重跑；主要是活跃通道反转电位、最终快速通道消融及感觉支路开关。
- 68 个未识别出本批修复导致的注入变化，包含真正的 all-off／sensory-only 对照；该结论不等于生物学有效。
- 16 个缺少匹配的历史协议哈希或协议已变化，保留为来源不足。
- 22 个无原始结果，不评估动力学影响。

分类使用实际执行模式、匹配资产和小型波形比较，保留“资产参数置零”的有效消融，不按文件名推断开关失效。历史声场缺少合格的源压力参考，**43 个条件本轮没有盲目重跑**；后续须先补合格暴露与冻结状态，再选择所需条件。历史 PC-targeted calibrated overlay 仍明确不作为直接 DN 疗效证据。

## 第二阶段与后续边界

第二阶段原始数据和解释见 [零超声诊断报告](../normal_physiology_v1/README.md) 与 [G2_normal_report.json](../normal_physiology_v1/G2_normal_report.json)。已执行 32 项真实响应诊断；11 条非超声来源先验按参考域保留，尚未转为条件匹配的独立验收区间。

下一步按顺序完成：参考域与细胞身份 → 带单位／不确定性的训练及留出目标 → MF、NO、local 与列车／恢复突触协议 → PC–DN–IO 时序和连接特异性 → 有预算的真实输出校准 → 独立正常验证和最终候选时间步长收敛。G2 完成前不升级疾病候选。

第四阶段尚待处理的机制问题仍存在：`expected_direction` 参与选择部分刺激输入、固定 duty 下 PRF 作用尚未识别、AHP 仍由包络驱动。本轮没有宣称这些问题已修复，也没有进行疾病救援、实际 DN 靶向、感觉混杂归因或功能终点验证。

## 复核与复用

```bash
cd /root/work/DN_SCA_TUS_open_source
source scripts/activate_arm64_env.sh
# 只刷新影响分类，不重复读 spikes 或模拟网络
python scripts/research/reanalyze_modeling_revision.py --output research/modeling_revision_execution_v1 --inventory-only
# 检查已完成诊断来源并复用原始响应；不匹配时拒绝覆盖
python scripts/research/run_zero_ultrasound_diagnostics.py --output research/normal_physiology_v1/paired_diagnostics
# 重建执行证据索引，不跑网络
python scripts/research/report_modeling_revision.py
```

修改前源文件在 [source_before.tar.gz](source_before.tar.gz)，哈希在 [source_snapshot.json](source_snapshot.json)；修改后哈希及完整源代码差异在 [source_after.json](source_after.json) 和 [changes.patch](changes.patch)。本项目不是 Git checkout。根目录旧发行版 `SHA256SUMS` 没有全量重建；本批执行以这些独立快照及 [execution_evidence_manifest.json](execution_evidence_manifest.json) 为准。
