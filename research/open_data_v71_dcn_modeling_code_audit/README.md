# DN 生物机制与开源计算模型证据审计

检索截止：2026-09-23。状态：生理先验与源码参数可用；直接 DN 超声机制仍未识别。

本轮审计纳入 15 项生物实验来源、5 个公开代码仓库，抽取 93 条带单位、文件位置、commit 和 SHA-256 的参数记录。代码来源主要属于两个模型谱系；派生版本不能算作独立生物重复。这里完成了静态代码审计和参数比较，尚未运行第三方模型复现实验。

结论是：**有真实 DCN/LCN 生理实验和明确参数化模型，可以支持本项目的正常细胞基础、竞争机制和零超声基准。它们尚不能证明当前三类 DN 细胞的超声增强、抑制、双相参数窗真实有效。**

## 1. 生物实验能支持什么

齿状核属于深部小脑核（DCN），啮齿动物外侧小脑核（LCN）提供更接近的解剖对应。DCN 池化记录、其他小脑核记录、幼龄小鼠和成年大鼠仍须区分。按相似功能选参考细胞时，细胞递质、投射目标、放电表型、通道和制备条件，比“同样参与运动控制”更有解释力。

| 原始实验 | 可以支持的设置 | 不支持的外推 |
|---|---|---|
| [Raman et al., 2000](https://doi.org/10.1523/JNEUROSCI.20-24-09004.2000)：分离的小鼠小脑核细胞电流/电压钳 | 内源性约 20 Hz 自主放电；小电流可使放电增减；阳离子背景电流与钙依赖钾电流参与 | 不能将电流注入响应换算成超声压力响应 |
| [Alviña & Khodakhah, 2008](https://doi.org/10.1113/jphysiol.2007.148197)：幼龄大鼠 DCN 药理实验 | N 型钙通道与 SK 耦合；减少 SK 激活可增加放电和 burst | 不直接给出成年 DN 的超声诱导 SK 增量；[2016 发育研究](https://doi.org/10.1016/j.neuroscience.2016.02.031)要求保留年龄依赖 |
| [Alviña et al., 2009](https://doi.org/10.1016/j.neuroscience.2008.09.052)：T 型通道阻断 | CaT 参与强超极化后的反跳 | 反跳不等于兴奋后的 AHP；[2008 反证研究](https://doi.org/10.1038/nn.2195)显示生理条件下反跳未必常见 |
| [Feng et al., 2013](https://doi.org/10.1007/s12311-013-0476-9)：dynamic clamp 与模型 | SK 可改变同步抑制输入到输出放电的增益 | 该研究内的模型和实验不能再计为两次独立验证 |
| [Uusisaari et al., 2007](https://doi.org/10.1152/jn.00974.2006)：GAD67-GFP 与膜片钳 | GABA 阳性细胞与大型非 GABA 细胞的频率、适应和反跳不同 | GAD 阳性不能直接等同于 IO 投射，也不能同时给 NO 和 local 两类赋值 |
| [Najac & Raman, 2015](https://doi.org/10.1523/JNEUROSCI.3583-14.2015)：IO 逆行标记的核橄榄细胞 | NO 细胞的最大放电范围约 70 spikes/s，PC 诱发 IPSC 衰减约 25 ms；大型输出细胞分别约 400 spikes/s、2 ms | 这是幼龄小鼠、非超声实验；IPSC 衰减时间不能直接填入 alpha 突触的 tau |
| [Uusisaari & Knöpfel, 2008](https://doi.org/10.1016/j.neuroscience.2008.07.060)：GABA 突触及 TTX | 不同类型的抑制动力学不同；所测条件下局部 GABA 连接弱或稀疏 | 不支持为了得到抑制结果而强行增大 local-DN-I 权重；也不证明 tonic GABA |
| [GlyT2+ LCN 细胞研究](https://doi.org/10.1007/s12311-009-0137-1) | LCN 抑制细胞存在多种电生理/投射表型 | 不能将“没有 IO 投射标签的全部抑制细胞”视为均一 local 细胞 |
| [Wu & Raman, 2017](https://doi.org/10.1113/JP274321)：突触测量与 dynamic clamp | AMPA 约 1 nS/1 ms、NMDA 约 0.6 nS/7 ms；PC 抑制的同步性可促进兴奋输入引发放电 | PC 输入同步性没有固定的抑制方向，必须保留时序竞争解释 |

上表主要依据已核验的 PubMed 摘要，不将摘要当作原始 trace。部分 PMC 全文接口返回 500，替代页面返回 HTTP 200 但内容是验证码；已明确记录为访问失败或挑战页。这些状态不能被解释为没有数据。

**超声作用的补充证据来自非 DN 系统：**

- [Yoo et al., 2022, Nature Communications](https://doi.org/10.1038/s41467-022-28040-1)：培养小鼠皮层细胞的机械敏感钙进入及通道放大可产生超声兴奋，具有药理/遗传干预。支持可检验的机械兴奋路线，但原实验的逐渐钙积累不能直接验证本项目“快速电导”的时间常数。
- [Kubanek et al., 2016, Scientific Reports](https://doi.org/10.1038/srep24170)：表达特定通道的 Xenopus 卵母细胞中，超声可改变 K2P 和钠通道电流。该实验声频与本项目不同，不能迁移剂量窗。
- [Sorum et al., 2021, PNAS](https://doi.org/10.1073/pnas.2006980118)：超声经脂膜激活 TRAAK 钾通道，包含单通道和表达该通道的神经元实验。
- [Sorum et al., 2024, Nature Communications](https://doi.org/10.1038/s41467-024-47208-5)：量化 TRAAK/TREK 的张力敏感性，并展示超声提高膜张力、激活 TRAAK/MscS。张力单位 mN/m 不能直接换成组织中的声压 kPa。

这四篇已获取可核验全文。**机械敏感 K2P、钙激活 SK/AHP、PC 的突触 GABA、extrasynaptic tonic GABA 是四种不同机制。** 本轮没有找到能让当前 DN 超声 tonic-GABA 项成为已证实机制的材料。针对 tonic-GABA 的检索命中了异位 alpha6 表达后在海马 CA1 测量的实验，已排除其作为原生 DN 证据。

## 2. 哪些公开模型具有明确参数

| 模型/代码 | 具体实现 | 本项目最适合的用途 | 许可与复现状态 |
|---|---|---|---|
| [Steuber et al., ModelDB 136175](https://modeldb.science/136175) | GENESIS 多室 DCN；NaF、NaP、fKdr、sKdr、SK、CaHVA、CaT、HCN、背景阳离子电流及 AMPA/NMDA/GABA | 通道结构、AHP、反跳、抑制输入的机制参考 | 仓库中未发现明确代码许可证；仅作来源审计，尚未运行 |
| [Sudhakar et al., ModelDB 185513](https://modeldb.science/185513) | NEURON 版本，真实形态结构、NMODL 通道和 PC 暂停输入 | 研究 PC 输入时序怎样改变 DCN 的 rate 与 spike timing | Steuber 派生；论文 CC BY 不自动覆盖独立代码，尚未运行 |
| [Geminiani et al., ModelDB 262456](https://modeldb.science/262456) | E-GLIF NEST C++，配套论文给出不同小脑细胞参数 | 与本项目简化模型做基础表型比较 | C++ 头部 GPL-2.0-or-later；需要适配编译环境，尚未运行 |
| [DBBS cerebellar-models](https://github.com/dbbs-lab/cerebellar-models) | 可读 YAML、NESTML，明确 dcn_p/dcn_i 及 PC/MF/IO 连接 | 提取有来源的参数、连接和命名规则 | 仓库 AGPL-3.0；当前核验 commit 固定，尚未运行 |
| [Open Source Brain CerebellarNucleusNeuron](https://github.com/OpenSourceBrain/CerebellarNucleusNeuron) | GENESIS、NEURON、NeuroML2 的同源实现 | 方程、单位和可移植性比较 | 未发现明确仓库许可证；NeuroML2 README 明示开发/GHK 测试状态 |

本轮代码固定 commit：

```text
ModelDB 136175  63ce4441d65342c8fa1cdc69a132a142cb5ad953
ModelDB 185513  9380c9abbdd658e4d480e42d617b5bf46de93062
ModelDB 262456  d8e86aa28bb574d2fcf4e6434dd31c265ab08450
DBBS           c9176bff373b3aba2c179f3dbcd816699c53e116
OSB            68457e1841367ded16f24369bb2acdaf324088ae
```

### 多室模型的实际数值

Steuber 发布版本的 `cn_const.g` 给出以下参数。所列反跳电导属于其默认 Neuron 3，其他模型细胞可用不同值。

| 参数 | 归一化数值 |
|---|---:|
| 比膜电容 | 1.57 μF/cm² |
| 胞内轴向电阻率 | 235.3 Ω·cm |
| 漏电反转电位 | −66 mV |
| 钾反转电位 | −90 mV |
| 胞体 NaF 电导密度 | 25 mS/cm² |
| 胞体快速/慢速 Kdr | 15 / 12.5 mS/cm² |
| 胞体 SK 电导密度 | 0.22 mS/cm² |
| 胞体 NaP / HCN / CaT | 0.8 / 0.2 / 0.15 mS/cm² |
| 钙池衰减时间 | 70 ms |
| GABA 反转电位 | −80 mV |
| GABA 上升/下降时间常数 | 0.93 / 13.6 ms |

NEURON 的 Sudhakar `model2_params_lowgain.hoc` 同样具有 1.57 μF/cm²、235.3 Ω·cm 和 0.22 mS/cm² 的 SK 参数，但采用不同的 CaLVA 实现和 GABA 动力学。该文件在 32°C 的设定下，GABA 衰减为 2.1 ms，反转电位为 −75 mV，所抽取 GABA 峰值参数为 1.17 nS。

代码中的 `GCaLVAs` 虽有数值，其 `CaL` 消费位置被注释；实际运行路径插入 `CaLVA`，使用单位为 cm/s 的 permeability。审计因此不把该闲置参数当作有效通道电导。

这些数值说明模型确有机制参数，但 **mS/cm² 不能直接写入本项目 nS 参数**。需要膜面积、有效室缩并和表型拟合；钙浓度状态的单位与定义也必须一致。

### E-GLIF 参数与本项目的对照

以下来源值来自 [2019 论文表 2/3](https://doi.org/10.3389/fncom.2019.00035)及固定 DBBS 源码。`tau_syn2` 来自 DBBS 配置。当前项目值同时核对 YAML 和候选参数资产覆盖；这不是对每个历史 run 的运行时参数重建。

| 参数 | 来源大型输出细胞 | 当前 DN_E | 来源 GAD+ 简化细胞 | 当前 DN_I_NO |
|---|---:|---:|---:|---:|
| C_m，pF | 142 | 142 | 56 | 56 |
| tau_m，ms | 33 | 20 | 56 | 56 |
| E_L，mV | −45 | −65 | −40 | −40 |
| V_th，mV | −36 | −46 | −39 | −39 |
| V_reset，mV | −55 | −68 | −55 | −55 |
| I_e，pA | 75.385 | 183，参数资产覆盖 | 2.384 | −9，参数资产覆盖 |
| tau_syn2，ms | 0.7 | 2.5 | 1.14 | 1.14 |

这里有可以定位的参数相似性，但不能据此声称本项目所有值都由实验直接测定。`I_e`、适应系数和重置值包含拟合/建模选择；本项目 DN_E 已有明显重标定。三种细胞中，**DN_I_local 尚没有从这些来源获得独立参数桥接**。

## 3. 本轮发现的优先审计点

1. **亚型命名存在冲突。** 2019 论文 `DCNnL` 为大型非 GABA 细胞，`DCNp` 为 GAD 阳性；现在 DBBS 的 `dcn_p` 却表示 excitatory，`dcn_i` 表示 inhibitory/IO-feedback。必须按递质、投射和表型映射。
2. **NO 抑制动力学需要重新核对。** 当前 NO 的 `tau_syn2=1.14 ms`、local 的 `tau_syn2=25 ms`，而投射标记实验提示 NO 的 IPSC 衰减约 25 ms。这是身份/波形复核信号，不能直接断言参数写反，更不能交换两个数。alpha 核的时间常数并非单指数 IPSC 衰减常数，应先生成标准 IPSC 波形再比较。
3. **原始 E-GLIF 与本项目并非相同方程。** 固定上游 NESTML 与原始 C++ 的膜项包含正号 `(V−E_L)/tau_m`；本项目使用负号并加入 Ca/AHP。即使参数名字相同，已拟合参数的工作点和动态含义也不同。需重新验证正常表型，不应直接覆盖主模型。
4. **抑制途径应拆开比较。** SK/AHP 支持适应，CaT/NaP/HCN 支持条件性反跳，K2P 有非 DN 超声机械激活依据，PC 突触 GABA 有真实小脑核依据。tonic GABA 和胶质机制仍须单独验证。
5. **来源可读不代表完成复现。** ModelDB 输入 `.dat` 在 Sudhakar README 中明确为合成 PC/MF spike trains；它们不是实验数据。公开代码也不自动等于许可允许直接纳入项目。

冻结的 normal V2 scaffold、参数、核心机制代码未在本轮改动。新增资料作为 evidence/readiness 的先验审计附件，不能改变 direct-DN、混杂排除和 formal promotion 的判定。

## 4. 可以据此立即开展的机制研究

应首先完成零超声正常细胞验证：自主放电、f–I、spike-frequency adaptation、AHP、强/弱超极化后的反跳、PC 同步与异步输入、NO 慢 IPSC 累积。比较须按准备条件和动物年龄分层，不把不同论文范围合并成一组统一“真实值”。

对 DN_E，使用多室模型检验通道机制，再约束现有简化模型的输出表型。对 DN_I_NO，优先使用 IO 逆行标记研究建立独立验证基准。对 DN_I_local，继续寻找身份和投射得到确认的原始记录，并保持参数范围而非强制赋值。

超声层保留机械兴奋、机械 K2P、Ca/SK 适应、PC/感觉输入和 tonic GABA 的竞争假设。先比较它们能否解释时程、burst、AHP 和反跳，再讨论方向。没有 DN 本地超声剂量—膜响应数据时，不优化正式的直接 DN 参数窗。

正式状态维持：

```text
identified_dn_ultrasound_mechanisms = []
direct_DN_optimization_allowed = false
formal_candidate_promotion_allowed = false
```

## 5. 文件与复跑

- `derived/dcn_modeling_code_evidence.json`：生物/代码证据、限制、许可、原始来源 hash 和主模型冻结 hash。
- `derived/dcn_source_parameters.csv`：93 条参数、单位、源码行号、固定 commit 链接。
- `derived/project_parameter_comparison.csv`：38 条来源与现有两类参数比较，区分 YAML 与覆盖资产。
- `metadata/evidence_contract.json`：纳入来源、排除原因、允许/禁止用途。
- `raw/` 与 `metadata/`：59 次检索/下载的原始响应与访问记录，包括错误和挑战页。

离线重新审计：

```bash
.venv/bin/dnsca research audit-dcn-modeling-code \
  --output-dir research/open_data_v71_dcn_modeling_code_audit/derived
```

该命令验证已归档来源 hash、抽取参数并写报告，不修改主模型、不下载新文件。`scripts/research/fetch_dcn_model_sources.py` 可归档后续公开来源；每个 source ID 与 URL 固定，不能用新响应覆盖旧证据。后续更新使用新 ID，并重新审核纳入合同。

本轮定向验证为 **24 passed**，覆盖单位换算、有效通道参数、源码行号、亚型映射、hash 篡改拒绝、许可证/挑战页区分、新 CLI 和原有 DN/LCN/readiness 阻塞语义。六个冻结文件与接入前 hash 一致。本轮未运行全量测试，也未执行第三方模型的生物学复现；软件审计通过不能替代这些工作。
