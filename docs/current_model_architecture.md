# 当前模型架构、连接和结果边界

本文件区分当前独立重构分支的 canonical reduced scaffold、仓库中仍可复现的旧全网络模型和审查后的科学证据边界。旧全网络结果保留用于工程复现和历史比较。当前 canonical scaffold 以及旧网络都没有真实 SCA 或超声动物结果。

## 当前 canonical full-network rebuild

当前分支 `codex/full-network-rebuild-20261219` 的模型标识为
`sca_lcn_tus_full_network`。其 manifest 是唯一的当前网络结构来源。

| 项目 | 当前值 | 证据边界 |
|---|---:|---|
| reduced population 数 | 22 | 工程缩减群体，不是解剖细胞数 |
| reduced unit 数 | 2,576 | `counts_are_biological_cell_numbers=false` |
| dynamic pathway 数 | 50 | 全部 `evidence_tier=engineering` |
| dynamic edge 数 | 70,876 | 生成图计数 |
| registered core pathway 数 | 20 | 核心连接合同 |
| registered core edge 数 | 46,540 | 核心连接合同 |
| nominal time step | 0.1 ms | 另有 0.05/0.025 ms 工程收敛检查 |

当前显式群体包括 MF、Granule、Golgi、Basket、Stellate、PC、外侧核
Lat_E/Lat_I_local/Lat_I_NO、IO、IPN、RF、VL、TRN、四个运动皮层代理、
SpIN、MN、Ia 和 Skin。连接流程是感觉/苔藓纤维输入到小脑皮层和 Purkinje，
进入外侧核，再到 IO、丘脑、皮层代理、脑干、脊髓与运动输出接口，最后回到
Ia/Skin。`Golgi_L` 当前没有声明的 MF→Golgi 或 Granule→Golgi 上游边，这是
已登记的结构缺口，不能用定性文献自动补成可执行连接。

固定条件是 `H_sham`、`H_TUS`、`D_sham` 和 `D_TUS`。D 条件保持
`SCA_unspecified`，四个条件的 `evidence_status` 均为 `engineering_only`。
四条超声路线为 `sham`、`direct_lcn`、`sensory_auditory` 和 `off_focus`。
压力、PRF 和 duty cycle 尚未标定，合成路线必须显式
`synthetic_opt_in=True`。因此当前网络可以运行和复算，不能支持疾病机制、
超声疗效或行为改善结论。

## 一、旧全网络模型

### 1.1 正常 V2 实际骨架

以下数量来自 `assets/scaffolds/dentate_nucleus_normal_v2.hdf5` 的 placement 读回。

| 层或脑区 | 细胞类型 | 数量 | 运行表示 |
|---|---:|---:|---|
| Purkinje 层，小脑皮层输出 | Purkinje cell | 360 | SWC 形态用于空间放置，NEST enhanced-EGLIF-Ca 点神经元 |
| 齿状核 | DN_E，谷氨酸能兴奋性 | 225 | NEST enhanced-EGLIF-Ca |
| 齿状核 | DN_I_local，局部抑制性 | 37 | NEST enhanced-EGLIF-Ca |
| 齿状核 | DN_I_NO，核橄榄投射抑制性 | 112 | NEST enhanced-EGLIF-Ca |
| 下橄榄核 | IO | 112 | NEST enhanced-EGLIF-Ca，含钙和 AHP 状态 |
| 苔藓纤维输入层 | mossy fibers | 100 | `parrot_neuron` 脉冲源 |
| **总计** |  | **946** |  |

显式建模的脑区只有 Purkinje 层、齿状核、下橄榄核和苔藓纤维输入层。颗粒细胞、星形细胞、篮细胞、分子层、运动丘脑、皮层、脑干、脊髓和肌骨系统没有进入这个 BSB/NEST 网络。超声研究分支中的听觉、前庭和体感路线是外部输入代理，不是额外建立的脑区和细胞群。

### 1.2 正常 V2 连接

边数量是从正常 V2 HDF5 骨架的 `connectivity` 组读出的实际数量。固定入度和连接策略来自 `models/mainline/normal_v2.yaml`。

| 连接 | 规则或入度 | 实际边数 |
|---|---:|---:|
| mossy fibers → Purkinje | 每个 Purkinje 35 | 12,600 |
| IO → Purkinje | 每个 Purkinje 1 | 360 |
| mossy fibers → DN_E 快速 | 每个 DN_E 5 | 1,125 |
| mossy fibers → DN_E 慢速 | 每个 DN_E 5 | 1,125 |
| IO → DN_E | 每个 DN_E 10 | 2,250 |
| Purkinje → DN_E | 每个 DN_E 50 | 11,250 |
| DN_E → DN_E | VoxelIntersection，affinity 0.08 | 4,050 |
| mossy fibers → DN_I_local | 每个细胞 5 | 185 |
| IO → DN_I_local | 每个细胞 4 | 148 |
| Purkinje → DN_I_local | 每个细胞 35 | 1,295 |
| DN_E → DN_I_local | AllToAll，affinity 0.2 | 1,681 |
| DN_I_local → DN_E | AllToAll，affinity 0.15 | 1,267 |
| DN_I_local → DN_I_local | AllToAll，affinity 0.12 | 177 |
| DN_I_local → DN_I_NO | AllToAll，affinity 0.1 | 391 |
| mossy fibers → DN_I_NO | 每个细胞 5 | 560 |
| IO → DN_I_NO | 每个细胞 4 | 448 |
| Purkinje → DN_I_NO | 每个细胞 35 | 3,920 |
| DN_E → DN_I_NO | AllToAll，affinity 0.1 | 2,588 |
| DN_I_NO → IO | 每个 IO 6 | 672 |
| IO → IO | 每个 IO 4 | 448 |

连接极性是兴奋性、Purkinje 抑制性、DN_I 抑制性和 DN_I_NO→IO 抑制性。实际权重必须以运行目录中的 resolved configuration 为准。当前 YAML 连接模型和参数 JSON 对部分权重存在版本差异，例如 PC→DN_E 的数值不能只凭一个源文件直接宣称为最终生物参数。

### 1.3 旧 Normal、SCA 和 SCA 骨架差异

| 骨架 | Purkinje | DN_E | DN_I | IO | mossy fibers | 备注 |
|---|---:|---:|---:|---:|---:|---|
| `dentate_nucleus_20260107.hdf5` | 360 | 225 | 149 | 112 | 101 | 旧 Normal，单一 DN_I 类 |
| `dentate_nucleus_20260108SCA.hdf5` | 360 | 225 | 144 | 112 | 99 | 旧 SCA，单一 DN_I 类 |
| `dentate_nucleus_normal_v2.hdf5` | 360 | 225 | 37 local + 112 NO | 112 | 100 | 三类 DN 的 V2 候选 |

因此旧 SCA 与 Normal 的比较同时包含骨架数量、连接数量和参数覆盖差异。它不是匹配连接组的单因素疾病模型。

## 二、旧模型的三个条件

### Normal 基线

`mainline.normal` 使用旧 PC–DN–IO 骨架和 `frozen_parameters.json`。注册表中的 `validated` 只表示当前软件和抽象层级已经通过工程检查。它不表示完整小脑生理或临床有效性。

### SCA-like 基线

`mainline.sca` 使用 SCA 专用骨架，并把 PC→DN_E 权重覆盖为 `-1.2`。该条件是 SCA-like 网络状态，不能作为已验证 SCA 亚型模型。当前审查建议停止将其作为疾病参数的最终映射。

### 超声条件

`mainline.healthy_tus` 是健康旧网络上的 PC 靶向 surrogate。

- 载频 500 kHz
- 最大标称压力 60 kPa
- PRF 700 Hz
- 占空比 0.3
- 刺激窗口 800–1200 ms

`mainline.sca_tus_overlay` 是 SCA 骨架加 PC lookup 和网络校准覆盖。

- 载频 500 kHz
- 最大标称压力 200 kPa
- PRF 1000 Hz
- 占空比 0.9
- 刺激窗口 800–1200 ms
- 同时覆盖 PC→DN_E、PC→DN_I 和 DN_I tonic input

所以 `sca_tus_overlay` 的变化包含超声 surrogate 和网络参数覆盖两部分，不能解释为纯超声因果效应。DN27–DN30 是 direct-DN proxy，DN31–DN59 的真实机制准入仍为 blocked。

## 三、已有结果图和正确解释

### 注册模型和证据等级

![注册模型和证据等级](../outputs/organized_result_figures_20260715/fig00_result_landscape.png)

该图显示 4 个 validated、2 个 candidate、1 个 proxy 和 1 个 blocked 注册分支。图中 validated 的定义是软件或当前抽象层验证，不是动物疗效验证。

### DN26 候选结果

![DN26 候选结果](../outputs/organized_result_figures_20260715/fig01_dn26_candidate_reconstruction.png)

历史 n=10 候选运行的端点中位数大致为：Purkinje Normal 57.5 Hz、SCA 25.0 Hz、SCA+stim-only 45.0 Hz；DN_E 为 47.5、60.0、52.5 Hz；DN_I 端点中位数均约 2.5 Hz。该图采用历史候选统计规则，包括 population zero-fill 和 active-only 指标，不能作为最终鼠级确认结果。

### DN30 proxy 参数景观

![DN30 proxy 参数景观](../outputs/organized_result_figures_20260715/fig02_dn30_proxy_landscape.png)

61 个窗口被标记为 proxy accepted，496 个为 negative/stress，475 个为其他拒绝。它们是构造层假说窗口，不是治疗窗口。

### 真机制准入

![真机制准入](../outputs/organized_result_figures_20260715/fig03_true_mechanism_admission.png)

DN56、DN57、DN58 和 DN59 的审查虽有部分工程条件通过，但 mechanism-calibrated accepted count 为 0。缺少真实输入时保持阻断是正确结果。

### 深部 DN 超声假说结果

![深部 DN 超声假说](../outputs/dn_tus_complete_model_20260716/dn_tus_final_overview.png)

历史 hypothesis-only 网络运行报告了 DN_E 刺激期增强约 +31.37 Hz，抑制约 −5.94 Hz。三类 DN 直接超声参数点均为 0，正式三维靶向和候选注册门未通过，因此这些数字只能说明假说链可以运行，不能说明真实 DN 机械转导或治疗效果。

## 四、审查后确定的科学校准层与当前 canonical 网络

2026-12-19 审查报告提出的导电型适应性 AdEx 单细胞模型仍作为外侧核生理的
校准层和机制交换层。它保留兴奋性和抑制性事件输入、鼠层和细胞层参数、
四格输入/内在属性交换、每鼠 ISI CV 统计以及对声明字段 fail-closed 的个体
声场格式接口。该接口不能替代真实水听器和温度收据。

当前分支的 canonical 网络是本文件开头列出的 22 群、2,576 个 reduced 单元、
50 条动态通路和 70,876 条生成边。它有固定的工程缩减计数，但这些计数不是
生物学细胞总数。canonical 网络和 AdEx 校准层都没有真实 SCA 或超声效应结果，
必须等待真实四组动物记录、个体声学标定和机制操纵后才可以升级为
`animal-confirmatory`。

## 五、当前 PC→外侧核机制候选与双向 TUS 接口（2026-12-26）

当前用户提出的主假设是 PC 对外侧核的抑制减少。该假设已在
`src/dn_sca_tus/full_network/mechanism_profiles.py` 中拆成三条独立路径
`PC→Lat_E`、`PC→Lat_I_local` 和 `PC→Lat_I_NO`。它们的权重因素没有自动
写入 manifest，必须由 PC-evoked IPSC 峰值和积分电荷估计。代码中的 0.65
只用于固定 seed 的工程方向探针，不能作为 SCA 参数。

当前必须并行保留低率/高不规则的 SCA3-like 竞争解释。Mayoral-Palarz et al.
（2022，DOI 10.1242/dmm.049514）在 CMVMJD135 小鼠深部核报告了较低平均率和较高
ISI-CV。van der Heijden et al.（2024，DOI 10.7554/eLife.91483）则显示完全
消除 PC GABA 的模型具有另一种近规则 spike signature。两者共同禁止把
“PC 抑制减少”直接等同于所有 SCA 亚型的“Lat_E 放电率升高”。

`golgi_contract.py` 现在提供 MF→Golgi 和 Granule→Golgi 的证据 intake gate。空输入、
公开邻近资料或没有来源身份和动物级留出验证的记录保持
`blocked_missing_connection_parameters`。该 gate 只允许进入主窗口审查，不会自动向
canonical manifest 补边。

`tus_bidirectional.py` 要求 PC、Lat_E、Lat_I_local 和 Lat_I_NO 各自的带符号
transfer row。缺少细胞响应时返回 `unparameterized_missing_cell_transfer`。
`excite`、`inhibit` 和需要完整波形的 `biphasic` 分开表示。该接口不把用户
声场 mV 输出转换为 Pa，也不把 PC transfer 复制给 DN。Yu et al.（2021，DOI
10.1038/s41467-021-22743-7）、Manuel et al.（2020，DOI 10.1038/s41598-020-72189-y）
和 Murphy et al.（2024，DOI 10.1016/j.neuron.2024.07.002）支持 PRF 和细胞类型
特异性需要独立估计。Darrow et al.（2019，DOI 10.1016/j.brs.2019.07.015）
和 Baek et al.（2021，DOI 10.1088/1361-6560/ac08b1）要求把温度抑制与机械效应
分离。Guo et al.（2018，DOI 10.1016/j.neuron.2018.04.036）和 Kop et al.
（2024，DOI 10.7554/eLife.88762）要求听觉/感觉控制。

逐项证据表、参数迁移边界和最低晋级条件见
`research/full_network_rebuild_20261219/cycle_14/pc_dn_sca_tus_mechanism_review_01.md`。

`run_bidirectional_route_control()` 已将 signed transfer 接口接入固定 runner。
它把 active route 与同 seed sham 成对运行，支持 `direct_lcn`、
`sensory_auditory` 和 `off_focus` 的正负 current。`off_focus` 的靶外皮层代理
`CFA_L23E_R` 已与 manifest 目标合同对齐。所有 route probe 仍要求显式
`synthetic`、`cell_response` 或 `animal` 标签。没有独立细胞 transfer、脑内声压、
温升和听觉/偏焦对照时，这一接口只能作为工程路线控制。

每条 transfer 记录还包含独立的载频、PRF 和占空比范围。请求超出该记录范围时，
该目标的响应为零。当前 100–1000 kHz 频率域是工程边界，480 kHz 来自用户实测
中心频率先验，不能解释为外侧核细胞的频率响应标定。

为避免用静态权重强行解释 SCA3 的低率和高不规则性，新增
`synaptic_timing.py`。它以共同时间轴事件实现 PC→LCN 短时程抑制和恢复，
参数需要由 PC-evoked IPSC 事件和恢复曲线估计。该层当前是工程校准接口，
不改变 canonical manifest，也不自动激活疾病 profile。

新增的 `synaptic_replay.py` 将一条 EPSC 记录和一条 IPSC 记录绑定到同一动物、
细胞、记录、条件、split 和物理时钟，并分别保留两条有符号 pA 序列。只有显式
调用 `superpose()` 才生成工程电流测试，不能把 EPSC 自动解释为 MF，也不能把
IPSC 自动解释为 PC 或局部抑制。该层已通过合成共同时间轴和 full-network 回归，
但真实波形的液接电位、串联电阻、积分电荷和动物级留出仍待数据约束。

2026-12-29 的 cycle-106 synthetic route 复审在同一固定 scaffold 上分别运行
`excite` 与 `inhibit`，Lat_E、Lat_I_local 和 Lat_I_NO 使用独立 transfer 行，
三类 signed current 逐目标相反，sham 没有 TUS block。该收据经过独立重跑和窗口三复核，
仍只证明双向接口的工程方向控制。由于声场仍是 representative-target-only，且没有压力、
温升和逐细胞 response surface，不能将该结果解释为治疗方向或疗效。

新增的 `truth_recovery.py` 只用于工程可恢复性检查。它在动物级 `train` 分区拟合
PC 短时程释放概率和恢复时间，在独立 `held_out` 分区评估，并对 EPSC/IPSC 组件
电荷做共同时钟闭合。当前合成收据恢复 `U=0.48`、`tau=55 ms`，不能写成 SCA
参数。真实记录进入后必须替换合成行，重新执行 holding-potential、液接电位、串联
电阻和来源注册检查。

固定 seed 的机制反例还显示，带局部抑制补偿和不带局部补偿的两个工程 profile
可以在 Lat_E rate、CV2、ISI-CV 和长暂停读出上同时接近。当前这些读出不足以
唯一辨识 PC-loss、局部反馈和 intrinsic 变化。机制归因必须等待路径隔离的
PC-evoked IPSC、局部诱发 IPSC、共同 PC/MF 事件时间轴和动物级留出 spike trains。

## 2026-12-28 电压钳质量门补强

非合成 EPSC/IPSC 共同轴现在在构造和对象验证两个入口都要求每个组件的钳制质量收据为
`quality_label=pass`。这防止结构正确但仍处于 `review` 或 `reject` 状态的收据通过直接对象构造
进入 runner。质量门只验证 holding potential、液接电位、串联电阻、补偿比例、温度、修正约定和
派生值一致性，不静默改写 pA 波形。合成输入仍可用于工程回归，但不能提升为动物证据。

本轮定向测试为 18/18，未新增真实样本或网络运行。当前状态仍为
`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

双向 TUS 路线控制现在对 `evidence_label=pending` 的 transfer 行 fail-closed。只有显式
`synthetic`（并开启 synthetic opt-in）、`cell_response` 或 `animal` 记录才能进入带符号
电流评估；pending 行返回零响应并阻断 route runner。该规则防止未标定的细胞响应被误写成
双向调控结果。

非 synthetic TUS transfer 行现在必须带 `source_sha256`，同一个请求的所有目标必须使用同一
证据标签。这样 `animal`、`cell_response` 和 synthetic 不能在运行时互相重标。该规则只做来源
准入，不替代声压、温升或细胞响应的独立校准。

cycle-28 新增 `AcousticCalibration` 凭证门。`cell_response` 和 `animal` transfer 还必须
提供路线匹配的压力、载频、PRF、占空比范围、声场 target，以及压力、声场、温升和校准协议的 SHA-256。
缺少该凭证时返回 `unparameterized_missing_acoustic_calibration` 并将电流置零，超出标定
范围的请求直接拒绝。该门只强化工程 provenance，不把当前用户声场资料升级为脑内压力、温升
或细胞 transfer 数据。

cycle-32 又封闭了低层 `FullNetworkRunner.run_raw()` 的旁路。直接提交
`cell_response` 或 `animal` signed-current 时，调用者必须同时传入同一条路线的
`AcousticCalibration` 对象，runner 会复核压力、载频、PRF、占空比和目标集合，并在
`RunReceipt.tus_acoustic_provenance` 中保留凭证。没有凭证或超出范围的低层调用会拒绝，
不能仅靠字符串标签把未经声学标定的电流写成非合成响应。该修正没有接入任何真实声场，
也没有改变 synthetic fixture、manifest 或科学证据等级。

## 2026-12-29 身份 sidecar 与 clean-environment 复算

新增 `projection_identity.py` 及 sidecar 模板，用于在真实资料进入模型前锁定细胞和投射
身份。记录必须包含 `cell_identity`、突触前/后类别、投射靶点及确认方法（对 PC、MF 和
`DN_I_NO` 为必填）、原始 SHA-256、制备、年龄、核团、温度和动物级 split。`DN_I_local` 与
`DN_I_NO` 不得出现在同一 unit，训练动物与留出动物不得重叠。EPSC/IPSC 标签不能单独推断
MF、PC、局部抑制或 NO 投射身份。该 sidecar 只返回 metadata-only 审查状态，永不自动激活
路径或参数。

`cycle_30/reproduction_smoke_02/receipt.json` 在清空环境、Python 3.10.12 和 canonical
wrapper 下通过架构、Golgi intake 与 projection identity 三项检查，且没有运行网络仿真。
`cycle_30/integration_audit_01/receipt.json` 和 `final_machine_check_19/receipt.json` 进一步
核对了 manifest、cycle-28/29/30 哈希索引及失败记录。首次 receipt 字段读取错误保存在
`cycle_30/reproduction_smoke_01/FAILED_ATTEMPT_receipt_field_check.md`，没有被删除或改写。
这些结果属于工程和 provenance 证据，不能升级健康生理、SCA、TUS 或行为证据。

### 逐目标声场 map 接入

`population_field_map.py` 为 direct、sensory 和 off-focus 路线提供逐目标声场记录合同。
每个声明目标都必须登记场文件位置、源 SHA-256、载频、PRF、duty、空间覆盖、个体配准和
时间同步状态。完整 map 只能进入 metadata-only coordinator review，
`parameter_admission_allowed=false`、`runner_integration_allowed=false`、
`automatic_activation=false` 保持不变。route-control 和底层 runner 都会阻断没有
population-wise field map 的非合成多目标请求。当前模板不代表已经取得声场或细胞 transfer。

## 当前审查新增的机制边界

`PC_L` 的当前实现是确定性 conductance-LIF，PC-loss profile 只修改 PC→Lat_E/Lat_I 的有效突触通路。它没有 PC 专属噪声、适应或相位扰动状态，因此不能模拟 SCA 中 PC intrinsic pacemaking irregularity。该模块保持 **Rebuild / blocked pending PC spike data**，不会在没有同年龄 PC spike 和膜参数数据时加入自由噪声参数。

## DN 内在反跳边界

canonical reduced backend 的 DN 细胞只有确定性 LIF 的阈值复位和不应期。AHP、Ca²⁺和 rebound 只在旧 NEST/AdEx 分支中有独立接口，尚未进入当前 full-network。PC 抑制减少后可能出现的 rebound timing 仍属于待验证机制，不能从当前 spike count 或权重变化直接归因。

## 突触输入的当前实现边界

canonical 网络中的突触路径使用通用端口、权重、延迟、释放概率和时间常数。EPSC/IPSC replay 作为独立数据接口保留，受体亚型动力学和实测共同时间轴尚未替代默认合成输入。因此 PC 抑制、MF 兴奋和局部抑制的贡献仍需真实波形与同窗口时间戳来区分。

cycle-107 重新执行了当前版本的 solver pressure audit。Euler 和 exponential-midpoint 的源哈希与当前 manifest/runner/backend 一致，Euler 高电导大步长保护和 midpoint 四步长收敛均通过。因此当前 solver 可以作为工程数值基线使用。该工程门不等同于正常小脑生理验证，也不改变 SCA、TUS 或行为结论边界。
