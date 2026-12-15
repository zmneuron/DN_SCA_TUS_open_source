# 第二轮统计交叉复核　哪些结果可以保留，哪些问题需要重建

2026-12-15 UTC。核对[科学问题修订稿](round2_question.md)、[原始放电复核稿](round2_repro.md)、[文献首稿](2_literature.md)和[文献复核稿](round2_literature.md)，回查冻结合同、实现和已公开或已归档的原表。下列数值均引自既有表或已登记复算。未增设定量检验，未执行新仿真，未查看未解封留出。文内标为「本轮建议」的内容仍需前瞻登记，不改写原判。

**裁决**　可先建立无指定目标训练的支撑恢复测量，保留既有模型作为开发对象。旧版精确落杆的独立验收仍未完成。两种疾病状态各保留为有条件的放电趋势假说。TUS 归档中，感觉支路可以改变总效应的符号，部分直接效应还受旧代码影响。现有结果均不能支持直接 DN 治疗有效。

## 一　行为研究与精确模型验收分别判定

**原合同。** [采用目标第 8–29 行][healthy]要求以鼠为单位，测左前足下次持续承重确认点相对预定杆的有符号误差，同时记录错杆与未承重。目标为起杆加二，独立预测残差为新正位移与假扰之间的鼠内误差差值减去同条件冻结预报。无实际扰动时位移效应缺测，无再承重时毫米误差缺测。参见[任务表第 309–379、582–618、781–806 行][plan]与采用目标第 28 行。半杆距 ±8.25 mm 只给出物理上限，不能当作生物等效界。杆号一致、误差差值不超过 1 mm、时间差不超过 10 ms 用于检查数值细化。当前[冻结结果第 39–77 行][healthresults]记有开发命中 7/12、全程跨钟 0/6、独立同任务 0 鼠 0 步。任务表中的 measurements.csv 选择器尚缺对应批次表，见[首轮核验](4_statistics.md)。新行为研究须与四项验收逐项核对，开发动物不自动取得预测留出资格。

**保留事件分解。** [原始互换表第 2–5 行][swap]里 18042 的正位移与假扰首杆从 36／35 变成 35／36，总命中数看不出互换。[同历史对照表第 11、13、15、17 行][nominal]里细化 18041 同踩 36，原版的实假扰误差相差约 0.109 mm 而承重确认差 −209.375 ms。故分开报告负荷变化、初触、首次持续再承重、完整摆动后的落杆，并保留起杆、目标及实际世界坐标。当前支撑回抓与下一完整步可以发生在同一分派，二者不能互相替代。未训练动物的起杆加二只能作为预先给定的几何参照。

**本轮建议。** 支持[第 0–1 级及双事件表](round2_question.md#L22)，并在揭晓结果前固定以下规则。

1. 先用独立标定锁定可归足的负荷阈值、持续时间、抬足判定、预期仍在支撑的早窗和截止时刻。按扰前相位、速度与负荷分层，满足条件后随机分派正移、负移或假扰。用共同触发时钟评估分派效应。按实际首动对齐的附加机械分析，给假扰使用预先标定的等效延迟，禁止用足反应倒推零点。若提示在触发前随机，另报所有提示分派中的启动和触发概率。
2. 分派效应保留所有合格随机事件，记录未送达及实际位移。可观察的行为按原分派计入，即使未送达。实际位移效应沿用旧合同的缺测规则。不得仅留下送达、失载、完成摆动或再次承重的步。提示后才触发的条件比较不能解释提示对全部分派的总效应。
3. 建议先定义「早窗首次非正常失载后至窗末仍未出现首次合格复载」。原杆与异杆均可结束首次失载，复载后再失载另记，窗末仍无载的状态占比另报。另记正常抬足这一竞争事件，预先规定同帧发生时的归类。联合概率同时受失载频率与时长影响，不能单独解释为恢复速度。若主动抬足与失载无法区分，降为负荷轨迹与动作类别描述。仅在失载步中的复载时间保留为条件统计。
4. 每鼠每方向先估计相对假扰的概率差，再按鼠等权汇总或采用相同目标量的分层模型。对失访、归足不明、视野外未测力和窗口截断保留未知。对每鼠每臂的二元事件，若总数为 n、确认事件为 k、未知为 u，风险范围为 [k/n, (k+u)/n]。两臂分别取相反端点构造差的上下界，另评估抽样不确定性。缺整臂时不可填零。若合理缺测处理会改变判定，保留未决。
5. 两方向若共用假扰，应保留其相关性。事前选一个主要比较或为多个主要比较设置同时区间，禁止事后选符号、时窗、核团或亚组。按独立鼠间变异、鼠内重复相关、最小有意义效应和预计脱落估算所需鼠数。若问题限于第一次意外刺激，首次方向跨鼠随机，每鼠只有一次首暴露，不能用后续同鼠假扰冒充同步首暴露对照。

**可证伪性。** 无扰时，随机目标提示不能在两杆均可达时改变选杆，停止目标控制解释。若足在接触前的轨迹可由被动输运与原步相延续解释，停止主动追踪解释。改选需在原杆仍可达时独立改变目标并匹配无信息提示。仅初触后分离支持补抓。针对支撑恢复可以直接检验投射，无须先证明指定目标。

对每个方向，在同一行为量上估计每鼠「干预下实扰减假扰」减「假操作下实扰减假扰」，直接比较早晚时窗和可比的两核操纵。一个显著、另一个不显著不足以判优。时效、靶点、基本动作和难度控制合格后，区间排除事先定义的有意义贡献，才可降低该通路优先级。一般失能、区间过宽及效应到达过晚均不能作为生物学阴性。[双切后 36／35 仍存在][cuts]只反驳该实现此次换杆必需两处新发送。文献的单小叶干预为 5 鼠与 3 鼠对照，早期摆长有变化，误步 p=0.838 不能证明等效，更不能估计起杆加二的纠偏。前中间核是有依据的竞争假说，不能据异任务时延、不同脑区依次出现的峰值或复合核团失活指定串联中介。见[原文交叉复核](round2_literature.md#L17)。

## 二　SCA 只能保留方向筛查，病例识别与疾病桥接须重建

**历史分类、后续合同与原论文的判断依据不同。** 第一批[分类代码第 115–127 行][firstsca]以 ΔCV2、Δ偏度均负提示规则化，以 Δ长间隔占比为正提示易停顿，允许混合。下文长间隔指 ISI 超过 25 ms。后续[一次性趋势合同第 4–71 行][scacontract]加上另两条限制，引用了已看过的历史分类结果。每个种子先取相应细胞群的中位数，再取五个同种子状态减正常之差的中位数，不能以两个组中位数相减替代。[配对表第 2–9 行][scadeltas]仅支持以下解释。

| 分支 | 后续合同与原判 | 与来源的差别 |
|---|---|---|
| 规则化／节律 | ΔCV2 < 0、Δ旧偏度 < 0、Δ长间隔占比 ≤ 0，均通过。依次为 −0.007345、−0.123056、−15.06484 个百分点。 | [图 1 鼠级表][fig1]是非退行性模型 5 鼠对 9 鼠，差为 −0.207、−0.05359、−4.2231 个百分点。原表长间隔描述性 p=0.797，不能将不增定为动物规律。原表节律指数增加，旧合同未验该指标。更换结构与权重同时发生，不能把改变单归于权重。 |
| 易停顿 | Δ长间隔占比 > 0、ΔCV2 ≥ 0，均通过。依次为 +6.25 个百分点、+0.025156。合同对偏度无要求。 | [图 2 细胞表](../tests/repro2/fig2_by_cell.csv)为早期 Atxn1 与对照，长间隔 +51.65254 个百分点，ΔCV2 **−0.046943**。长间隔同向，CV2 方向相反。原合同把相对正常不降低列为附加假说。原文记载 34 细胞来自 4 鼠、27 细胞来自 5 鼠，表内无逐细胞鼠号，无法估计等权鼠级效应。 |

[原文第（6）式](../tests/repro2/original_equations.xml)为 2(M−F)/(M+F)，M 是逐间隔瞬时率的中位数，F=N/T。旧代码取瞬时率标准化三阶中心矩。两批结果中的「偏度」应保留旧标签说明，另列公式与窗长。[逐种子复算](../tests/repro2/rederived_deltas.csv)和[汇总](../tests/repro2/summary.csv)显示，在相同 1.3 秒旧窗换公式后，规则化的中位差变为 −0.041285，第五对由 +0.120568 变成 −0.055075。易停顿中位差由 +0.040208 变成 +0.009667。两支既有方向筛查均不需追溯改判。改式后的短窗敏感性结果不能宣称复现论文 30 秒记录。[复算稿](round2_repro.md#L17)核得 25 份 H5 仅对应 15 组不同 DN_E 事件，跨批正常与规则化各五对重复，未获得新的独立验证。

**本轮建议。** 锁定病种、年龄、脑区、细胞身份和记录窗后，分开登记长间隔、CV2、论文偏度和节律的目标与可接受误差，先用逐鼠标识验证方向和大小。当前图 2 缺鼠号，不能用细胞重抽样推断鼠级区间。若同病程独立动物在规定精度下排除模型的某一主要预定方向或幅度，拒绝该映射。信息不足时保留未决，不以另一个病种、放电率或换阈值救回。原文清醒小鼠中间核记录与模型 DN_E 的映射需独立论证。[桥接合同第 255–291 行][bridge]尚缺三类 DN 接口、疾病亚型参数、独立 PC–DN 联合约束和零超声等价性。不能将一个抑制群复制两次作为解决方案。

## 三　TUS 直接、感觉与混合效应要分开检验

**原准入标准。** [7 月 24 日预注册第 3–12、36–79 行][tuspre]从 normal_v2_dn_tus_mechanistic_v2 出发。增强须刺激期配对区间全正，抑制须全负且反跳等合格，双相单列为刺激时增、刺激后减。以动物分开发现、验证与独立批次。每亚型至少 10 个细胞、5 只动物、两组直接参数，另需 10 次配对网络运行。这些计数要求未给出实现目标精度所需的动物数。还需要声场选择性和安全、离焦、九种在体条件、计算消融至少 50% 与实验阻断一致，排除反跳、爆发及健康代价。[执行矩阵第 12 行][tusmatrix]要求感觉／直接严格小于 1，预注册文字中的停止条款写「大于」时仍不能将等号记为通过。

**保留三条历史记录，不能合并。**

- [7 月 17 日归档][oldratio]记录感觉 +6.724 Hz、直接 +4.699 Hz，比值 1.431。其时间早于上述预注册。[V2 准备度第 17–30、69–92 行][oldready]所列配对通过仍回指[该早期批次][pairedold]，整体验收被阻断。
- [7 月 28 日矩阵][manifest]使用 open_data_dn_tus_hypothesis_v1。其[原表第 14、20、44、68、74、98、122、128、152 行][tusraw]估计 DN_E 的「刺激期减刺激前」再减同种子全关条件的对应变化。下表三个效应列的单位为 Hz。区间仅反映既定模型内十对种子重抽样。末列为刺激期效应绝对值之比，来自[配套报告][tusreport]所列结果。
- [旧主线 SCA–TUS][modelcard]以 PC 为靶且包含校准过的网络改动，无法分离直接 DN 刺激的效应。

| 预期方向 | 仅直接 | 仅感觉 | 直接加感觉 | 感觉／直接 |
|---|---:|---:|---:|---:|
| 增强 | +6.562 | +8.606 | +15.269 | 1.312 |
| 抑制 | −2.568 | +13.035 | **+10.415** | 5.075 |
| 双相的刺激期 | +4.453 | +14.109 | +18.740 | 3.168 |

三项均未通过感觉小于直接的判据。名义抑制加入感觉项后甚至由负转正。双相刺激后仅直接为 −0.987 Hz，混合为 −0.178 Hz，后者 95% 种子区间 [−0.547, +0.168] 跨零。不能仅凭直接分支确定混合条件下有稳定后抑制，也不能由此断言动物内感觉通路必然主导。

**容易误报的四处。**

1. [实现第 33–43、90–92 行][matrixcode]把 sensory-all-off 映射回 direct_only。九个模拟条件含消融和等价控制，不能顶替原要求的九项在体实验。第 402–415 行逐一留出动物仅给训练集中位数，未给留出预测误差。
2. 同脚本第 286–345 行按运行序号重建种子，合并前聚合同键记录，实际匹配键为协议、序号和群体。日后须以原运行种子、实际输入和唯一性核对配对，不能默认为键相同就已完成验证。此处仅指出实现风险，未进行逐次错配检验。
3. 第 375–385、485–504 行的消融量为 1−消融后效应／仅直接效应。[归档消融报告][tusreport]中双相 1.367 与 1.030 源于消融后反号，见原表第 14、26、32 行。它们不能解释为机制贡献 136.7% 和 103%。应同报原量、消融后量、绝对差、不确定性和近零分母处理。
4. [后续修复清单第 39–40、48–49、58–59 行][affected]把双相与抑制的直接和混合项分别标记为受 E_K_US、E_GABA_tonic 修正影响，须有条件重跑。增强未识别此类注入改变，仍无正式暴露证据。[处置说明第 31–52 行][revision]指出历史声场缺合格源压力参考，且部分输入仍由 expected_direction 选择。历史反号可作为归档反例，不能当作修复后模型的预测。

**本轮建议。** 后续预登记时分别估计直接、感觉、混合及其相互作用，反向效应保留符号，给出同一动物或匹配种子内的联合区间。接近零的直接效应不以不稳定比值判优。若选择性、直接离体反应、感觉与离焦对照或机制阻断任一关键证据失败，停止直接 DN 归因。仅证实混合效应时可单独研究混合路径。功能获益另用健康／疾病 × 真实刺激／假刺激，在各状态内随机处理，分别估计疾病组获益、健康组代价、持续性和两状态差。交互可由健康受损产生，不能单独证明疾病获益。若独立动物的疾病功能改善区间上界低于预定有意义界，或代价明确越界，停止疗效升级。若区间跨界则保留未决。

[旧项目执行索引][status]仍列零超声正常生理 G2 未通过、病种未定。[G2 至 G5 文件第 3–5、156–174、191–209、223–241、256–274 行][stages]是计划，顺序为正常生理、疾病与零超声桥接、直接及混合路径对照、独立功能验证。新健康行为研究可先改善测量和任务定义，不能据此把上述四阶段改成已通过。

[healthy]: /root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/standards/adoption_target.json#L8
[plan]: /root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/docs/task_plan.json#L309
[healthresults]: /root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/tables/validation_summary.json#L39
[swap]: /root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/target_phase/record/effects.csv#L2
[nominal]: /root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/nominal_target/record/matched_sham.csv#L11
[cuts]: /root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/positive_pathway/record/matched_sham.csv#L35
[firstsca]: /root/work/DN_SCA_TUS_open_source/scripts/research/audit_sca_state_against_open_cn_data.py#L115
[scacontract]: /root/work/DN_SCA_TUS_open_source/research/open_data_v10_sca_state_hypotheses/derived/sca_state_hypothesis_contract.json#L4
[scadeltas]: /root/work/DN_SCA_TUS_open_source/results/sca_state_hypothesis_v1/paired_state_deltas.csv#L2
[fig1]: /root/work/DN_SCA_TUS_open_source/research/open_data_v9_ataxia_cn_signatures/derived/ataxia_cn_animal_level_comparison.csv#L2
[bridge]: /root/work/DN_SCA_TUS_open_source/research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_gate.json#L255
[tuspre]: /root/work/DN_SCA_TUS_open_source/research/dn_tus_preregistration_20260724/preregistration.json#L3
[tusmatrix]: /root/work/DN_SCA_TUS_open_source/research/dn_tus_experiment_handoff_20260724/acceptance_gate_matrix.csv#L12
[oldratio]: /root/work/DN_SCA_TUS_open_source/research/dn_tus_mechanistic_validation/sensory_confound_gate.json#L3
[oldready]: /root/work/DN_SCA_TUS_open_source/research/dn_tus_mechanistic_v2_results_20260719/readiness_report.json#L17
[pairedold]: /root/work/DN_SCA_TUS_open_source/research/dn_tus_mechanistic_validation/paired_n10_gate.json
[manifest]: /root/work/DN_SCA_TUS_open_source/results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_n10_paired_run_manifest.json#L3
[tusraw]: /root/work/DN_SCA_TUS_open_source/results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_n10_mechanism_summary.csv#L14
[modelcard]: /root/work/DN_SCA_TUS_open_source/MODEL_CARD.md#L13
[matrixcode]: /root/work/DN_SCA_TUS_open_source/scripts/research/run_open_data_dn_tus_paired_matrix.py#L33
[tusreport]: /root/work/DN_SCA_TUS_open_source/results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_mechanism_ablation_report.md#L9
[affected]: /root/work/DN_SCA_TUS_open_source/research/modeling_revision_execution_v1/affected_runs.csv#L39
[revision]: /root/work/DN_SCA_TUS_open_source/research/modeling_revision_execution_v1/README.md#L31
[status]: /root/work/DN_SCA_TUS_open_source/research/modeling_revision_status.json#L4
[stages]: /root/work/DN_SCA_TUS_open_source/research/modeling_revision_plan_20261011/stage_gates.json#L3
