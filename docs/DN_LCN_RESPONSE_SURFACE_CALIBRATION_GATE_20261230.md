# 小鼠外侧核三类细胞 response surface 与真实数据接入门

本文件把当前三个外侧核工程细胞群的 TUS response surface 定义为**待测量的校准对象**。它不把代理脑区、代理物种、相对 mV 声场或合成 transfer 当作真实参数。当前三类表均为空模板，状态保持 `blocked_missing_dn_cell_data`。

## 1. 三类对象与最小观测

| 工程对象 | 真实身份要求 | 最低记录 |
|---|---|---|
| `dn_excitatory_glutamatergic` | 递质/投射或记录后身份证据，明确位于 LCN | spontaneous firing、F-I、Rin、EPSC/IPSC、pre/during/post spike timing |
| `dn_inhibitory_local` | GABA/Gly 身份与局部投射证据，不能由 IPSC 单独命名 | 同上，并记录局部抑制输入的来源判据 |
| `dn_inhibitory_nucleo_olivary` | 逆行或等价投射证据指向 IO，不能由细胞大小代替 | 同上，并记录 PC、local、NO 输入的区分方法 |

细胞分类采用功能和投射证据的组合。Kebschull 等（Science 2020，DOI [10.1126/science.abd5059](https://doi.org/10.1126/science.abd5059)）显示小脑核细胞类型远多于三类降阶对象，因此三类对象是建模接口，不是完整细胞分类。

## 2. 每个 response-surface 数据点

一个数据点必须绑定一个动物、一个细胞、一个冻结的刺激协议和一个基线状态。最小字段已经写入 `assets/calibration/dn_tus/*_response_surface_manifest.json`，重点包括：

- 物理输入：脑内或明确测量位置的 `pressure_peak_kpa`、压力定义、载频、PRF、占空比、脉宽、train 时长、间隔和相位。
- 状态条件：物种、品系、年龄、性别、麻醉/清醒、脑片或在体制备、温度、细胞身份方法和 `baseline_state_id`。
- 结果窗口：刺激前、刺激中、刺激后放电率，ISI-CV、锁相、burst、pause、反跳峰值、反跳延迟和恢复时间。
- 质控：温升时间序列、记录模式、串联电阻、液接修正、声学标定文件哈希、原始波形哈希和分析版本。

没有共同时间轴的 EPSC/IPSC 不能补写为同步输入。一个细胞的多个片段不能作为多个动物。每个数据点必须保留原始文件哈希和盲码关系。

## 3. surface 的形式与许可范围

对每个细胞群分别估计条件分布

\[
P(Y_{pre},Y_{during},Y_{post},CV,lock,pause\mid
 PNP,f_c,PRF,DC,T,baseline,cell\ identity),
\]

其中 `Y` 是预先冻结的读出向量。模型先使用 M0 零效应参考和 M1 conductance-LIF。只有在动物级留出数据上，M2 AdEx 同时改善主要读出和至少一个独立次要读出，且参数恢复、敏感性和不确定性门通过，才允许升级复杂度。该选择规则沿用 `docs/MODEL_HIERARCHY_AND_CALIBRATION.md`，不以平均放电率单独验收。

只允许在同物种、同脑区、同细胞身份、同制备、同温度和同声学定义的已观测联合空间内做局部插值。必须先检查凸包、局部邻域重复和误差范围。禁止把每个变量的独立最小/最大值拼成未观测的笛卡尔盒，禁止外推到未覆盖压力、PRF、占空比或病程。

当前 `load_dn_response_surface()` 已对三类文件执行独立路径、单位、哈希、身份、来源和凸包门检查。`template_only` 文件可以被读取用于接口测试，但不能被正式 adapter、candidate registry 或 calibrated network 使用。

## 4. 真实数据接入顺序

1. **身份门**：先核对亚型、年龄、病程、性别、核团定位和记录后细胞身份。身份不全时只进入 metadata audit。
2. **基线门**：在同一制备下先取得健康和 SCA 的 spontaneous、F-I、Rin、ISI-CV、CV2、暂停和输入事件统计。SCA 亚型不明时仍保持 `SCA_unspecified`。
3. **突触来源门**：分别测量 PC-evoked IPSC、local IPSC、MF-EPSC，保留钳制电位、驱动力、串联电阻、空间钳制和检测阈值。PC→DN 的强收敛和时序作用可参考 Person & Raman 2012（DOI [10.1038/nature10732](https://doi.org/10.1038/nature10732)），但其结果不能直接替代当前年龄和亚型数据。
4. **声学门**：在实际换能器、耦合和颅骨条件下取得绝对压力、三维个体场、PNP、温升和恢复曲线。相对 mV 场图不得换算为 Pa。ITRUSST 报告规范（Martin 等 2024，DOI [10.1016/j.brs.2024.04.013](https://doi.org/10.1016/j.brs.2024.04.013)）用于区分自由场、脑内靶点和脑内空间峰值。
5. **竞争路线门**：同一输入条件下保留 direct-LCN、auditory/sensory、off-focus、thermal 和 sham。听觉控制必须主动匹配，不能由没有听觉反应直接推断 direct 路线。Sato 等 2018（DOI [10.1016/j.neuron.2018.05.009](https://doi.org/10.1016/j.neuron.2018.05.009)）和 Guo 等 2018（DOI [10.1016/j.neuron.2018.04.036](https://doi.org/10.1016/j.neuron.2018.04.036)）支持把听觉混杂作为必须区分的竞争解释。
6. **动物级留出门**：按动物而不是细胞拆分训练、校准和最终留出。模型结构、预处理、指标、随机种子和排除规则在揭盲前冻结。
7. **升级门**：只有三类 response surface 都有直接实验来源，且独立留出、参数可辨识性、声学和温升质控同时通过，才允许 `candidate_ready`。在此之前保持 `blocked_hypothesis_only` 或 `blocked_missing_dn_cell_data`。

## 5. 当前状态和可否定条件

- 当前三个 surface 文件为空模板，不能产生生物学预测。
- 代理文献只能支持候选机制和对照设计，不能填充 LCN 细胞数值。
- 如果不同机制在同一留出数据上等效，机制归因保持不可辨识，优先增加能区分它们的 PC/local/MF 输入钳制或听觉匹配实验。
- 如果 direct、sensory 和 off-focus 路线在独立对照下都能产生相同读出，停止 direct-LCN 确定性归因。
- 如果热匹配对照复制了全部变化，thermal 路线保留为竞争解释，不能把剩余变化自动称为机械通道效应。

因此，当前三类 response model 的决定为 **Revise / hypothesis-only / blocked**。代码可以继续做接口和数值回归，不能把 synthetic transfer 写成 SCA 机制、TUS 剂量或治疗效果。
