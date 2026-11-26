# 超声调控齿状核治疗 SCA 的建模审计

审计日期：2026 年 10 月 11 日，Asia/Taipei。对象：当前工作区的注册模型、实际运行代码、声场与参数资产、已有仿真结果、截至 2026 年 9 月 23 日的项目内证据审计。

**当前模型可以开展带有明确限制的 PC–DN–IO 网络与超声机制假设研究，但尚未贯通“特定 SCA 病理状态 → 直接 DN 超声作用 → 神经活动恢复 → 共济失调改善”的验证链。主要障碍同时存在于疾病定义、正常生理基础、声学剂量、机制实现和功能终点。** 增加仿真种子或搜索更多“恢复正常放电率”的参数，不能补上这些断点。

本次新增审计报告、复现脚本和结果记录；模型源码、注册表、参数和历史仿真结果保持原样。下文把已复现的实现缺陷、已有数据呈现的失败、以及尚缺的科学证据分别说明。P1 表示会影响核心研究结论，应优先处理；P2 表示会影响定量解释或功能外推。优先级不是临床风险分级。

## 模块之间的实际关系

| 模块 | 当前实际对象 | 对治疗目标的限制 |
|---|---|---|
| 历史 Normal 与 SCA | 单一 DN_I 的 PC–DN–IO 网络，使用不同 scaffold | 不是保持同一连接图的疾病扰动对照 |
| 历史 SCA+TUS overlay | PC 刺激，加突触权重和恒定电流校准 | 不能归因为直接 DN 超声效应 |
| Normal V2 | DN_E、DN_I_NO、DN_I_local 三类细胞 | 正常候选，完整细胞与时序生理验证仍不足 |
| Mechanistic V2 和 open-data TUS | 正常 V2 加预定义兴奋、抑制、双相和感觉输入假设 | 尚未连接三类细胞的 SCA 状态；直接 DN 参数未被实验识别 |
| 声场模块 | 已有真实解剖研究计算；当前 V3 协议引用解析 fixture | 尚无合格的配准、材料标定和收敛的正式 DN 场 |
| EMG readout | 独立于网络的假设 GLM | 没有经验证的 SCA 运动障碍和疗效映射 |

## 十二项主要发现

### F01 P1 治疗目标与当前主线不一致

`mainline.sca_tus_overlay` 使用 PC-targeted surrogate，同时把 PC→DN_E 权重设为 −1.18、PC→DN_I 权重设为 −0.15、DN_I 恒定电流设为 192.5 pA。SCA 基线的 PC→DN_E 权重为 −1.2，其他相关参数也不完全相同。因此，即使出现向正常方向恢复，也混合了刺激和人工网络校准效应。

较新的直接 DN 机制模型使用 `normal_v2.yaml`、`condition_mode: normal`，没有注册经过验证的三类 DN 的 SCA+direct-DN-TUS 对应模型。疾病桥接报告仍为 `blocked_incompatible_disease_and_dn_tus_scaffolds`。这是项目目标尚未落到同一模型上的首要断点。

依据：[历史治疗配置](/root/work/DN_SCA_TUS_open_source/model_registry.yaml:366)、[直接 DN 正常模型](/root/work/DN_SCA_TUS_open_source/model_registry.yaml:118)、[疾病桥接状态](/root/work/DN_SCA_TUS_open_source/research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_gate.json)。

处理：建立从同一正常三类 DN 网络派生的明确疾病状态；Normal、SCA、Normal+DN-TUS、SCA+DN-TUS 使用相同细胞身份和基础连接。治疗分支只施加预先定义的刺激，不顺带改动病理权重或恒定电流。历史 overlay 保留为独立校准对照。

### F02 P1 当前 SCA 表型不足以代表指定 SCA 亚型

已有五个配对种子的疾病审计发现：历史 SCA 的 DN_E 放电率中位数约 38.46→45.38 Hz，但 CV2、ISI 偏度和长 ISI 指标下降，更接近项目所比较的非退行性、节律较规则的共济失调状态，未通过 pause-prone SCA1 的方向要求。后续两个竞争状态通过的只是预定义趋势检查，仍不允许正式疾病或疗效使用。

本次直接读取 HDF5 还确认：Normal 的 DN_I 为 149、MF 为 101；SCA 的 DN_I 为 144、MF 为 99。相同 seed 不能使不同 scaffold 成为 matched-connectome 对照。病理效果中混有群体和连接结构变化，必须拆开解释。

依据：[SCA 状态审计](/root/work/DN_SCA_TUS_open_source/results/sca_state_audit_v1/sca_state_open_data_audit.json)、[两种状态竞争结果](/root/work/DN_SCA_TUS_open_source/results/sca_state_hypothesis_v1/state_hypothesis_audit.json)、[本次群体数复核](/root/work/DN_SCA_TUS_open_source/research/modeling_audit_20261011/probe_results.json)。

处理：先固定物种、SCA 亚型和病程；将 PC 低活动、输入时序改变、DN 内源性改变和退变结构改变设为有依据的独立扰动。联合检验 rate、CV2、burst、pause 和 NO→IO 反馈。不能把“DN_E 降频”自动定义为改善。

### F03 P1 正常细胞和环路的生理基础仍需要验证

Normal V2 的平均放电范围和部分 NO→IO 检查有运行依据，但不足以证明完整电生理正确。现有 DN_E 的 E_L、阈值、重置、电流和时间常数明显偏离被引用的上游 E-GLIF 来源；模型方程也做过修改，不能直接继承上游验证。DN_I_local 尚缺独立身份与参数桥接。SWC 只参与空间与连接，不参与多区室膜求解。

当前 NO 的 `tau_syn2=1.14 ms`、local 为 `25 ms`。归档的投射标记 NO 文献提示慢 IPSC 值得专门复核，但 alpha 核参数与实验单指数衰减常数不等价，不能直接交换两个值。本次读取编译后 NEST 模型也确认 `g_Ca_T` 默认 0，正常 V2 YAML 没有启用它；存在代码接口不等于 T 型钙通道已贡献当前反跳。

连接方面，PC 微区标签已保存，但文档要求的微区内和跨微区收敛策略未完整实现。已有十种子 PC→DN_E 切断实验支持平均抑制和 burst 稳定作用，未识别连接特异的毫秒 pause/rebound 传递；这应作为后续验证目标，不能被“平均放电达标”替代。

依据：[来源和参数审计](/root/work/DN_SCA_TUS_open_source/research/open_data_v71_dcn_modeling_code_audit/README.md)、[当前细胞参数](/root/work/DN_SCA_TUS_open_source/models/mainline/normal_v2.yaml:480)、[Normal V2 边界](/root/work/DN_SCA_TUS_open_source/docs/normal_v2_candidate.md)、[PC 源切断结果](/root/work/DN_SCA_TUS_open_source/research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_audit.json)。

处理：优先做零超声的独立 f–I、适应、IPSC 波形、AHP、强弱超极化反跳及恢复实验；按递质、投射、年龄和制备条件匹配来源。多室模型可作为单细胞机制参照，无需把整个网络改为多室模型。PC 时序验证必须记录实际 postsynaptic DN spikes。

### F04 P1 当前网络输入场是解析测试场

V3 协议引用 `assets/acoustic/dn_target_field_3d_hypothesis.h5`。本次读取该文件，`simulation_kind=deterministic_fixture`，元数据明确写明它不是 k-Wave 压力解。其几何映射把人工 scaffold 缩放到 DN 椭球代理，不能当作个体解剖配准。

项目确有二维和缩减三维 k-Wave 研究输出，但不能与此网络输入文件混同。最新 `real_field_status.json` 仍记录 DN/PC 正式配准、HU 材料映射及收敛失败；fixture 的三档网格审计也未通过。网络场中的固定温升筛查值不构成针对当前刺激协议的热传导验证。

依据：[实际引用协议](/root/work/DN_SCA_TUS_open_source/assets/protocols/dn_tus/mechanistic_v3/biphasic_enhancement_then_post_suppression_v3.json)、[正式场状态](/root/work/DN_SCA_TUS_open_source/assets/acoustic/real_field_status.json)、[网格结果](/root/work/DN_SCA_TUS_open_source/research/kwave_runtime/ratlas_lh_3d/ratlas_lh_3d_convergence_report.json)、[空间导出实现](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/acoustics3d/runtime_export.py:46)。

处理：先固定真实物种和目标坐标，形成颅骨材料、DN/PC 掩膜、源幅度、三维压力与热模型的同一条来源链；通过网格和导航误差检查后才用于真实选择性或安全解释。现有 fixture 继续用于工程检查。

### F05 P1 双向机制由协议选择且对部分刺激参数不敏感

运行时根据 `expected_direction == enhancement` 启用快速兴奋；抑制和双相则分别选择 tonic GABA 或预定义 AHP 过程。因此它目前检验的是指定机制能产生什么结果，尚不能从同一组机制参数预测声学条件如何使方向发生转换。三类 DN 的直接超声响应仍无正式数据标定。

本次使用通过完整资产校验的协议比较：1000 Hz、0.1 ms 与 500 Hz、0.2 ms，二者占空比均为 0.1，产生的所有直接电导波形逐点相同。运行时使用 during 矩形包络和 pressure/duty 缩放，PRF 与 pulse width 主要参与合同检查，未形成可辨识的脉冲响应。双相 AHP 状态由包络驱动的 fast_state 累积，不读取实际细胞 spike、Ca 或膜电位；它不能单凭名称证明 Ca/SK 生物机制。

依据：[包络与机制生成](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py:97)、[方向选择](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py:215)、[双相状态方程](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic.py:350)、复现记录中的 `prf_insensitivity`。

处理：把机制模型、声学输入和预期结果标签分离。若采用时间平均近似，应明确哪些刺激维度无法预测并拒绝相应优化；若研究 PRF 和 train effects，应加入经验证的脉冲平均或逐脉冲动力学。K2P、Ca/SK、突触 GABA 和 tonic GABA 应作为不同机制处理。

### F06 P1 协议压力与空间声场缺少统一剂量基准

实际注入阶段用 HDF5 的局部压力重新生成 DN 电导，却没有把协议压力与声场参考源幅度进行一致性核验或换算。感觉驱动仍按协议压力缩放。同一 HDF5 场可以被名义压力不同的协议复用。

复现中，局部场保持 200 kPa，名义压力从 300 改为 100 kPa，直接 DN 电导完全相同，而感觉输入改变。因此一个名义压力扫描可能只改变感觉效应，扭曲 direct/sensory 比值。这里不主张不加条件地线性缩放；声场必须有明确参考源参数和适用条件。

依据：[局部压力接入](/root/work/DN_SCA_TUS_open_source/legacy_runtime/run_batch_tus.py:1254)、[感觉剂量计算](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py:135)、复现记录中的 `pressure_reference_disconnect`。

处理：建立 source pressure、in-situ pressure 与局部 dose 的明确语义；不匹配时拒绝运行，或在已验证的传播范围内进行统一换算。直接、感觉和安全计算都必须追溯到同一实际协议。

### F07 P1 消融合同存在执行缺陷

`fast_mechano_excitation_off` 在快速兴奋数组清零后，双相和 local-recruitment 分支又重新赋值。本次双相复现的 DN_E 快速电导峰值关闭前后均为 **0.461880 nS**；另外两类也逐点相同。`direct_all_off` 和 `sensory_all_off` 虽能通过 active_ablations 合同校验，在 `direct_plus_sensory` 模式下也没有关闭对应输入。

**影响边界：已有 open-data n=10 双相快速消融批次使用单独的“电导参数置零”资产，绕过了开关缺陷。** 本次核验该历史协议生成的快速电导确实为零，不能把上述 API 缺陷直接当作该批结果无效的依据。

依据：[提前执行的清零](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py:233)、[双相重新赋值](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py:322)、[历史批次绕行](/root/work/DN_SCA_TUS_open_source/scripts/research/run_open_data_dn_tus_paired_matrix.py:103)、复现记录中的 `fast_ablation` 和 `route_ablation_flags`。

处理：统一在最终输入组合处实施消融，并逐一验证所有机制和执行模式的交叉组合。还应明确“阻断 fast membrane conductance”和“阻断驱动下游 AHP 的生物过程”是否是同一种干预，不能只按名称混用。

### F08 P2 机制资产反转电位没有传入实际细胞

`biphasic_ahp.json` 的 AHP 反转电位是 −90 mV；本次从已编译 NEST 模型读取 `E_K_US=-80 mV`。当前 runtime 传递的是电导波形，未把资产中的 reversal 写入神经元。因此资产描述和实际膜电流不一致。例如同样 1 nS、膜电位 −60 mV 时，−90 mV 对应 −30 pA，而 −80 mV 对应 −20 pA。

依据：[机制资产](/root/work/DN_SCA_TUS_open_source/assets/calibration/dn_tus/mechanistic/biphasic_ahp.json:14)、[细胞切换仅修改模型名](/root/work/DN_SCA_TUS_open_source/legacy_runtime/run_batch_tus.py:1015)、[NESTML 电流](/root/work/DN_SCA_TUS_open_source/legacy_runtime/cerebellar_models/nest_models/eglif_cond_alpha_multisyn_ca_dn_tus.nestml:97)、复现记录中的 `reversal_potential_mismatch`。

处理：确定 channel asset 与 mechanism asset 的优先级，显式传递每类细胞 reversal，并像突触参数一样在 NEST 中读回核验。不要通过调电导大小补偿未接入的反转电位。

### F09 P1 部分群体统计会遗漏沉默细胞并改变观测时间窗

`_dn_tus_metrics` 和 `_extended_metrics` 只为三类 DN 提供总群体数；PC、IO 和历史单一 DN_I 使用有 spike 的 sender 数作分母，持续沉默细胞可能被遗漏。通用分析还取首次和末次 spike 作为时间边界，甚至在区间不足 100 ms 时人为延长为 1000 ms；不同群体由此不一定使用相同观测窗口。

工程反例设 IO 共 112 个细胞、仅 1 个细胞在 1000 ms 内有 2 个 spike。正确群体均值为 **0.017857 Hz**，沉默比例 **99.107%**；TUS 指标给出 **2 Hz、0% 沉默**；通用分析给出 **10 Hz**。这是构造的统计反例，不是实验数据，也不是所有历史结果都有如此大的误差。它证明当前实现不能保证 NO→IO 和 PC healthy-cost 的统计口径。

依据：[TUS 群体分母](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/analysis/core.py:90)、[数据依赖的窗口](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/analysis/core.py:229)、复现记录中的 `silent_population_denominator`。

处理：从实际 run scaffold 读取每类完整细胞清单；统一采用事先定义的 burn-in、pre/during/post 和 baseline 窗口。用已有 spikes 重算受影响指标即可，不应先重跑全部网络。

### F10 P1 生理指标生成和验证存在断层

第一，`strict validation` 对 rebound、pause 和 synaptic 文件主要检查存在性。本次复制真实 Normal V2 sham 结果至临时目录，反跳文件只有 `status, not_available`，仍得到 `passed=true` 和 `scientific_gate_pass=true`。这个布尔值目前不能代表完整生理验证通过。

第二，通用分析把首个 spike 当成 pause 起点，前面的 baseline 必然没有 spike。核查该 sham 运行的 pause 表，所有 baseline rate 都为 0；这不是真实 PC pause 触发的传递分析。独立 `pc_timing_protocol` 还以 PC 输入的抽样加 4 ms 直接构造 `dn_times`，没有运行 postsynaptic DN。该方法可检查输入和分析接口，不能验证网络传递。

第三，IO rebound benchmark 硬编码抑制电流施加到 **1500 ms**，却沿用 **1300–1500 ms** 的 early recovery 评分窗，导致所谓反跳窗口仍处在抑制期间。这是可以直接修正的协议时间错误。

依据：[文件存在性验证](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/validation/core.py:90)、[pause 生成](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/analysis/core.py:246)、[合成 DN 时序](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/benchmark/protocols.py:188)、[IO 抑制结束时间](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/benchmark/protocols.py:148)、复现记录中的 `strict_validation_with_missing_physiology` 和 `io_rebound_window`。

处理：区分软件完整性、平均活动范围和细胞/环路生理检查；缺失必需生理结果不能获得总体科学通过。刺激时间与评分窗由同一协议对象产生。pause/rebound 必须使用已知干预时间及真正 postsynaptic 响应。

### F11 P1 直接 DN 因果与感觉替代解释仍未分开

已有 n=10 配对报告中，增强、抑制、双相协议的感觉/直接效应绝对比值约为 **1.312、5.075、3.168**，均未通过 direct-dominant 检查。三个感觉路线在实现中是不同时间过程的 Poisson 输入，最后共同进入 mossy fibers；它们尚不是分别经实验验证的听觉、前庭和躯体感觉环路。

不同种子产生的窄区间只描述固定参数和固定结构下的模拟随机性，不包含亚型参数、疾病映射、声场定位和感觉通路的生物学不确定性。协议写有 `parameter_samples` 或 `leave_one_source_out`，也不能替代实际执行的模型参数敏感性分析；相应结果应独立提供。

依据：[配对机制报告](/root/work/DN_SCA_TUS_open_source/results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_mechanism_ablation_report.md)、[共同 MF 入口](/root/work/DN_SCA_TUS_open_source/legacy_runtime/run_batch_tus.py:1315)、[预注册协议](/root/work/DN_SCA_TUS_open_source/assets/protocols/dn_tus/mechanistic_v3/biphasic_enhancement_then_post_suppression_v3.json)。

处理：在相同实际声学剂量下比较 direct、sensory、combined、sham 和 off-focus；实验控制须分别约束听觉、前庭与体感，并保留各控制的作用范围。参数敏感性、结构竞争及动物级留出验证应与 seed 重复分开报告。

### F12 P1 缺少从 DN 活动到 SCA 功能改善的有效终点

当前 `default_hypothesis_model()` 明确使用未拟合 DN 超声 EMG 数据的占位 GLM，系数由代码给定，输出不反馈网络。EMG 事件增加或幅度变化本身也不等于运动协调改善。现有网络没有被验证的步态误差、协调性、震颤或特定动物行为的映射。

依据：[EMG 默认读出](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/readout/model.py:48)、[模型对象定义](/root/work/DN_SCA_TUS_open_source/MODEL_CARD.md)。

处理：选择与指定 SCA 模型对应的功能终点，以同时记录的 DN 活动和行为约束读出；独立留出动物验证方向和误差。若使用简化控制系统模拟运动，也要把它标为功能假设，不能把自定义评分直接称作疗效。

## 修订顺序和验收依据

| 顺序 | 工作 | 可检查的完成依据 |
|---|---|---|
| 1 | 修复 F06–F10 的剂量、消融、reversal、统计和协议错误 | 每个开关实际关闭对应输入；剂量一致；NEST 读回一致；全体细胞零填充；缺失生理结果拒绝通过；抑制与恢复窗不重叠 |
| 2 | 完成零超声正常细胞和 PC–DN–IO 时序验证 | 独立 f–I、适应、IPSC、AHP、反跳和恢复曲线；实际 DN 响应通过预定范围；PC 定时干预效果区别于共同输入和时间打乱对照 |
| 3 | 定义并验证一个明确 SCA 亚型和病程 | 同一三类 DN 基础网络；病理参数各有依据；未参与拟合的疾病数据支持联合表型 |
| 4 | 接入有来源和一致剂量的声场与竞争机制 | 三维压力、解剖配准、材料、热模型和偏焦检查通过；在同一参数化下比较机制，允许方向预测失败 |
| 5 | 运行四状态及必要消融并验证功能读出 | 配对 seed 和固定病理；报告多指标恢复、healthy-cost、参数不确定性、感觉替代解释及独立功能验证 |

第 1 步应优先复用现有原始 spikes 重算分析，并定向重跑受实现错误影响的条件。无需重复所有历史实验。数据缺失的模块可以保留为有范围的竞争假设，不能用调参到预期方向替代验证。

## 可保留的已有工作

项目对 hypothesis、candidate 与 formal evidence 的区分已有明确实现；当前正式晋级仍为 blocked，不能把此审计理解为项目已经把仿真误报为治疗成功。三类 DN 分离、运行参数读回、声场和数据 hash、配对种子、真实证据缺失时阻断、PC 源切断对照，都值得保留。问题在于这些工程和局部科学检查尚未形成足以支撑治疗目标的整体模型。

## 复核文件

现有测试共收集 529 项。首轮在 300 秒限时内记录 462 个通过标记；续跑尚未完成的测试，在 240 秒限时内又明确通过 46 项，合计 508 项，未观察到断言失败。余下 21 项为 WHS 图谱配准、坐标投影和组织学审计相关测试，未完成，不计为通过，也不计为断言失败。因此本次不声称全量测试通过。上述新增实现问题来自单独的审计探针，原有测试没有将它们检出。

- [可复跑的审计探针](/root/work/DN_SCA_TUS_open_source/research/modeling_audit_20261011/verify_modeling_findings.py)：验证协议后比较电导波形，构造统计反例，在临时副本上运行严格验证，并读取实际编译模型默认值。
- [探针输出和源码 hash](/root/work/DN_SCA_TUS_open_source/research/modeling_audit_20261011/probe_results.json)：10 组观察，23 个保护文件前后 hash 一致。
- [测试执行说明](/root/work/DN_SCA_TUS_open_source/research/modeling_audit_20261011/validation_summary.json)：记录测试分段执行、通过数及限制。

复跑探针：

```bash
cd /root/work/DN_SCA_TUS_open_source
source scripts/activate_arm64_env.sh
python research/modeling_audit_20261011/verify_modeling_findings.py \
  --output /tmp/dn_sca_model_audit_probes.json
```

本次没有重新仿真整套治疗矩阵、运行第三方多室模型或新增动物实验；已有实验与仿真数值分别指向原始项目内文件。构造反例仅用于验证实现。正式机制识别和治疗结论仍需上文列出的独立证据。
