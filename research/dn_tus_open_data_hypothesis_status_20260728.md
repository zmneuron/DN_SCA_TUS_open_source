# DN-TUS开放数据约束机制模型实施状态

日期：2026-07-28

## 已完成

- 下载并逐文件校验 DANDI 000173、000955、001200、000945、001199，以及 GEO GSE184385。
- 从 DANDI 000946 的65 GB完整库中按预注册选择规则下载12个最小NWB用于标签结构审计，未盲目下载全库。
- 当前本地开放数据共500个文件、1,134,922,903字节，原始文件只读保存。
- 下载器支持官方S3地址、API摘要缓存、稳定`.part`断点续传、并发下载、进度清单和官方SHA-256核验。
- DANDI 000945提供10只动物、4868个unit-table行，其中1948个RSU标签和1960个FSU标签。
- DANDI 001199提供13只动物、3709个unit-table行，但标签主要是`0.0`、S1或POm，未被强制解释为细胞亚型。
- 生成6636个unit-level响应记录、239个session×cell-class摘要、5040个PSTH bootstrap记录和158个参数响应组。
- 6个极端刺激锁定单元、2个session被自动QC阻塞，不进入响应面拟合。
- 建立`dn_nontus_prior_registry_v1`、开放数据证据转移矩阵和四机制选择报告。
- 注册并成功dry-run `research.open_data_dn_tus_hypothesis_v1`，开放数据约束文件均进入运行provenance哈希。
- 修复mechanistic benchmark只支持schema v2的问题；当前v2和v3均可执行预检。
- enhancement、suppression、biphasic三套协议的mechanism-ablation与sensory-decomposition共6个预检契约全部通过。
- 三套协议均使用最终constraint profile完成dry-run，6个开放数据约束文件全部进入每次运行的input provenance。
- 500个开放数据文件、1,134,922,903字节完成本地SHA-256复验。
- 完整测试结果：218 passed，0 failed；12条警告均为既有matplotlib/pyparsing弃用警告。

## 四机制当前状态

- direct fast excitation：保留为跨脑区敏感性假设；Piezo1/Piezo2/TRPC6表达先验稀疏。
- K/AHP adaptation：作为双相机制的领先假设保留；Kcnn2和Kcnk10表达先验较强，但无DN超声阻断数据。
- slow tonic GABA：作为抑制竞争机制保留；Gabra1/Gabra2表达先验较强，但不能证明tonic或胶质依赖。
- sensory-mediated modulation：作为强制竞争解释保留；direct-DN因果声明继续禁止。

## 仍然阻塞

- DN_E、DN_I_local、DN_I_NO直接超声Tier-A计数均为0。
- DANDI 000173的true/sham映射仍无法从公开NWB中可靠恢复。
- DANDI 000955没有每单元optotag映射；DANDI 001200的`celltype_label`实际是脑区标签。
- 无DN-focus、sensory-only、off-focus配对矩阵，无DN机制阻断实验。
- strict readiness按预期失败；formal candidate、DN54-DN59和临床声明均继续阻塞。

## n=10 配对机制矩阵，2026-07-28

- 已完成 `3协议 × 9条件 × 10相同seed = 270` 次非 dry-run NEST 仿真；270个HDF5均可正常打开且包含recorders。
- enhancement 的 DN_E during 配对效应为正，95% bootstrap CI完全高于0。
- suppression 的 DN_E during 配对效应为负，95% bootstrap CI完全低于0。
- biphasic 的 DN_E during 配对效应为正、post配对效应为负，两者95% bootstrap CI均排除0。
- fast excitation、tonic GABA、biphasic fast和K/AHP四个目标消融均使对应目标效应下降至少50%。
- sensory-only/direct-only绝对效应比：enhancement `1.312`、suppression `5.075`、biphasic `3.168`。
- 因三套协议均为sensory-only强于direct-only，当前模型不得晋级“DN直接机制”；结果必须解释为开放数据约束下的机制假设与强感觉通路竞争。
- 正式候选仍为`blocked`；本次计算一致性不能替代DN直接记录、真实声场、off-focus、机制阻断或SCA动物疗效。

## 关键产物

- `research/open_data_v3/derived/open_tfus_psth_and_bootstrap.csv`
- `research/open_data_v3/derived/open_tfus_parameter_response_surface.json`
- `research/open_data_v3/audits/open_tfus_artifact_audit.md`
- `research/open_data_v3/derived/dn_nontus_prior_registry.json`
- `research/open_data_v3/audits/open_data_mechanism_selection.json`
- `research/open_data_v3/audits/open_data_dn_tus_readiness.json`
- `assets/calibration/dn_tus/open_data_hypothesis_v1/constraint_profile.json`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_n10_paired_run_manifest.json`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_n10_mechanism_effects.csv`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_mechanism_ablation_report.md`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_leave_one_animal_out.csv`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/dimensionless_dn_transfer_prior.json`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/sensory_confound_prior.json`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json`

## direct–sensory开放数据分离，2026-07-29

- 新增Zenodo `10.5281/zenodo.14004997` 的TRPC6分子阻断原始数据；TRPC6-KO相对WT的超声响应衰减约91%，支持非DN细胞中的直接机械敏感机制。
- 新增Radboud `10.34973/jh6z-yh31` 三个实验的逐试次/聚合表，共生成510个受试者×条件记录；masking与声学对照作为auditory路径证据，不允许转移到DN亚型参数。
- 新增Harvard Dataverse `10.7910/DVN/380AEI` 的S1/VPL FEP和独立AEP模板；受试者×ROI层面中位auditory投影约1.65%，非auditory残差约98.35%。
- 该残差仅说明人类S1/VPL信号不能由所用auditory模板充分解释，不证明DN直接机制，也不能排除外周体感、前庭、骨传导或其他网络路径。
- peripheral somatosensory-only、DN-focus/off-focus和DN三亚型直接记录仍缺失，因此`direct_dn_optimization_allowed=false`。
- 新产物：`research/open_data_v4_disambiguation/derived/direct_sensory_disambiguation_gate.json`。

## 真实机制目标与五源全网扫描，2026-07-30

- 冻结长期目标：`research/dn_tus_real_mechanism_goal_20260730.json`；代理数据只能用于机制竞争与趋势，不得拟合DN三亚型绝对超声幅度。
- 新增OpenAlex、DataCite、Zenodo、DANDI和Dryad五源扫描，共去重267条记录；本轮API失败为0。
- 自动元数据筛出16条高优先候选；逐条人工处置后，3条为明显假阳性，其余均为非DN听觉/体感混杂、跨脑区响应、声学方法或背景资料。
- 经文件级核验的直接DN超声数据集计数仍为0；`direct_dn_optimization_allowed=false`。
- 新增真实DCN非超声数据集Zenodo `10.5281/zenodo.4976718`：4只大鼠、4个DCN cell session。同步等级升高时，early和late DN firing变化总体为负，next-spike latency总体增加。
- 该DCN数据只能约束Purkinje同步输入下的暂停、抑制和恢复趋势，不能证明超声直接作用或拟合超声电导。

## 机制趋势与可辨识性结论，2026-07-30

- `direct_fast_excitation`：TRPC6非DN阻断和跨脑区超声仅支持敏感性分析；DN Trpc6表达稀疏，机制未识别。
- `potassium_ahp_adaptation`：DN通道表达、真实DCN暂停/延迟趋势及模拟消融方向相容；但与Purkinje同步介导暂停不可区分。
- `slow_tonic_gaba`：DN GABA受体表达、抑制趋势及模拟消融方向相容；但与PC输入和感觉网络抑制不可区分。
- `purkinje_synchrony_mediated_dn_inhibition`：由真实DCN数据支持为必须加入的竞争网络路径；数据中无超声，不能建立TUS因果关系。
- `sensory_mediated_modulation`：必须保留；三套协议的模拟均为sensory-only强于direct-only。
- 当前被真实数据识别的机制数为0；模型正式标签保持为`open-data-constrained, mechanism-competing, hypothesis-only DN-TUS model`。
- 未重新优化任何DN绝对参数，未创建`mainline.normal_v2_dn_tus_candidate`。

## 当前最小解混实验缺口

- 同动物、同协议的DN-focus direct、auditory-matched、somatosensory-matched、PC-shifted off-focus和DN-lateral off-focus矩阵。
- DN_E、DN_I_local和DN_I_NO身份分辨记录。
- 至少一种机制特异阻断或细胞选择性扰动。
- 在这些数据出现前，只允许继续机制竞争、消融、方向、趋势和可辨识性验证。

## 2026-07-30新增产物

- `research/open_data_v5_goal/derived/web_evidence_inventory.json`
- `research/open_data_v5_goal/derived/web_evidence_manual_audit.csv`
- `research/open_data_v5_goal/derived/dcn_synchrony_trend_constraint.json`
- `research/open_data_v5_goal/derived/dn_tus_mechanism_identifiability.json`
- `research/open_data_v5_goal/derived/dn_tus_mechanism_identifiability_matrix.csv`
- `results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json`

## LCN–auditory同动物网络解混证据，2026-07-30

- 新增Research Square预印本 `10.21203/rs.3.rs-8129088/v1`，发布日期为2025-12-16，页面更新时间为2026-04-06，稿件许可为CC BY 4.0。
- 合法下载并SHA-256锁定稿件PDF、DOCX和补充图；原始EEG未公开，数据声明为向通讯作者合理请求获取。
- 实验为大鼠同动物baseline、uncoupled sham、LCN tFUS和AUD tFUS随机交叉设计；LCN/sham为6只、AUD为5只。
- 参数：350 kHz、50% duty、1 kHz PRF、0.5 ms pulse、300 ms train、3 s间隔、Isppa 2.54 W/cm²。
- LCN刺激产生对侧M1早期ERP与gamma侧化，同时LCN和AUD刺激均激活听觉皮层；AUD刺激未产生M1侧化。
- 该结果排斥“纯听觉足以解释全部结果”和“纯局部靶区足以解释全部结果”两种极端模型，方向上支持target-bias与sensory-drive汇合模型。
- 由于没有DN记录、耳蜗阻断、体感匹配、剂量匹配off-focus或公开逐试次EEG，仍不能量化direct比例，也不能用于DN亚型参数拟合。

## 小脑皮层直接细胞响应证据，2026-07-30

- 新增Brain Stimulation论文 `10.1016/j.brs.2023.05.012`，PubMed `37245844`，许可CC BY-NC-ND 4.0。
- 公开元数据确认awake小鼠两光子记录GrC与PC；0.1 W/cm²靶向超声引起快速、持续钙活动，off-target未见显著变化，并报告强度/时长剂量依赖。
- DataCite、Dryad和DANDI按DOI、标题和作者精确检索均未发现匹配原始数据集；期刊全文API需要凭证，未绕过访问控制。
- 该研究强化PC/GrC直接响应和PC介导DN抑制的上游竞争解释，但没有DN_E、DN_I_local或DN_I_NO记录，严禁参数转移。

## 数据可得性门控，2026-07-30

- 当前统一登记6类核心证据源：4类具有公开原始数据，2类只有公开聚合证据。
- 自动元数据存在1条Tier-A候选，但人工文件级审计后直接DN超声源仍为0。
- `direct_dn_optimization_allowed=false`，`formal_calibration_allowed=false`，readiness继续blocked。
- 下一数据请求优先针对 `10.21203/rs.3.rs-8129088/v1` 的逐试次EEG、动物配对、trigger、声学校准和分析代码；即使获得，也只能验证网络汇合趋势，不能替代DN细胞记录。

## 新增产物，2026-07-30

- `research/open_data_v6_lcn_convergent/derived/lcn_auditory_convergent_evidence.json`
- `research/open_data_v6_lcn_convergent/metadata/download_manifest.json`
- `research/open_data_v7_cerebellar_cortex_direct/derived/cerebellar_cortex_direct_evidence.json`
- `research/open_data_v7_cerebellar_cortex_direct/derived/dn_tus_data_availability_gate.json`

## bioRxiv附件核验与数据请求包，2026-07-30

- 同一LCN–AUD研究的bioRxiv DOI为 `10.1101/2025.11.15.688639`；Europe PMC记录显示`hasData=N`、`hasSuppl=N`、`hasPDF=N`，未发现可公开接入的原始数据或附件。
- 已生成可直接发送给作者的数据请求草稿、所需文件清单和请求数据manifest模板。
- 新增manifest验证器：检查文件SHA-256、动物级split泄漏、条件标签、trigger与排除信息，并强制`formal_direct_dn_evidence=false`。
- 即使获得该EEG数据，也只允许验证LCN靶向网络偏置与感觉驱动汇合趋势；没有DN细胞记录时仍不得拟合DN直接机制。

## 真实鼠颅骨水听器声学先验，2026-07-30

- 新增 `10.34133/adi.0122`（PMID `41438632`，PMCID `PMC12721916`）的真实ex vivo大鼠颅骨水听器聚合数据。
- 研究包含2个rat skullcap、1/1.5/2.25 MHz、3/5/7 mm焦点距离和30次pressure raster scan；原始pressure scans声明为upon request，未公开。
- 聚合趋势显示颅骨厚度和频率显著影响压力损失、束宽和毫米级焦点偏移；典型测量不确定性约10%，研究未评估温升。
- 该数据只允许作为rat-skull attenuation、beam broadening和focal-shift不确定性先验；不能声明已获得注册DN三维场，不能计算PC P95/DN P50，不能将1–2.25 MHz定量外推到350或500 kHz，也不能通过热或MI安全门。
- 新产物：`research/open_data_v8_rat_skull_acoustics/derived/rat_skull_acoustic_prior.json`。

## Awake小脑核疾病状态真实数据，2026-07-30

- 新增eLife `10.7554/eLife.91483`（PMID `39072369`，PMCID `PMC11286262`，CC BY 4.0）的公开supplementary source data。
- Figure 1具有稳定MouseID，因此先按动物内细胞中位数聚合，推断单位为动物：Control 33 cells/9 animals，Ataxia 24 cells/5 animals。
- Ataxia相对Control的平均rate未可靠分离，但CV2降低、skewness降低和rhythmicity index升高支持regularized/rhythmic nondegenerative ataxia签名。
- Figure 2的SCA1数据缺少MouseID，只允许细胞级描述；其ISI>25 ms比例明显更高，支持pause-prone neurodegenerative SCA1趋势，禁止动物级CI或效应量声明。
- 因此至少需要分开建立regularized/rhythmic ataxia与pause-prone SCA1状态，禁止将所有SCA统一解释为DN hyperactivity，疗效评价必须包含rate、CV2、skewness、pause和rhythmicity多维距离。
- 新产物：`research/open_data_v9_ataxia_cn_signatures/derived/ataxia_cn_state_constraints.json`。

## 历史SCA scaffold只读一致性审计，2026-07-30

- 使用相同5个seed运行冻结的`mainline.normal`与`mainline.sca`，未改变机制参数或网络权重。
- 历史SCA模型的DN_E趋势为rate升高、CV2略降低、skewness降低、长ISI比例降低，分类为`closer_to_nondegenerative_regularized_ataxia_signature`。
- 该模型与pause-prone SCA1方向明显不符；`formal_sca_model_use_allowed=false`，`sca_tus_efficacy_testing_allowed=false`。
- 必须先建立并冻结分开的疾病状态假设，才能开展状态依赖TUS趋势验证；当前没有疾病动物TUS配对疗效数据。
- 新产物：`results/sca_state_audit_v1/sca_state_open_data_audit.json`。

## 统一门控更新，2026-07-30

- 当前统一登记8类核心证据源：5类具有公开原始数据，3类仅有公开聚合证据或原始数据需请求。
- 全网人工清单增至271条；自动元数据仍有1条Tier-A候选，但人工文件级审计后直接DN超声数据集计数仍为0。
- `formal_candidate_ready=false`、`direct_dn_optimization_allowed=false`、`formal_calibration_allowed=false`、`sca_tus_efficacy_testing_allowed=false`。
- 当前准确标签升级为`open-data-constrained, mechanism-competing, state-stratified, hypothesis-only DN-TUS model`；声学与疾病数据增加约束，但没有识别任何直接DN细胞机制。
- 2026-07-30再次实时刷新OpenAlex、DataCite、Zenodo、DANDI和Dryad五源检索；在可配置8秒单请求超时和单次重试下全部端点成功，新增记录0、API失败0，清单仍为271条。
- 检索器现支持`--http-timeout`和`--http-retries`，并在刷新时保留既有人工审计记录；远端端点变慢时记录失败而不是丢弃已核验资产。

## 双疾病状态预注册趋势验证，2026-07-30

- 新建`research.sca_state_regularized_ataxia_v1`和`research.sca_state_pause_prone_sca1_v1`两个`hypothesis_only`模型；没有修改`mainline.normal`、`mainline.sca`或任何DN-TUS协议。
- 参数选择在运行前锁定：regularized/rhythmic状态复用冻结历史SCA scaffold与PC→DN_E权重；pause-prone状态只测试正常scaffold加同一历史病理强度的单一竞争假设。
- 明确禁止adaptive parameter search、结果导向重调、阈值降低和事后更换疾病标签；失败映射必须直接拒绝。
- 使用同一组5个seed运行normal和两个状态模型，以seed为配对统计单位，分析DN_E在200–1500 ms内的rate、CV2、skewness和ISI>25 ms比例。
- regularized/rhythmic映射通过预注册方向：CV2、skewness和长ISI比例相对normal均下降，因此仅保留为nondegenerative ataxia趋势假设。
- pause-prone SCA1竞争映射通过预注册方向：长ISI比例配对中位数增加6.25个百分点，CV2增加约0.025，因此仅保留为pause-prone趋势假设。
- Figure 2仍缺MouseID，不能从这些结果拟合SCA1动物级效应量；两个模型均保持`formal_sca_model_use_allowed=false`、`sca_tus_efficacy_testing_allowed=false`和`dn_tus_parameter_optimization_allowed=false`。
- 新产物：`research/open_data_v10_sca_state_hypotheses/derived/sca_state_hypothesis_contract.json`和`results/sca_state_hypothesis_v1/state_hypothesis_audit.json`。

## SCA状态到三亚型DN-TUS桥接门，2026-07-30

- 对两个疾病状态模型与`research.open_data_dn_tus_hypothesis_v1`进行了配置、细胞类型、连接、参数命名空间和协议资产兼容性审计。
- 两个疾病状态模型仍使用单一`dn_inhibitory_gabaergic`；DN-TUS协议要求独立的`dn_inhibitory_local`和`dn_inhibitory_nucleo_olivary`，并为两者加载不同直接响应资产。
- 旧DN_I无法在没有细胞身份证据的情况下拆分为DN_I_local和DN_I_NO；禁止把同一旧参数复制两次后宣称桥接成功。
- 当前六项桥接门全部失败：三亚型细胞合同、亚型参数合同、协议资产兼容、两类疾病的零超声等价、状态依赖机制矩阵和状态依赖疗效测试均为false。
- 因此尚未运行疾病状态下的enhancement、suppression或biphasic协议；这不是软件遗漏，而是防止跨scaffold结果导向转移的强制停止规则。
- 下一步必须建立两个normal V2来源的三亚型疾病scaffold，分别定义DN_E、DN_I_local和DN_I_NO病理扰动，并先通过零超声配对状态指标与NO→IO反馈验证。
- 即使桥接通过，也只允许运行非优化、hypothesis-only的机制方向矩阵，不能称为SCA疗效、直接DN因果或candidate readiness。
- CLI：`dnsca research audit-sca-tus-bridge --output-dir <dir>`。
- 新产物：`research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_gate.json`和`sca_dn_tus_state_bridge_requirements.md`。

## DN抑制亚型开放数据门控，2026-07-30

- 接入Kebschull等人的小鼠小脑核单核转录组证据（Science，DOI `10.1126/science.abd5059`；GEO `GSE160471`）：4605个高质量神经元，五种nucleus-invariant抑制细胞类型归为三类。
- `i1`为`Gad1+ Slc6a5−`，原文仅表述为“likely”对应下橄榄核投射抑制神经元，因此只登记为正常`DN_I_NO`候选身份先验，不视为逐细胞投射验证。
- `i2.1`和`i3`为`Slc6a5+` glycinergic；现有数据不能把i2/i3唯一合并或映射为`DN_I_local`，禁止自动拆分旧`DN_I`参数。
- 官方`GSM4873765_mouse_data.RData.gz`大小为538,095,480 bytes，但本地下载因网络流中断未完成；残缺文件未保留，因此没有进行或宣称cell-level拟合。
- SCA1数据集`GSE215336`的报告对象是全小脑Purkinje cells和glia；“cerebellar nuclei were isolated”在此指分离细胞核，不是解剖学deep cerebellar nuclei，故拒绝其作为DN抑制亚型疾病证据。
- 当前仍缺`DN_I_NO`与`DN_I_local`的疾病状态参数、直接超声响应和联合PC/DN约束；`normal_v2_sca_bridge_build_allowed=false`、`state_dependent_tus_mechanism_matrix_allowed=false`、`direct_dn_tus_calibration_allowed=false`。
- 新产物：`research/open_data_v11_dn_inhibitory_subtypes/derived/dn_inhibitory_subtype_evidence.json`和`metadata/download_attempt_audit.json`。

## SCA深核亚型与PC–DN联合数据检索，2026-07-31

- 按`nature-academic-search`的multi-source流程，对OpenAlex、PubMed和NCBI GEO执行四组互补检索，覆盖SCA深部小脑核、nucleo-olivary亚型、抑制细胞电生理和PC–DN联合记录；所有查询响应均保存并哈希。
- 未验证到带稳定动物身份、可区分`DN_I_NO`与`DN_I_local`的SCA深核开放数据，也未验证到疾病动物中的PC–DN联合原始记录；两项计数均为0。
- 下载并校验CC0数据集`10.5061/dryad.61pt552`的全部四个session与README；五个文件的大小和MD5均与Zenodo记录完全一致。
- 该数据集包含正常麻醉大鼠的PC阵列complex spikes与同步DCN spikes。按原文定义的0–5 ms连接窗口复算24个PC–DCN对，18/24呈短潜伏期负向变化，四个session的配对中位方向均为负。
- 上述复算仅支持正常PC→DCN抑制通路的符号和毫秒时间尺度；它不是超声数据、不是疾病数据、没有DN抑制亚型身份，因此不允许拟合超声幅度、疾病参数或SCA疗效。
- `GSE246183`全部审计样本均明确标记为`Cerebellar cortex`，故拒绝其作为解剖学deep cerebellar nuclei亚型疾病数据。
- tottering、Purkinje-BK缺失和GAD67-GFP/Kv1研究分别保留为疾病网络方向、时序优于平均rate及正常抑制兴奋性竞争机制；未定位到可供正式参数拟合的逐trial/逐cell开放表。
- 当前统一门控仍为`normal_v2_sca_bridge_build_allowed=false`、`state_dependent_tus_mechanism_matrix_allowed=false`、`direct_dn_tus_optimization_allowed=false`、`formal_candidate_promotion_allowed=false`。
- CLI：`dnsca research audit-sca-dn-subtype-gap --output-dir <dir>`。
- 新产物：`research/open_data_v12_sca_dn_subtypes/derived/sca_dn_subtype_gap_evidence.json`、`pc_dcn_short_latency_pair_metrics.csv`和`pc_dcn_short_latency_session_metrics.csv`。

## 冻结PC→DN毫秒级实现探针，2026-07-31

- 在结果生成前冻结`research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_contract.json`，固定normal V2权重、2 ms延迟、100个PC、50 Hz、25%同步、10 ms同步窗、10个配对seed和2–5 ms主要响应窗。
- 探针使用真实`eglif_cond_alpha_multisyn_ca` DN_E模型和冻结的`tsodyks2_synapse`参数；`spike_generator`通过`parrot_neuron`模拟神经元spike源，以满足NEST对短时程突触源类型的接口要求。
- 所有同步/异步条件的总输入spike数完全匹配；没有进行参数搜索、结果导向重调、权重修改、延迟修改或窗口替换。
- 主要事件锁定门失败：10个seed中负向seed为0，中位同步减异步2–5 ms响应为0 Hz，bootstrap 95% CI为[0, 1.495] Hz。
- 事后描述显示同步输入在10/10 seed中降低整体DN_E平均率，中位差约-0.333 Hz，但该粗粒度rate方向不能替代或挽救预注册的毫秒级失败。
- 当前结论为：静态PC→DN_E权重符号和延迟与来源相容，但冻结的隔离DN_E实现尚未复现真实数据的0–5 ms事件锁定抑制，因此normal PC–DN实现级时序机制仍不可辨识。
- 按停止规则不允许针对该失败调整参数。下一步只能预注册全网络、零超声、连接/微区解析的事件触发分析，并在held-out seed上验证。
- `direct_dn_tus_optimization_allowed=false`、`state_dependent_tus_mechanism_matrix_allowed=false`、`formal_candidate_promotion_allowed=false`继续保持。
- CLI：`dnsca research audit-pc-dcn-timing-probe --output-dir <dir>`。
- 新产物：`results/pc_dcn_timing_probe_v1/pc_dcn_timing_probe_result.json`和`research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_audit.json`。

## 全网络零超声连接事件触发分析，2026-07-31

- 在查看效应前冻结`research/open_data_v14_full_network_timing/derived/full_network_timing_contract.json`，固定all-off条件、真实scaffold连接、每个DN_E的50个连接PC、10 ms同步事件窗、至少13个连接PC事件阈值、2–5 ms主响应窗和−20至−5 ms基线窗；禁止参数、延迟、权重和窗口搜索。
- 直接读取冻结all-off的10个逐spike HDF5重复，并根据`out/0`与`out/281470681743360`两个PC chunk重建11,250条PC→DN_E配对；225个DN_E均为50条入连接，360个PC均被映射，GID与recorder范围完整一致。
- 原始事件信息门通过：每个seed均有约95,400个连接同步事件，225/225个DN_E达到至少3个事件，未发生数据稀疏或映射缺失。
- 无符号事件锁定门通过：2–5 ms相对基线的seed级中位效应约`+0.325 Hz`，bootstrap 95% CI为`[+0.053,+0.420] Hz`，8/10 seed同向。
- 但签名机制门失败：真实正常PC–DCN开放数据的0–5 ms连接定义以负向DCN变化为抑制约束；当前全网络事件触发效应为正，可能反映共同输入或网络状态选择，不能解释为PC→DN_E直接抑制实现通过。
- 因此该结果只登记为“事件锁定网络结构可检测、符号机制不兼容”；不能校准直接DN超声，不能解除v13失败，不能打开SCA状态依赖TUS，不能晋级candidate，也不允许事后反向调参。
- 新产物：`scripts/research/run_full_network_timing_analysis.py`、`scripts/research/audit_full_network_timing.py`、`research/open_data_v14_full_network_timing/derived/full_network_timing_result.json`、`full_network_timing_audit.json`、`seed_metrics.csv`和`target_metrics.csv`。

## PC–DN共同输入与连接拓扑负对照，2026-07-31

- 在v14正向结果已知后、控制结果生成前冻结`research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_contract.json`；该合同只对负对照前瞻性，不追溯声称原始分析预注册。
- 固定使用同一10个all-off重复、同一11,250条连接、13/50 PC事件阈值、10 ms事件窗、2–5 ms响应窗和−20至−5 ms基线，并只保留具有完整基线/响应的20–4995 ms事件。
- 每个seed运行20次独立PC循环时间移位和20次全局PC身份置换；时间移位保持每个PC的spike数与内部时序，身份置换保持所有DN_E入度和全部原始spike train。
- 有效边界下绝对效应不再排除零：bootstrap 95% CI为`[−0.025,+0.329] Hz`，仅2/10 seed为负，因此签名抑制门失败。
- observed减时间移位null为稳定正向，95% CI为`[+0.275,+0.336] Hz`；说明独立时间移位零模型被正向关联拒绝，但方向仍与真实PC→DCN抑制约束相反。
- observed减随机拓扑null的95% CI为`[−0.008,+0.025] Hz`，真实连接与degree-matched PC身份置换不可区分；该关联不能识别连接特异的PC→DN_E抑制，更符合广泛网络状态或共同驱动选择。
- `direct_dn_optimization_allowed=false`、`state_dependent_tus_testing_allowed=false`、`formal_candidate_promotion_allowed=false`继续保持，且禁止根据失败结果修改权重、延迟、阈值或窗口。
- 下一步必须是冻结的零超声全网络干预：只关闭PC→DN_E突触传递，保持相同seed及全部其他参数，分别验证事件关联、DN_E rate、burst和rebound的因果变化。

### v15时长错误与v16修正

- 后续核对权威`worker_config.json`发现all-off网络的实际`sim_duration`为4250 ms，而v15合同错误使用5000 ms；循环移位因此加入750 ms人工静默区。v15审计已改为`invalid_control_duration_mismatch`，其零模型差异禁止用于科学推断。
- 在修正结果生成前冻结v16合同，只把持续时间改为权威4250 ms、有效anchor上限改为4245 ms，并使用新的固定随机种子；13/50阈值、10 ms事件窗、2–5 ms响应、−20至−5 ms基线、20次置换和负向门均保持不变。
- v16修正结果：绝对效应95% CI为`[−0.027,+0.333] Hz`；observed减时间移位null为`[−0.009,+0.028] Hz`；observed减拓扑null为`[−0.009,+0.027] Hz`。三个CI均跨零，三个对比均仅2/10 seed为负。
- 权威结论更新为：v14事件相关既不是稳定负向抑制，也不能区别于独立时间移位或degree-matched拓扑置换；正常PC→DN_E签名时序机制仍未识别，共同网络状态混杂未排除。
- 当前权威资产为`research/open_data_v16_pc_dn_common_input_controls_corrected/derived/common_input_control_audit.json`；v15仅作为失败审计历史保留。

## PC→DN_E零超声源通路因果消融，2026-07-31

- 新增research-only模型`research.open_data_pc_dn_source_silenced_v1`，与open-data normal V2使用相同配置、scaffold、参数、all-off协议、4250 ms时长和`26072800`起始seed；唯一`sim_param_overrides`为`w__purkinje_to_dn_excitatory_glutamatergic=0.0`。
- 在执行前冻结v17合同和全部输入哈希；10个source-silenced重复均完成，worker readback确认model、seed、时长、协议和唯一覆盖全部匹配。
- 以动物等价seed为统计单位，关闭PC→DN_E后DN_E细胞中位rate增加`24.51 Hz`，bootstrap 95% CI为`[24.40,24.63] Hz`，10/10 seed为正，冻结的模型级总速率抑制因果门通过。
- 同时DN_E burst fraction增加约`0.440`，95% CI为`[0.438,0.442]`，CV2下降约`0.042`；说明该冻结通路不仅降低平均rate，也限制高频短ISI bursting。
- PC-pause后的绝对DN_E rate与rebound rate随总体rate共同增加约24–25 Hz，但相对各自基线的pause调制和rebound调制CI均跨零；因此毫秒级事件传递和rebound机制仍未识别，不能用总rate因果门替代v13/v16时序失败。
- 该结果只证明当前冻结模型中的PC→DN_E连接具有总速率抑制和burst稳定作用；不是实验Purkinje干预证据，不是直接DN超声证据，不排除听觉/体感，也不支持SCA疗效。
- `direct_dn_optimization_allowed=false`、`state_dependent_tus_testing_allowed=false`和`formal_candidate_promotion_allowed=false`继续保持。
