# DN_SCA_TUS：隔离重构与参数证据化模型方案 v1.0

**定位**：面向 SCA 相关小脑回路功能障碍及齿状核经颅超声刺激的机制导向计算神经科学框架。  
**状态**：设计与验收规范，非已完成重构或生物学验证报告。  
**源项目**：[DN_SCA_TUS_open_source](https://github.com/zmneuron/DN_SCA_TUS_open_source)。迁移前重新核实源分支及完整 commit SHA，以源文件及实测数据为准。

## 1. 科学问题及范围

核心问题：PC 对齿状核的有效抑制减弱时，DN 各主要细胞群的输出动力学如何变化；局部声学刺激经机械敏感离子通道作用于该网络时，何种细胞与通道机制、剂量和疾病背景决定抑制、兴奋或相对正常化的响应？

本研究不模拟全部 SCA 亚型、运动任务或治疗疗效。首期将 SCA 表示为可检验的 PC 抑制减弱假说。暂不包含丘脑、运动皮层、脊髓、肌肉与行为输出。通过实验外部输入表示上游未建模的小脑皮层，避免错误地赋予 MF→PC 直接解剖突触。

最小回路：
- PC：抑制性输入，保留时序；如不能验证完整颗粒细胞－平行纤维网络，使用记录重放或经验证生成器。
- MF：向 DN 的兴奋性传入；如使用代理皮层输入需明确标识。
- DN_E：谷氨酸能投射神经元。
- DN_I_local：局部抑制性操作类群，不能默认 GABA/Gly 混合比例或互连。
- DN_I_NO：GABA 能核－橄榄投射神经元。
- IO：向 PC 的爬行纤维输入以及有证据的 DN 兴奋性侧支；DN_I_NO→IO 抑制性反馈。首期可先固定 IO 输入，验证后激活闭环反馈，不假设所有 DN 抑制性细胞投射 IO。

旧 normal_v2 scaffold 供筛选的六群体规模约为 MF 100、PC 360、Lat_E 225、Lat_I_local 37、Lat_I_NO 112、IO 112，共 946；以重新读取 HDF5 为准。上述是工程规模，非组织学数量/比例结论。关注真实来源数与汇聚度、连接概率、类型特异性；不靠增加边数体现生物真实性。每条连接必须记录来源、靶点、极性、功能以及证据类别，无法确认的局部互连单独列为可选假说。

## 2. 分阶段模型主线与创新

M0：健康单细胞及回路校准。M1：单一 SCA 病理扰动。M2：局部 TUS－机械敏感通道－单细胞转导。M3：同一健康/SCA 回路中耦合 TUS 并检验条件依赖性。各模块独立测试，顺序冻结；不通过修改已经冻结的参数追求后续预期结果。

已有模型基线：
- Steuber et al. ModelDB 136175（https://modeldb.science/136175）：深核多室模型，用于细胞反弹与内在电生理比较。
- Luthman et al. ModelDB 144523（https://modeldb.science/144523）：PC 输入时序及短时可塑性与核神经元整合比较。
- Geminiani et al. ModelDB 262456（https://modeldb.science/262456）：小脑 EGLIF 类模型，可比较点神经元精度与效率。
- Kumar & Ma 2023 DOI:10.1016/j.neunet.2023.01.045：PC GABA 抑制减少的共济失调及 DBS 建模。疾病假说本身不是新颖性。
- Kebschull et al. 2020 DOI:10.1126/science.abd5059：细胞分类/来源数据，而非将转录组直接转换为通道电导。
- Sorum 2021/2024、Yoo 2022：机械敏感通道机制实验，不是 DN 原位通道参数。

候选创新（不是已证实的首创声明）：
1. 将细胞身份、突触抑制病理与声学－机械转导分别校准，并以同一 DN 回路连接；相比任意刺激电流或直接调权重，提供明确机制和独立封闭检验。
2. 通过机械敏感阳离子与 K2P 两条竞争路径，检验不同细胞及 SCA 状态为何产生不同的输出方向、时序、恢复过程。
3. 通过保持输入、拓扑和基线不变的反事实、消融、留出剂量预测及参数不确定性，判断何种现象可识别而非仅拟合成功。
必须以源文献对比与独立验证支持新增科学价值，不以脑区数、代码量、测试数或模型复杂度作为创新。

## 3. 参数证据与单细胞校准

参数必须逐项登记，且不得把模型示例值当作实测值：
|等级|数据|用途|
|---|---|---|
|A|目标脑区、物种、细胞类型、条件的直接记录|优先校准和留出|
|B|相近小脑核、年龄、记录条件或已确认投射身份|条件性先验|
|C|异源表达、其他脑区、膜片及已发表通道模型|机制形状或宽先验|
|D|无直接数据的合成参数或有效耦合|扫描、报告不确定性；禁止声称为生理实测|
|MISSING|必要数据不存在|阻塞相应生物学验收，不阻塞明确标注的工程测试|

参数登记字段：parameter_id, population, mechanism, symbol, value_or_range, unit, evidence_grade, source_doi_or_accession, figure_table, species, region, age, temperature, preparation, cell_identity, recording_protocol, n_cells, n_animals, uncertainty_type, uncertainty, transform_or_fit, status, calibration_split, validity_scope, version。保存数据来源与原单位，不将 SEM 当 SD。若许可不允许复制数据，保留引用和获取脚本。

细胞身份依据：
- Kebschull et al., Science 2020，大鼠/人不能直接套用鼠侧核分类；mouse lateral CN Patch-seq 补图 S14A–J 显示兴奋性 Class A/B 的差异。分子数据：GSE160471（https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE160471），分析代码 https://github.com/justuskebschull/CNcode_final。
- Najac & Raman, J Neurosci 2015 DOI:10.1523/JNEUROSCI.3583-14.2015 比较幼年鼠侧核/中间核的 NO 与大型细胞。NO 与大型细胞的 Rin 约 1.3±0.2 GΩ、119±22 MΩ；Cm 约 6.4±0.3、34±2 pF；cell-attached 自发放电 19±1、47±8 Hz；PC 电诱发 IPSC 衰减约 37±6、2.0±0.2 ms（均为该实验条件下的例证，回查原文与记录条件、样本量后录入，不作为成年鼠 DN 的固定默认值）。不能把整个电诱发 IPSC 的峰值当单突触权重。
- Telgkamp & Raman, J Neurosci 2002 DOI:10.1523/JNEUROSCI.22-19-08447.2002，特定小鼠切片 50 Hz 刺激时 PC→CN IPSC 约降低 60%，并有快、慢恢复分量；不能据此推断所有 DN 细胞的相同 STP 或 SCA 病理改变。

首期采用简化导电型点神经元（可选现有 EGLIF 候选引擎；只有通过校准才作为生产模型），并以独立参考实现核对方程。膜方程使用 pF、mV、nS、ms、pA：C_m dV/dt = -I_intrinsic - Σ g_syn(V-E_syn) - I_TUS + I_ext；外向电流正，g_syn≥0。对于被动 RC 模型，τ_m= C_m/g_L，g_L(nS)=1000/Rin(MΩ)，故三者不能独立瞎调。若主动电流贡献输入电阻，则用对应协议的模拟结果拟合测量量而非强制等同到被动漏。简化阈值模型不声称复现完整动作电位波形。

单细胞验收：Rin/Cm/膜时间响应、自主放电及 ISI、F-I 曲线、持续激励适应、抑制后反弹（阈值、时序及峰值频率）、独立 EPSC/IPSC 时间过程和 STP（多频率、恢复）。按实际物种/年龄/条件/类型建立目标，不能统一使用 10–20 Hz。PC 输入与 MF 输入需设独立参数来源。先校准细胞，再校准突触，最后校准网络。检查移除单条路径、背景输入及不同 PC 时序后网络响应，与实验方向和量级比较。对不可识别的参数固定有据先验或报告后验范围，减少自由度。

## 4. SCA 病理扰动

基线 SCA 假说仅通过 PC→DN 有效抑制电导缩放表示：g_PC_DN^D(t)=α g_PC_DN^H(t)，0≤α≤1。保持相同拓扑、PC 输入重放、突触释放时序及其他细胞参数；α=1 恢复完全相同的健康模型，α=0 去除该通路。建议 α={1,0.75,0.5,0.25,0} 为探索性扫描，不能命名为疾病临床分期。

旧模型同时将 indegree、weight、U 乘 0.2，静态乘积代理只保留 0.8%，不能默认合理。STP 的实际动态依赖刺激历史，不能把上述静态量当真实 IPSC 变化。若有匹配电压钳数据，以同一 Vhold、驱动力、刺激与积分窗口下的 Q_D/Q_H（GABA 电流绝对积分）估计有效抑制保留值及区间；单一比值不能分解连接数、释放概率、突触强度。后续组织病理或突触实验支持时，才分开研究 PC 细胞丢失、轴突末梢退变、PC 放电模式变化。SCA 亚型、年龄、疾病阶段未指定前使用 “SCA-related PC disinhibition hypothesis”，不要泛化为所有 SCA 的高兴奋性或单一疾病事实。

## 5. TUS 模块：从声场到门控再到膜电流

### 5.1 声学输入
显式保存载频、PRF、PW、总刺激窗口、占空比与声压定义；DC=PRF×PW 对无重叠的规则脉冲成立。记录原始声波、自由场或原位区分、传播介质、颅骨传输、空间位置和校准方法。水听器输出 mV 需要频率响应、灵敏度和增益转换为 Pa。对于近似平面正弦波 I_SPPA≈p_amp²/(2ρc)（W/m²），对稳定均匀脉冲列和对应平均窗口 I_SPTA≈DC·I_SPPA，避免重复乘占空比。若使用机械力体积密度，近似 f_ARF≈2α_abs I/c（N/m³），α_abs 表示以 Np/m 记的幅度吸收系数。体力密度不能直接解释为膜张力 N/m；需要力学模型和独立验证，将声学量映射到膜形变或张力。输入来源为场模拟/水听器标定或明确的归一化示意。
无独立力学约束时用 dimensionless 代理 q_i(t)=B(t)(p_amp,i/p_ref)²，B∈{0,1} 是脉冲窗。p_ref 是已固定的参考值；q 不是应变、膜张力或生物学确定的剂量阈值。真实空间声场时按每个神经元坐标映射局部压力，场均匀则报告简化假设。

### 5.2 机械敏感门控
优先研究两条竞争假说：MS-cat（非选择性阳离子通道等效机制，候选 Piezo/TRPC/TRPP）；MS-K（机械敏感 K2P 候选 TRAAK/TREK）。不预设哪种细胞必然表达或占优，不给不同群体直接分配正负号。
x∞(q)=q^n/(K_q^n+q^n)，dx/dt=(x∞(q)-x)/τ_on/off。x 是超声诱发门控增量，0≤x≤1，q=0 的稳态 x=0。τ 的定义须与实验拟合量匹配；若采用总开概率模型，则用 ΔP_o=P_o(σ)-P_o(σ_baseline) 或从固有电导中扣除已包含的静息通道贡献。
I_TUS = gbar_cat·x_cat·(V−E_cat) + gbar_K·x_K·(V−E_K)。
gbar≥0 且单位 nS；E_cat 由多 holding potential 的 I–V 或适合的离子模型确定，0 mV 只能作为假说示例；E_K 按记录介质离子浓度、温度（或实测 I–V）确定。V>E_K 时 K 电流外向。混合阳离子电流不是纯 Ca 电流。

### 5.3 可追溯参数及如何识别
- Sorum et al., PNAS 2021 DOI:10.1073/pnas.2006980118：5 MHz/1.2 W/cm²/10 ms 膜片记录中 TRAAK 开启和关闭的快速动力学约 0.23/0.28 ms；这是特定设置下的异源/膜片机制先验，非目标 DN 参数。
- Sorum et al., Nat Commun 2024 DOI:10.1038/s41467-024-47208-5：K2P 的半激活膜张力约 4.4–6.4 mN/m，显示不同通道的张力依赖性，但不可套用为 q 阈值。
- Qiu et al., iScience 2019 DOI:10.1016/j.isci.2019.10.037；Yoo et al., Nat Commun 2022 DOI:10.1038/s41467-022-28040-1：其他脑区/细胞机制证据，机械敏感阳离子和钙积累/继发放大候选；非 DN 的证据。
- 转录组筛选细胞标记和 Piezo1/2、Kcnk2/4/10、Trpc、Pkd 等候选基因，检查检测率与供体差异；基因表达只能支持候选优先级，不能证明功能电流或从 RNA 定量推 nS。
- 电压钳同一 Vhold 与剂量下，通道隔离后的 ΔI/(Vhold−Erev) 为有效电导；只有接近饱和且可分离该通道才接近最大电导。独立功能通道数量和单通道电导数据可用 gbar=N·γ，但不可把 patch 最大电流直接扩展到全细胞。
- 多个 Vhold 定位反转电位并区分混合电流；多个剂量（必要时包括饱和范围）确定 K_q、n、gbar；on/off 过程校准 τ；通过阻断/遗传或独立实验隔离候选机制。单一放电率不能识别 gbar_cat 和 gbar_K。低剂量时 gbar 与 K_q 可能高度相关；不同时自由拟合 q 缩放与 K_q。
- 没有直接 DN-TUS 数据时，仅使用先验范围，报告条件预测；不生成伪造的 cell-type-specific gbar 数值，不预设 DN-I 必然更敏感。首轮共享门控形状并只扫描可解释的通道有效电导/相对比例（以基线 g_L 归一化、明确为扫描），证据充分时再放开类型差异。
- VGCC 或钙依赖电流仅作为经过验证的次级机制。如引入 Ca 状态，外向正电流约定下 d[Ca]/dt=−I_Ca/(2 F Vol_eff)−([Ca]−[Ca]_0)/τ，需要匹配 SI 单位、离子电流分量、有效体积与缓冲假设；不能把混合阳离子全电流都当作钙流。GABA tonic 路径若保留，必须标明为独立间接假说，不能当直接机械敏感通道。
- 不在神经元 0.1 ms 步长上离散几百 kHz 声学载波；使用周期平均、脉冲边界精确处理和常值 q 区间内门控指数更新。对整个脉冲列以及门控积分检查 dt 0.1、0.05、0.025 ms 收敛；阈值重置事件引入的尖峰差异需独立评估。

### 5.4 模块接口
AcousticField：pressure_amplitude_pa(gid or xyz, t), envelope(t), calibration_metadata。
MechGate：q, x_cat, x_K, update(dt, q)。
ConductanceBackend：g_cat_nS, g_K_nS, E_cat_mV, E_K_mV；引擎按状态 V 算 I，不能把电导预转为固定电流再重复算；记录 I_cat、I_K、V、spikes。
单独验证正负号、反转电位、门控边界、脉冲积分、sham 恒等、停刺激恢复及所有群体零通道的极限。仅允许一个正式仿真执行路径。BSB 用空间/连接构建，NEST 用于网络执行；旧 EGLIF-Ca 与当前 LIF ABI 必须逐项核对，若不能直接挂接原生电导接口，先建立数学参考测试再适配，不部署两套互相矛盾的正式主线。

## 6. 独立对照及预注册的模型验证

四组：Healthy_sham、Healthy_TUS、SCA_sham、SCA_TUS。共用同一拓扑及匹配的输入（seed/重放），健康参数和疾病扰动及转导记录各自冻结。组对照：疾病效应 D_sham−H_sham；治疗条件效应 D_TUS−D_sham；健康条件效应 H_TUS−H_sham；状态依赖 ΔΔR=(D_TUS−D_sham)−(H_TUS−H_sham)。不以“恢复到健康”反推 TUS 电导，或把输出改善等同于行为治愈。

通道与通路消融：两通道均关闭、cat-only、K-only、both；选择性关闭每个 DN 群体的 TUS 入口，保持其余不变；匹配输入重放、PC clamp/replay、局部抑制通路与 NO→IO 反馈关闭；检验哪些通道/路径对结果必要、是否发生状态依赖。区分直接效应与网络间接效应；根据试验条件评估声学、热、听觉混杂，不强加未经验证的全脑模块。

指标：单细胞 Vm/门控/离子电流/反弹与 F-I，突触电导和电荷，群体 FR（包含静默细胞，分母 N·T、预声明窗口）、ISI CV/CV2、暂停/簇发、同步、输出时序及刺激后恢复。独立记录单细胞、群体及动物层次，避免将同一动物的细胞当独立动物。使用按动物分组的训练与留出，按刺激剂量/协议留出。仿真重复种子不能代替动物。

验收：
- 工程级：方程/单位/电流方向/刺激时序、α=1 和 sham 的恒等、模块接口、突触极性、固定 seed 重现性、输出维度、旧 scaffold 拓扑核查、dt 收敛。事先约定例如连续量的归一化误差不超过 2–5% 的工程阈值；尖峰指标按精确事件或预定义统计误差另行判定，不作为生理阈值。
- 单细胞/突触级：独立记录曲线误差相对于实验不确定度，不用仅平均放电率；参考模型只作比较。
- 健康网络级：匹配条件的基线分布及独立输入扰动响应，校验背景驱动占比与结构作用；不能以手动匹配目标 FR 代替验证。
- SCA 级：匹配独立病理数据的 PC 输入/有效抑制和输出变化；数据缺失时仅通过“假说实现”工程验证。
- TUS 级：局部声学标定、多 holding potential/I–V、剂量与时间响应、机制消融及留出剂量；无直接 DN-TUS 数据时只能报告机制推测，标记 biological_calibration_blocked。
- 论文级：与已发表模型的相同协议比较、留出结果、参数可识别性及不确定性，透明展示失败/反例。实验缺失不得借用合成目标填补。

拟合建议：各指标误差以实验不确定度或预注册归一化尺度加权；按先验约束参数，报告拟合/留出结果、参数敏感性/profile/区间。合成 truth-recovery 用来验证识别算法，而非验证生物真实性。禁止把 H_sham 数值作为 D_TUS 拟合靶标。只有定位到明确的失败指标及依据后才能改变冻结参数，并记录新的版本与影响；连续两轮针对同一失败无改善，停止迭代进入数据或假说复查。

## 7. 隔离迁移计划

旧项目审阅发现完整网络目前包含多群体、多通路和阶段性报告；已有正常 scaffold、TUS 原生导电接口及一系列历史实现可供复用。以前的工程测试通过数量不能作为真实 DN 的生理校准证据；旧完整 manifest 可能含未激活的 IO_IO 和用于模拟颗粒细胞路径的 MF_PC 代理。迁移前必须重新确认代码、实际运行入口、版本及许可证。保持旧项目只读。新目录/新本地 Git repo DN_SCA_TUS，与源项目独立；不默认推送或更改公开 GitHub。

候选白名单（仅经审计后的精确文件/函数）：
- assets/scaffolds/dentate_nucleus_normal_v2.hdf5、models/mainline/normal_v2.yaml：作为拓扑来源及可回归参考，不能直接视为验证后的参数集。
- legacy_runtime：择取可运行 BSB/NEST 构建及必要的单细胞机制，不整目录复制。
- full_network/manifest_v2.json：作为连接和身份参考，重新生成六群体清单，并将边的生物学类别、是否代理/启用明示。
- full_network/synaptic_timing.py、synaptic_replay.py、clamp_quality.py、projection_identity.py、cohort.py：按实际依赖筛选。
- full_network/mechanistic_backend_adapter.py、mechanistic_orchestrator.py、tus_route_catalog.py、calibration_contract.py、population_field_map.py：审查是否是真正生效的路径及 ABI，择取成熟组件。
- acoustics/、acoustics3d/：仅保留单位正确、校准有来源的声学接口和必要求解/数据读取功能。
所有路径是此前仓库检查的候选，不保证最新版仍存在；迁移前用 Git 文件树及调用关系检查。每项记录源 commit、路径、文件 SHA256、许可证、改动及测试结果。

不进入新主线：丘脑/运动皮层/脊髓/运动输出；多余历史优化周期、候选分支、阶段报告；虚构的疾病分期；以兴奋/抑制符号直接分配刺激电流的 legacy overlay；以固定平均 FR 或恢复健康值调 TUS；以参数叠加、任意增益或动态重写背景刺激替代机制；未校准/未使用的路径；重复运行入口。

建议结构：
```
DN_SCA_TUS/
  README.md
  pyproject.toml
  environment.yml
  configs/
    healthy.yaml
    sca.yaml
    tus.yaml
    experiments.yaml
  assets/scaffolds/
  data/
    raw/                 # 有许可的真实数据或其获取清单
    processed/
    README.md
  evidence/
    parameters.csv
    cell_identity.csv
    projections.csv
    data_manifest.yaml
    migration_manifest.csv
  src/dn_sca_tus/
    cells/
    circuit/
    synapses/
    disease/
    acoustics/
    tus/
    backend/
    experiments/
    analysis/
  tests/
    unit/
    integration/
    regression/
  validation/
    protocols/
    reference/
    acceptance.yaml
  results/               # 只保留正式配置/版本对应输出
  docs/
    model_specification.md
    assumptions_and_limits.md
    validation_report.md
```

统一运行入口建议为 python -m dn_sca_tus run --config ...，接受明确的 condition、seed、experiment、output；先以现有 NEST 3.8/BSB 6.0.4 环境兼容性为目标（实际版本锁定及依赖核查后执行）。所有结果需写配置快照、Git commit、随机种子、数据版本、单位、模型状态和缺失的证据。禁止在运行过程中根据预期结果重新调整参数。

## 8. 工作顺序、停止条件与里程碑

P0 隔离：确认路径/许可证，建立空项目，写清单，迁移最小组件；验证旧项目未被修改。
P1 单细胞：证据表、身份、数学方程、单细胞参考、独立电生理协议；缺实测数据就明确缺失，冻结已验证部分。
P2 健康回路：生成小规模 scaffold，测试连接极性、汇聚、短时可塑性、输入扰动及稳定基线；冻结健康模型。
P3 SCA：α 扫描及反事实；只改变预先指定的 PC→DN 通路，不调 TUS。
P4 TUS 转导：声学与门控单位测试、单细胞 current-clamp / voltage-clamp 模拟及文献先验、剂量识别分析；冻结机制模型。
P5 整体：四组对照、通道和群体消融、状态依赖、独立剂量及输入验证，报告区间。
P6 总结：输出严格区分已验证、工程通过、假说待验证和缺数据阻塞。未通过生物学门槛不得写“模型已验证”或“治疗有效”。

当各阶段满足自身预定工程与生物验收或确认数据阻塞，即停止该阶段的无目的优化。每次修改必须列明：科学问题、被修复的失败、改动参数、来源、结果、影响及可复现配置。缺数据不通过扩大网络和增加自由参数掩盖。

## 9. 论文与实验建议

暂定题目：Cell-type-dependent mechanosensitive modulation of a disinhibited cerebellar dentate circuit: a computational framework for spinocerebellar ataxia-related dysfunction.
优先图组：模型及病理/TUS 机制；健康细胞与突触校准；仅改变 PC 抑制的响应；声学到单细胞门控与通道竞争；健康/SCA 四组及消融；留出预测及不确定性。
最有价值的新增实验数据：明确物种、SCA 亚型及阶段；PC→DN 分类型电压钳（同 holding 与刺激协议）；DN 细胞身份标记及 TUS on/off 的多剂量、多 holding 电流/放电记录；局部声压标定与必要的通道干预验证。无上述资料时论文必须诚实定位为机制假说与条件预测，而不声称临床/真实 DN 的定量干预效果。

## 10. 参考资料

1. Kebschull et al. Science (2020). https://doi.org/10.1126/science.abd5059
2. Najac & Raman. J Neurosci (2015). https://doi.org/10.1523/JNEUROSCI.3583-14.2015
3. Telgkamp & Raman. J Neurosci (2002). https://doi.org/10.1523/JNEUROSCI.22-19-08447.2002
4. Kumar & Ma. Neural Networks (2023). https://doi.org/10.1016/j.neunet.2023.01.045
5. Sorum et al. PNAS (2021). https://doi.org/10.1073/pnas.2006980118
6. Sorum et al. Nat Commun (2024). https://doi.org/10.1038/s41467-024-47208-5
7. Qiu et al. iScience (2019). https://doi.org/10.1016/j.isci.2019.10.037
8. Yoo et al. Nat Commun (2022). https://doi.org/10.1038/s41467-022-28040-1
9. Shakkottai et al. J Clin Invest (2004). https://doi.org/10.1172/JCI20216
10. Mayoral-Palarz et al. Dis Model Mech (2022). https://doi.org/10.1242/dmm.049514 （用于 SCA 亚型差异，具体条件核实后录入参数账本）

**当前限制**：本方案来自已有仓库结构审阅与文献分析，未修改仓库、未复制和运行代码、未验证所列精确路径的最新版本、未得到真实 DN-TUS 目标细胞数据或动物级 SCA 约束。参数等级、模块边界、最小网络规模与工程容差为建议设计，不是实验结果。新项目实施需先核实原始代码与实验数据。
