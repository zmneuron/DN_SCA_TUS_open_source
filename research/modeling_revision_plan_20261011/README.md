# DN–SCA–TUS 建模修改与验证计划

日期：2026-10-11，Asia/Taipei。状态：**计划，尚未执行修复或新仿真**。

目标是建立可检查的链条：正常 PC–DN–IO 生理 → 指定 SCA 状态 → 有来源的 DN 超声暴露 → 神经活动变化 → 疾病相关功能变化。按用户指定的五个阶段推进。每个阶段区分“工作已完成”和“候选模型通过”：阴性结果、机制不支持或证据不足都可以是本阶段的正式结论，不以不断调参获得改善作为退出条件。

用户已明确：**SCA 亚型、物种／品系和病程尚未确定，在第三阶段定型。** SCA1 是仓库内已有资料较多的候选，不作为已经选定的研究对象。当前计划不预设基因型、周龄、病程或临床剂量。

本计划依据[本次模型审计](/root/work/DN_SCA_TUS_open_source/research/modeling_audit_20261011/README.md)、实际源码及已归档证据。证据检索不在本次规划中重新执行。配套的 [work_packages.csv](/root/work/DN_SCA_TUS_open_source/research/modeling_revision_plan_20261011/work_packages.csv) 列出 24 个有依赖关系的工作包；[stage_gates.json](/root/work/DN_SCA_TUS_open_source/research/modeling_revision_plan_20261011/stage_gates.json) 是拟议验收合同，不是通过记录。

## 总体顺序与产出

| 阶段 | 要解决的问题 | 阶段交付物 | 进入下一阶段的依据 |
|---|---|---|---|
| 1. 修复实现与验证 | 指标、开关、剂量和实际注入是否可信 | 修复代码；反例回归测试；有效参数记录；历史结果影响清单及必要重分析 | 工程反例通过；缺失证据不会被判为科学通过；必要运行合同可执行 |
| 2. 零超声正常生理 | 三类 DN 及 PC–DN–IO 是否具有来源支持的基础动力学 | 分层正常参考数据；单细胞／突触／环路基准；新的正常候选版本 | 在声明的参考条件内，真实模拟输出通过预先冻结的独立生理验证 |
| 3. 明确 SCA 亚型及病程 | 模型具体代表哪种疾病状态 | 疾病对象说明；病理扰动表；匹配正常网络的疾病候选；留出表型验证 | 疾病对象明确；无刺激下联合 PC–DN 表型成立；可兼容三类 DN 的刺激接口 |
| 4. 直接 DN 超声对照 | 观察变化是否来自预定 DN 暴露及直接作用 | 经验证的声场与剂量链；竞争机制；四状态与混杂对照；不确定性报告 | 对照可解释、暴露可追溯、直接作用归因明确分为支持／不支持／未识别 |
| 5. 功能终点验证 | 神经变化是否对应疾病相关功能改善 | 主功能终点；动物分组留出读出；治疗条件验证；获益和代价报告 | 独立功能数据支持结论；无效或加重也完整报告；声明不越过证据范围 |

顺序约束适用于模型定型、正式仿真和结论升级。数据目录清理、数据获取方案及行为测量方案可提前准备；外部数据不足时，完成可做的工程工作并列明缺口，不把证据缺失替换成零、通过或无限增加种子。

## 第一阶段：修复实现与验证

此阶段修复结果可信度，不进行治疗参数搜索，也不为满足正常放电率而重拟合生理参数。

### S1-01：保存当前基线和影响范围

- 复用 [capture_normal_v2_snapshot](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/optimization/baseline.py)，记录注册表、YAML、参数 JSON、输入 scaffold、NESTML 和编译模块的 hash，以及 NEST／Python／NESTML 版本、线程数和时间步长。当前目录不是 Git 仓库，以文件清单和独立输出目录保证可追溯。
- 建立 `affected_runs.csv`：run 路径、实际协议和机制资产、受影响缺陷、原始 spikes／膜状态是否完整、可重分析／需补基准／需重跑／不受影响。按实际使用的资产判断，不能仅凭批次名称判废。
- 历史 PC-targeted SCA overlay 保留为历史校准实验；记录其权重、电流改变，不再归类为直接 DN 治疗。已有 n=10 双相快速消融使用参数置零资产，应单独核验，不自动归入开关失效批次。

交付：源快照、环境清单、影响清单。验收：每一项后续修改有对应缺陷及受影响运行范围。

### S1-02：统一群体分母、记录细胞与时间窗

修改 [analysis/core.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/analysis/core.py)、[benchmark/metrics.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/benchmark/metrics.py) 及运行元数据。

- 从该次运行的 scaffold 和 recorder→GID 映射读取完整记录细胞集合，覆盖 DN_E、DN_I_NO、DN_I_local、PC、IO 和历史 DN_I。若只记录了群体子集，明确报告记录范围；不能把未记录细胞当作沉默细胞。
- 所有群体采用协议定义的 burn-in、baseline、pre／during／post 窗口，统一右开区间 `[start, stop)`。无 spike 的已记录细胞补零；不足两个 spike 的 ISI 指标为不可估计，并报告有效细胞数。
- 同时输出全记录群体均值、活跃细胞分布、沉默比例；不再用首尾 spike 推断仿真时长。缺少历史记录范围或时间窗来源时标记无法可靠重分析，不猜测。

验收反例：112 个完整记录 IO 细胞、1 个细胞在 1 秒内发放 2 次，均值必须为 `2/112 Hz`，沉默比例为 `111/112`；覆盖全沉默、单 spike、边界 spike、非连续 GID 和记录子集。

### S1-03：修正验证状态和协议时间

修改 [validation/core.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/validation/core.py)、[benchmark/protocols.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/benchmark/protocols.py)、[benchmark/schema.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/benchmark/schema.py)。

- 分开记录 `software_integrity`、`rate_guardrails`、`physiology_validation`、`disease_validation`、`direct_dn_attribution`、`functional_validation`。每项有结果文件、hash、观测条件和状态，不能由 CSV 存在性推导科学通过。
- 对必需指标，`not_available`、全 NaN、样本数不足、错误来源或不支持的模型抽象均不能记为通过；`not_applicable` 必须来自事先定义的能力说明。
- 抑制的起止时间和恢复评分窗来自同一协议对象，修正 IO 抑制仍未结束就计分的问题；拒绝窗口重叠或超出记录区间的协议。
- pause 必须使用已知 PC 干预事件。普通 sham 没有干预时不自动生成“已验证 pause”；目前由 PC 输入抽样加 4 ms 构造的 DN spikes 仅留作明确标注的分析 fixture，并退出生理验证入口。真实 PC→DN 基准在第二阶段实现。

验收：只有 `not_available` 的 rebound 文件不能使科学验证通过；IO 恢复窗严格位于实际抑制结束后；fixture 不能升级为真实 DN 响应。

### S1-04：修复消融开关和作用层级

修改 [stimulation/mechanistic_runtime.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py)、[stimulation/mechanistic.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic.py) 和相关单元测试。

- 所有机制计算完成后，在统一组合处执行效应器消融，防止 local／biphasic 分支重新写入已关闭的电导。
- 验证 enhancement、suppression、biphasic 与 direct-only、sensory-only、combined 的合法交叉组合。`direct_all_off` 关闭全部直接增量，`sensory_all_off` 关闭全部感觉增量；无效或互相冲突的组合显式报错。
- 区分“阻断 fast 膜电导”和“阻断上游机制及其下游 AHP”。后者必须沿明确的状态依赖关系实现，不能只给输出数组清零后声称完成上游阻断。

验收：被关闭的最终注入增量逐点为零；未关闭支路符合合同；两个总开关同时关闭时回到同一初始化下的零超声输入。单位测试之外，增加一次小规模 NEST 注入读回检查。

### S1-05：使机制资产与实际膜电流一致

修改 [run_batch_tus.py](/root/work/DN_SCA_TUS_open_source/legacy_runtime/run_batch_tus.py)、[mechanistic_runtime.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py)；仅在接口无法承载时修改 [DN-TUS NESTML](/root/work/DN_SCA_TUS_open_source/legacy_runtime/cerebellar_models/nest_models/eglif_cond_alpha_multisyn_ca_dn_tus.nestml)。

- 为每类细胞明确参数优先级：编译默认值 → 细胞基础参数 → 显式机制资产；同一实际通道收到两个不同 reversal 时拒绝静默覆盖。
- 将 reversal、电导单位和实际使用参数传入 NEST，并保存 `effective_neuron_parameters.json` 读回值。
- 用固定 Vm／电导的微型电流实验检查符号、单位和量级，验证资产中的 −90 mV 是否真的参与计算；不以调大电导补偿 reversal 未接入。

验收：资产、有效配置、NEST 读回和电流算例一致；纯接口修复的 sham 输入为零，基础膜方程和正常参数不附带改变。

### S1-06：建立统一声学暴露记录

修改 [mechanistic.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic.py)、[acoustics3d/schema.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/acoustics3d/schema.py)、[runtime_export.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/acoustics3d/runtime_export.py)、[run_batch_tus.py](/root/work/DN_SCA_TUS_open_source/legacy_runtime/run_batch_tus.py)。

- 定义 `exposure_record`：场文件 hash、simulation_kind、源幅度及其单位／位置、参考声压定义、carrier、PRF、pulse width、duty、train 时序、组织局部声压、映射与缩放依据。
- 协议和场参考不一致时拒绝运行；只有验证了材料、频率、几何和线性传播适用域后才允许相应幅度缩放。载频或定位改变需要对应场或经过验证的替代解。
- DN 直接支路、感觉支路和热／声学指标追溯到同一物理暴露。各处局部压力不要求相等；缺少感觉通路的压力或头骨振动映射时维持为不确定代理。
- 解析 fixture 仍可做工程测试，但不能获得真实靶向或热学验证状态。正式三维场的补齐留到第四阶段。

验收：改变名义压力不再造成“DN 直接剂量不变、感觉剂量任意改变”的静默行为；不匹配有确定报错或可追溯的有效缩放。

### S1-07：为候选版本和复现建立显式能力合同

修改 [model_registry.yaml](/root/work/DN_SCA_TUS_open_source/model_registry.yaml)、[config.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/config.py)、[registry.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/registry.py)、[scaffold.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/scaffold.py)、[simulation/runner.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/simulation/runner.py)、[manifest.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/manifest.py) 及验证入口。

- 将“三类 DN、疾病状态、机制接口、基准类型”变为显式 schema／capabilities；去掉依赖文件名等于 `normal_v2.yaml` 才启用校验的逻辑，保留旧资产兼容读取。
- 新候选采用独立 model ID、配置和参数文件，记录 parent hashes。编译模块、外部 YAML、HDF5 嵌入配置、有效 NEST 参数保持一致并校验。
- 保存细胞身份、连接摘要、初始化、各随机流、实际刺激与记录窗口。构建语义实验键，防止改名重复运行；分析版本单独记录。

验收：换一个候选文件名不会绕过能力或参数验证；父资产篡改、过期嵌入配置和错误细胞分类被拒绝。

### S1-08：做针对性验证并重分析历史数据

将[审计复现脚本](/root/work/DN_SCA_TUS_open_source/research/modeling_audit_20261011/verify_modeling_findings.py)中的反例转为回归测试，优先扩展已有的 [analysis 测试](/root/work/DN_SCA_TUS_open_source/tests/unit/test_dn_tus_analysis.py)、[runtime 测试](/root/work/DN_SCA_TUS_open_source/tests/unit/test_dn_tus_mechanistic_runtime.py)、[validation 测试](/root/work/DN_SCA_TUS_open_source/tests/unit/test_dn_tus_mechanistic_validation.py) 和 [Normal V2 测试](/root/work/DN_SCA_TUS_open_source/tests/unit/test_normal_v2.py)。

先做受影响单元测试和小规模 NEST 集成验证，再做必要的回归检查。现有测试记录为 529 项收集、508 项观察到通过、21 项未完成，并非全套通过；未完成的 WHS 配准等测试只在相关修改或最终发布需要时补跑，超时不算通过。

只修统计和验证时，从原始 spikes 重算并另存；修复会改变注入电流或动力学时，仅重跑受影响条件。G1 通过要求反例和受影响集成检查通过、影响清单完整，且没有把尚未运行的生理测试判为通过。G1 本身不宣称正常生理成立。

## 第二阶段：建立零超声正常生理

采用**三类 DN 的分层参考与新候选版本**，保留原 Normal V2 以供比较。拟新增目录为 `/root/work/DN_SCA_TUS_open_source/models/candidates/normal_physiology_v1/`，当前不创建或注册这些模型资产。

### S2-01：定义可验证的细胞身份、参考域和模型能力

- 从[现有 DCN 证据审计](/root/work/DN_SCA_TUS_open_source/research/open_data_v71_dcn_modeling_code_audit/README.md)和已归档原始来源建立 `physiology_targets.csv`：物种、年龄、性别（可得时）、核团、投射／递质标记、离体／在体、温度、实验协议、指标、单位、不确定性、样本层级、来源、拟合或留出用途。
- DN_E、投射标记 NO 和 local 分开匹配。GAD 阳性或未标记细胞不自动等同于某一类。DN_I_local 身份不足时明确为候选群体，给出结构／参数竞争范围，不靠复制 NO 参数消除缺口。
- 先核对原始 E-GLIF、本项目膜方程和单位，再用各自来源参数复现实验；符号差异不能通过直接复制参数或未经验证的换号解决。优先复现一个与问题相符且可运行的单细胞参考，不一次性运行所有同源模型。
- 动作电位宽度等完整波形指标由适合的多室参考评估；reset 点神经元只承担其可计算的输出指标。记录 `supported_metrics`，避免将不支持的量记为 0 或通过。

物种尚未选定时，按来源保留独立参考条件，不把幼鼠切片、大鼠在体和混合 DCN 数值拼成一个“正常区间”。G2 只对候选明确声明的参考域有效。第三阶段若选择了域外动物或年龄，回到这里补匹配依据，并仅重做受影响的正常基准。

### S2-02：单细胞动力学

改造 [benchmark/protocols.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/benchmark/protocols.py)及指标模块，使协议接收显式候选资产，不再固定读取 Normal V2。

- 对三类 DN、PC 和 IO 检验自主活动、f–I、适应与恢复；针对 DN 检验弱／强、短／长超极化后的反跳、AHP／适应状态和恢复过程。记录必要的 Vm、模型内部状态与 spikes，基准运行不能全部采用 spike-only 模式。
- 将 `g_Ca_T=0` 的现状与启用 CaT 的候选分开。若有来源支持比较 CaT／SK／NaP／HCN 贡献，采用可表达这些机制的参考模型及通道消融；不要求每类细胞、每种生理条件必然有强反跳。
- 候选点模型若只能拟合现象，保留现象层级，不把适应变量直接称为已识别的 Ca／SK 通道。

验收：源协议与模型协议匹配；基准包含真实仿真输出；拟合数据以外的电流幅度、脉冲时长或独立来源满足预先冻结标准。缺少对应数据的机制保持未识别。

### S2-03：真实突触波形和短时可塑性

- 在实际 NEST 突触及细胞上测 PC→DN_E／NO／local 的 IPSC／IPSP、paired pulse、短串、长串与恢复，并验证 MF 兴奋输入、NO→IO 和有依据的 local 抑制。
- 目前独立 `_tsodyks_responses` 的理论计算可保留为公式参考，但须证明网络使用同一突触动力学，不能直接把理论响应表当作网络已实现的证据。
- 对 NO 的慢 IPSC 与其他类的快速动力学，用相同刺激生成波形后再拟合；alpha 核时间常数与实验指数衰减时间不同，禁止直接交换 `1.14` 和 `25 ms`。

验收：电流方向、峰值、上升／衰减／积分和短时动力学与对应数据一致；参数确实进入网络；独立刺激频率用于验证。

### S2-04：实际 PC–DN–IO 时序和连接特异性

- 将合成 postsynaptic 序列替换为真实 DN 记录：先少量 PC 输入→单 DN，再进入全网络。matched-rate 比较异步、同步、抖动及 pause；控制每个输入细胞的事件数和 ISI 分布，不能只控制汇总 spike 数。
- 与 PC→DN 源切断、连接对象打乱、时间打乱及共同输入控制比较，报告连接特异的延迟、pause transfer、条件相关和输出分布；在分析前固定事件和窗口。
- 验证 NO→IO 的抑制／释放及 PC 回路响应。PC 微区标签与实际收敛图联查；同区／跨区比例若无直接支持，作为竞争结构，不硬写为已知生理。
- 单独报告 IO 等低频群体所需记录时长。增加有效观测时间须依据指标精度，不能靠过滤沉默细胞提高通过率。

验收：真实输入、连接图和 postsynaptic 响应可追溯；预定义的时序预测与对照可区分；不能只凭平均频率达标通过。

### S2-05：把校准目标接到仿真输出

重构 [benchmark/calibration.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/benchmark/calibration.py)，复用 [optimization/engine.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/optimization/engine.py) 的边界和失败记录。

当前 intrinsic 分支只实际拟合 IO；synapse／network 分支优化的是参数本身所在区间。修改后，每次候选评估必须应用参数并运行对应协议，以观测输出计算误差。参数先验、单位和可辨识范围只作为约束，不能替代仿真误差。

按内源性→突触→网络逐层拟合，使用事先固定的多指标损失和权重，报告各分量及相关参数的不唯一性。拟合／留出分组在第一次优化前固定，不以治疗效果或验证集选择正常参数。每层保留总评估预算和最多三轮有依据的修订；“三轮”不代替单轮仿真次数上限。

### S2-06：正常候选验收与冻结

- 同时报告全群体 rate、silent fraction、CV／CV2、burst／pause、同步与环路指标。现有 [refined benchmark](/root/work/DN_SCA_TUS_open_source/models/mainline/normal_v2_refined_benchmarks.yaml) 的频率范围和漂移阈值作为历史工程守卫，不直接当作已经证实的生物区间。
- 数值检查可从 `dt=0.1、0.05、0.025 ms` 的代表性单细胞／突触／短网络开始；误差阈值在跑之前按要分辨的效应、低频量的绝对误差和随机性确定。记录线程、RNG 和模块版本；不要求随机网络在不同 dt 下逐 spike 相同。
- 生理验收范围来自条件匹配的数据及误差；拟合和验证来源明确分开。一个来源的派生代码不算多份独立实验验证。

G2 交付新正常候选、参考域、参数来源、基准原始数据和逐项状态。通过仅覆盖已验证能力；若 local 身份或关键时序仍缺证据，保留研究候选，并明确哪些第三／四阶段结论不能开展。

## 第三阶段：明确 SCA 亚型及病程

### S3-01：先确定疾病对象和主要病理表型

新增疾病说明模板，定型时必填：亚型与致病变异、物种／品系、基因型、性别构成、年龄范围、症状前／早期／进展期依据、受累核团、实验状态、正常对照、神经和行为数据来源。

按数据是否能支持“联合 PC–DN 状态及同动物功能”选择对象。SCA1 资料可列为优先评估项，不预先胜出；若只支持某一年龄和制备条件，模型名称与结论明确限制在该范围。年龄不自动等同于严重度，单一横断面也不能代表病程轨迹。

复核 [SCA1 元数据纠正记录](/root/work/DN_SCA_TUS_open_source/research/open_data_v30_sca1_metadata_correction/derived/sca1_metadata_correction_evidence.json)：使用经核验的 h5ad 样本标签映射；存在问题的 Table S1 细胞计数不用于估算退变。整小脑 bulk 和转录组趋势可支持候选机制，不能直接换算成 nS、pA 或细胞损失率。

验收：疾病对象必填项完整；可用拟合数据与独立验证数据列明；与 G2 正常参考在物种、核团、年龄和状态上的匹配有证据。大鼠头模与小鼠 SCA 数据不能静默组合。

### S3-02：从正常候选派生疾病状态

拟新增 `/root/work/DN_SCA_TUS_open_source/models/candidates/sca_state_v1/` 及疾病扰动 schema，扩展 scaffold、registry 和仿真入口。

- 第一分支保持同一细胞 ID、坐标、连接图和基础输入，对 PC 活动／时序、DN_E 内源性、DN_I_NO、DN_I_local、突触及 NO→IO 反馈分别定义有来源的扰动和不确定性。基础随机流成对，疾病和刺激使用独立命名随机流，避免增加生成器后破坏对照。
- 某类缺少疾病证据时可以明示“暂不改变”作为待检验假设，开展范围敏感性；不能称该亚型已验证，也不能复制历史单一 DN_I 的参数到两类新群体。
- 只有选定病程有退变证据时新增结构分支。由同一父图按预定义病变规则移除／改变细胞或连接，保存映射及病变种子；此分支不再声称连接图完全相同。
- SCA+TUS 从已冻结 SCA 状态加载，只添加刺激。历史 overlay 的恒定电流、突触权重“治疗校准”不得随 TUS 一同变化。

### S3-03：无超声下完成疾病验证和三类 DN 桥接

更新 [疾病桥接审计脚本](/root/work/DN_SCA_TUS_open_source/scripts/research/audit_sca_dn_tus_state_bridge.py)及相关测试。

- 比较 Normal 与 SCA 的联合 PC–DN 表型：rate、CV2、ISI 尾部／pause、burst、同步、NO→IO 反馈及已选病程的结构指标。不能把“DN 放电升高／降低”单独定义为疾病。
- 用未参与扰动拟合的记录、动物或协议检验联合方向和量级；缺乏三类细胞身份／功能证据时按[既有桥接要求](/root/work/DN_SCA_TUS_open_source/research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_requirements.md)保留阻塞，不以转录标签代替投射生理。
- 加载 DN 超声接口但设置零暴露／全增量关闭，验证其与原疾病候选一致；同时检查 cell assets、记录群体和初始状态不变。

G3 的阳性结论最多允许指定疾病背景下的机制对照研究，不是疗效确认。若只获得 regularized／pause-prone 的趋势模型，名称保留为疾病状态假设，不升级为已验证 SCA 亚型。

## 第四阶段：直接 DN 超声对照

### S4-01：建立与疾病对象一致的声场和热学来源链

完善 [acoustics3d](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/acoustics3d/simulation.py) 的几何、模拟、导出和审计，以及 acoustic assets。

- 固定物种和坐标空间；实际配准颅骨、DN／啮齿类对应 LCN、PC 区域及必要的邻近组织，记录材料来源与 HU／密度／声学属性映射。人工 scaffold 的椭球缩放仅作代理，不冒充个体配准。
- 用实际换能器、源幅度、carrier、脉冲列和边界设置计算三维压力。评估空间／时间分辨率、PML／边界、定位偏移和材料不确定性；输出 DN 各类细胞处的暴露、PC 与邻近区域暴露。
- 在相同暴露记录下计算或测量温度时程，含组织吸收、颅骨热源及所用热学假设；固定 0.2°C fixture 值不作为验证。可获得时用水槽／颅骨后测量约束压力和温度。
- 靶内覆盖和靶外暴露阈值按选定实验目标预定义；数值收敛不等同于动物安全，单一热指标也不覆盖所有生物效应。

验收：runtime 使用的就是经审计的场文件，来源和参考幅度闭合，配准／材料／收敛与测量适用域可追溯。缺项时只能开展标注为假设的剂量敏感性，不能输出正式选择性或安全结论。

### S4-02：让响应方向由机制和输入产生

重构 [mechanistic.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic.py)、[mechanistic_runtime.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/stimulation/mechanistic_runtime.py)；需要细胞状态反馈时使用独立候选 NESTML／模块。

- `expected_direction` 仅用于预注册假设和评价，不再决定启用哪条输入。机制集合、声学输入和结果方向分开。正常／疾病使用同一声学输入定义，疾病差异仅来自事先定义的状态和有证据的交互。
- 将机械兴奋、K2P、Ca／SK-AHP、突触 GABA、tonic GABA 分开。现有包络驱动 AHP 可保留为现象模型；若主张 Ca／SK 因果，则需要与 Vm／spikes／Ca 相连的状态动力学、零超声贡献分解和适当机制干预。
- 明确采用逐脉冲还是脉冲平均近似；不在神经元步长上直接解析 MHz 载波。若保留平均剂量模型，则声明对同 duty 的 PRF／pulse width 组合可能等效，并拒绝用它优化不可辨识的维度。若研究 PRF，需有能区分脉冲列的动力学及验证数据。
- 机制幅度和时间常数优先由细胞响应数据确定，在网络治疗评价前冻结。跨脑区 tFUS 只作为先验，不直接移植电流幅度或细胞类型身份。

验收：改动预期方向标签不改变生成波形；剂量变化作用于实际注入；冻结模型能对留出条件作出可失败的预测。无法区分的机制保留为等价集合，不宣布已识别。

### S4-03：最小充分的四状态与因果对照

扩展 [paired matrix 脚本](/root/work/DN_SCA_TUS_open_source/scripts/research/run_open_data_dn_tus_paired_matrix.py)，先冻结对照矩阵和主要对比，再运行。

| 核心条件 | 生理／疾病参数 | 刺激 | 回答的问题 |
|---|---|---|---|
| Normal + sham | 第二阶段正常候选 | 实验匹配 sham；模拟中额外保存零声压参考 | 正常参考及装置背景 |
| SCA + sham | 第三阶段疾病候选 | 同 sham 定义 | 疾病差异 |
| Normal + DN-focus TUS | 正常候选不变 | 实际靶向暴露 | 健康状态的改变或代价 |
| SCA + DN-focus TUS | 疾病候选不变 | 同源、可比的靶向暴露 | 疾病背景下的刺激效应 |

实验匹配 sham 是否含声音、耦合或处理效应需记录，不能自动等同于数学上的全输入归零。若正常和疾病解剖不同，源协议相同不保证局部剂量相同，应报告实际局部剂量并预先决定比较源协议还是匹配靶内剂量。

模拟机制对照在同一状态／seed／场下比较 `sham、direct-only、sensory-only、combined`，再加入具有实际偏焦场的 off-focus 和少量能区分机制的消融。已有 sham 可复用。`direct-only`／`sensory-only` 是虚拟机制干预，真实动物的 DN-focus 条件应包含实际发生的感觉和旁路效应。

实验层根据听觉、前庭和体感的证据选择对应记录／控制；例如单一听觉阻断不能同时排除前庭和体感。各控制改变的基础行为和暴露须评估，不把不同 Poisson 输入标签当作三条通路已验证。

主要对比预先定义：SCA 刺激效应、Normal 刺激效应及二者交互；同时报告完整 pre／during／post 时间过程。`combined − sensory-only` 是给定模型的条件效应，不能直接等同于可观察的纯直接效应；另报告非线性交互。

### S4-04：不确定性与直接作用归因

- 调试可用 n=1；出现需要辨别的随机问题时再用小批配对种子。模型和分析冻结后建议沿用一批 n=10 配对计算重复，以便与既有报告比较。这里的数量是工程安排，不是动物样本量或功效依据，不默认执行 n=6→10→20 的多轮扩样。
- 将 seed、参数、结构／细胞身份、声场定位、剂量及感觉强度的不确定性分层。先在允许域内做有预算的敏感性设计，再对能改变结论的边界组合精查；不盲目做所有因素的笛卡尔积。
- 报告参数样本是否真的执行、覆盖范围、失败与不可行项；写在 JSON 中的 `parameter_samples` 不能算已完成分析。功能读出误差留给第五阶段单独传播。
- 判断直接作用须综合 matched controls、局部神经时程、剂量与定位依赖和机制干预。direct-dominant 比值至多是描述指标：感觉效应较大不自动否定直接成分存在，也不能支持“直接 DN 主导”。

G4 交付“直接 DN 贡献得到支持／未获支持／尚未识别”的分项结论，以及哪些刺激条件值得进入功能验证。若只支持混合路径，可研究该实际暴露的功能效果，但不能借功能阳性补写直接 DN 因果结论；若没有可解释的暴露和对照，正式功能模型比较不升级。

## 第五阶段：功能终点验证

### S5-01：固定主终点与数据结构

疾病对象确定后，选择一个该模型有可靠测量的协调性主终点，例如适当的步态时空变异或任务误差；具体选择由病程和数据决定。其他行为、EMG、肌力、速度、觉醒等用于次要结局和替代解释，不用“EMG 增大”直接定义改善。

数据至少包含 `animal_id、session_id、trial_id、species、strain、genotype、age、stage、sex（可得时）、treatment、exposure_id、时间戳、DN 记录、主行为终点`，并保存来源、纳排和质量标记。优先使用同动物、同时间窗的 DN 与行为记录；不同动物拼接只能提供受限的群体关联。

在看治疗结果前固定主对比、观察时间窗、最小有意义变化与统计方案。动物数根据动物级变异和目标精度／功效设计，不能用仿真 n=10 或五行数据替代。

### S5-02：用独立动物检验读出

修改 [readout/schema.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/readout/schema.py)、[fitting.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/readout/fitting.py)、[model.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/readout/model.py)、[comparison.py](/root/work/DN_SCA_TUS_open_source/src/dn_sca_tus/readout/comparison.py)，扩展功能读出而非强迫所有终点套用现有 EMG GLM。

- 保留默认占位 GLM 为演示；新增 animal／session 分组、训练／验证／最终测试清单。按动物划分，避免同动物不同 trial 或 session 跨集合；只有训练集参与标准化、特征选择、范围／convex hull 估计和超参数选择。
- 比较简单基线与候选读出，报告独立预测误差、校准、不确定性和域外输入。若样本不足以独立验证，只能标为探索模型。
- `direct_open_data` 是来源属性，不能直接触发 `candidate_ready` 或 `formal_candidate_eligible`。须有疾病／治疗适用域和独立性能证据。
- 可使用经验证的经验读出，不强制补齐丘脑—皮层—肌骨全链。若用简化运动控制器，明确其任务和局限，用实际行为验证。

### S5-03：验证治疗条件下的功能与获益代价

- 最终留出动物覆盖疾病状态及实际 DN-focus 暴露。由健康／无刺激数据学到的 DN–功能关系不能无验证地迁移到 SCA+TUS。
- 复用第四阶段完整 spikes 和暴露记录做功能分析；只有必需特征未记录或需要更长疗后窗口时补跑对应条件。固定读出，不针对每个治疗条件重新拟合。
- 报告 SCA+TUS 相对 SCA+sham 的主功能效应、Normal+TUS 的行为代价、即时和停止刺激后的持续性；区分协调改善、单纯兴奋／速度变化以及肌力或感觉效应。
- 使用动物为独立单位并保留重复测量结构；细胞／trial 是嵌套观测。单独报告仿真重复的不确定性，不与动物 CI 混合。
- 神经指标向正常靠近、功能预测改善、真实动物功能改善分别陈述。观察到关联不等于 DN 神经改变介导了行为；直接 DN 因果结论仍受第四阶段约束。

G5 的最终交付包含阳性、阴性和不确定结果。只有独立疾病动物的适用数据支持时才报告该模型、病程和协议下的功能获益；模拟读出本身不构成临床疗效或临床安全证据。

## 运行、复用与停止规则

| 改动类型 | 优先动作 | 必须重跑的条件 |
|---|---|---|
| 群体分母、窗口、评分、验证状态 | 原始 spikes／原始状态重新分析，新增分析版本 | 缺少可信记录范围、必要原始变量或观测时间不足时，补对应记录 |
| 消融、reversal、实际剂量注入 | 修复后对受影响配置做小规模集成，再重跑必要条件 | 实际膜输入或网络动力学发生改变 |
| 正常／疾病内源性与突触参数 | 新候选版本、分层基准 | 候选本身及其派生对照需要新模拟；旧结果不能重新标为新版本 |
| 声场、定位、热学或剂量映射 | 重算受影响场和暴露；检查神经输入是否改变 | 局部膜输入改变才重跑神经仿真；仅安全审计变化不自动要求神经重跑 |
| 读出拟合或功能评分 | 复用冻结 spikes 和行为数据 | 新特征、原始记录缺失或疗后时长不足 |

语义实验键至少包含：实际仿真代码及编译模块 hash、有效参数、scaffold／连接图、疾病扰动、声场及暴露、协议、初始化、RNG 流／seed、时间步长、仿真时长和影响随机性的运行配置。分析代码／读出版本另建键，避免换分析就重跑网络。

执行前查询已有完成记录和原始结果完整性。失败、超时、消耗和重试原因均保留；同一失败不换 run 名再执行。每个拟合层／矩阵有明确总评估次数和时间上限，具体预算在基准单次计时后冻结。达到预算仍不满足要求则输出诊断和候选失败，不自动扩大参数范围或增加种子。

必要回退只重做受到影响的部分。例如第三阶段选定物种与第二阶段参考不匹配时，修订对应正常候选及基准；不重做第一阶段已验证且代码未变的分析反例。

## 第一批实施顺序

第一批只承担第一阶段，按以下依赖顺序形成可审查修改：

1. 保存源／运行清单，并固定已有缺陷反例；准备候选能力和有效参数记录接口。
2. 修复群体分母、时间窗及验证误判，先重分析历史 PC／IO／DN 指标。
3. 修复消融、reversal 和剂量一致性，检查真实 NEST 注入及零超声等价性。
4. 完成受影响回归和运行影响清单；记录哪些历史结论改变、哪些保留、哪些待补证据。

这批结束后交付修复包、测试日志、旧／新指标差异和 G1 记录，再进入真实单细胞／突触／网络生理基准。无需先选疾病亚型即可执行这批；也不应在这批中顺带优化“治疗成功”参数。

## 审计问题到工作包的对应

| 原审计问题 | 主要工作包 |
|---|---|
| F01 治疗分支与 DN 目标不一致 | S1-01、S3-02、S4-03 |
| F02 疾病定义及 scaffold 混杂 | S3-01、S3-02、S3-03 |
| F03 正常细胞／突触／时序基础 | S2-01 至 S2-06 |
| F04 解析场与真实声学缺口 | S1-06、S4-01 |
| F05 方向预设、PRF 不可辨识、AHP 机制 | S4-02 |
| F06 剂量基准断开 | S1-06、S4-01 |
| F07 消融无效 | S1-04、S1-08、S4-03 |
| F08 reversal 未传入 | S1-05、S1-08 |
| F09 分母与窗口 | S1-02、S1-08 |
| F10 生理验证误判和伪时序 | S1-03、S2-02、S2-03、S2-04 |
| F11 感觉混杂与不确定性 | S4-03、S4-04 |
| F12 功能读出不足 | S5-01、S5-02、S5-03 |
| 规划补充：校准未计算实际突触／网络误差 | S2-05 |
| 规划补充：候选能力依赖文件名 | S1-07 |
| 规划补充：读出缺动物留出且按来源直接升级 | S5-02 |

本目录只有计划及其一致性检查。没有修改模型源码、注册表、疾病参数、声场或历史结果，也没有把任何阶段标为已经通过。
