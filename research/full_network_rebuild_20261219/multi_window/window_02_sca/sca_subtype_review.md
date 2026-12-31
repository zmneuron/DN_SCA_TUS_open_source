# SCA 亚型、病程与外侧核条件匹配审查

## 状态边界

本审查读取了主窗口 cycle-17 的 `decision_status_20261228.md`、`final_audit.md`、cycle-16/17 参数证据矩阵和当前分支的公开 SCA1 只读分析。窗口一交接文件在本次审查启动时尚未生成，随后已生成并读取
`research/full_network_rebuild_20261219/multi_window/handoff/window_01_to_main.md`。
窗口一确认 `Golgi_L` 入度为 0、端口统计不是实测 EPSC/IPSC、M3 未实现，且不建议整合核心代码修改。这些信息与本窗口结论一致。当前全局边界仍为

```text
SCA_unspecified
real_samples=0
animal_count=0
biological_validation=false
```

下面的亚型比较用于选择需要补测的对象和建立竞争假设。它不把任何公开疾病数据映射成当前
`Lat_E_L`、`Lat_I_local_L` 或 `Lat_I_NO_L` 的电导，也不把转录组倍数转换为突触权重。

## 逐亚型比较

| 模型 | 基因型/常见小鼠模型 | 年龄与病程窗口 | 小脑皮层和 Purkinje 细胞 | 深部核、外侧核和电生理 | 行为表型 | 与八月龄小鼠外侧核条件的匹配 |
|---|---|---|---|---|---|---|
| SCA1 | `ATXN1` 多聚谷氨酰胺扩增，常见 `Atxn1[82Q]` 或 Purkinje 细胞表达模型 | 公开数据中既有 12 周全小脑，也有年龄分层 DCN nuclei。不同线的运动障碍和细胞丢失时间不同 | PC 树突、突触和分子层标志随病程改变，晚期出现 PC 退行性改变。GSE211678 是 3 对 3 的全小脑表达比较，不是功能电生理 | GSE246183 及相关 SCA1 DCN 数据支持年龄依赖的细胞分布/表达趋势，但缺少投射确认、原始外侧核 spike、PC-evoked IPSC 和细胞级 F-I。现有审计还发现部分元数据冲突和方向随年龄翻转 | rotarod、beam、gait/ataxia 等常见小鼠运动异常，终点受线和年龄影响 | **低到中**。有年龄分层 DCN 资源，八月龄是否对应病程高峰未冻结，且没有外侧核身份解析的功能记录 |
| SCA2 | `ATXN2` CAG 扩增，常见 `Atxn2-CAG58`/Purkinje 细胞病理模型 | 许多模型先出现 PC 突触和内在兴奋性异常，随后出现 PC 退化。不同构建体的 2–12 月窗口不可互换 | PC 树突萎缩、mGluR1/EAAT4 和钙稳态异常常被报道，病程和表达细胞类型高度依赖构建体 | 深部核改变通常被描述为继发网络效应，当前资料没有同批八月龄小鼠外侧核的细胞身份、PC-evoked IPSC 或 MF-EPSC 原始读出 | 运动协调、步态、rotarod/beam 异常随病程出现 | **低**。八月龄可能落在不同构建体的不同阶段，缺少与本模型三类外侧核细胞一一对应的记录 |
| SCA3 | `ATXN3` CAG 扩增，常见 CMVMJD135、YACMJD84.2 或相近 polyQ 模型 | 许多线在 6–12 月出现明显运动异常和 PC/DCN 网络表型，但具体峰值随构建体、性别和表达谱改变 | PC simple-spike 规律性、树突和突触输入可异常，既有功能改变也有晚期细胞损失。SCA3 文献支持病理进展，而不是一个固定“PC-loss 百分比” | Mayoral-Palarz 等（2022, DOI `10.1242/dmm.049514`）和 Shakkottai 等（2011, DOI `10.1523/JNEUROSCI.2789-11.2011`）提供 SCA3/退行性小脑核放电或通路相关的相邻约束。当前公开桥接没有 SCA3 八月龄外侧核的 Lat_E/Lat_I_local/Lat_I_NO 身份、PC-evoked IPSC 峰值/电荷、局部 IPSC 或同动物 PC/MF 时间轴 | rotarod、beam、gait、步态变异和运动学习障碍常见 | **相对最接近深部核问题，但仍不匹配**。它适合作为低率/不规则性竞争先验，不能激活 SCA3 profile，也不能证明 PC→外侧核抑制损失 |
| SCA6 | `CACNA1A` CAG 扩增，晚发性通道病模型或 knock-in | 典型是较晚病程，许多小鼠在 8 月仍可能处于轻到中等功能阶段。模型间年龄不可直接拼接 | 主要是 PC 钙通道、树突电生理和输出调节异常，细胞丢失往往较轻或较晚 | 深部核多被视为网络输出受影响，缺少同条件外侧核三亚群原始 spike、PC-evoked IPSC 和局部抑制记录 | 迟发性 ataxia、步态和运动协调异常 | **年龄上可能匹配，机制上不匹配**。若实验读出强调 PC 内在兴奋性而不是外侧核突触，SCA6 可作为候选；当前实验目标是外侧核抑制/兴奋性，仍不能激活 |
| 其他 polyQ/遗传性 ataxia | SCA7、SCA17、SCA31、SCA36、FRDA/相关非 SCA 线等 | 病程、外周或视网膜表型、表达细胞和小脑选择性差异很大 | PC 病理可能存在，但不能把不同基因的相反病程和细胞特异性合并成一个 profile | 没有当前目标所需的八月龄小鼠外侧核三类身份解析、PC-evoked IPSC、local IPSC 和 MF-EPSC 联合资料 | 可有视网膜、认知、听觉、周围神经或运动表型，不能只用 ataxia 终点归并 | **不匹配/仅作排除项**。在亚型、构建体、病程和细胞身份冻结前不进入模型 |

## 与八月龄外侧核实验的匹配规则

要把模型称为“匹配”，至少需要同时满足以下条件：

1. 基因型和构建体已冻结，且年龄/病程与八月龄实验相同。
2. 核团明确为外侧核，细胞身份能区分谷氨酸能主细胞、局部 GABA 细胞和核-橄榄 GABA 细胞。
3. 有原始 spike train，能计算 firing rate、ISI-CV、CV2、长暂停和 burst fraction。
4. 同制备获得 PC-evoked IPSC、local IPSC、MF-EPSC、F-I 和 PC/MF 共同时间轴。
5. 数据按动物划分训练、校准和留出，而不是把细胞数当动物数。

当前没有一个亚型满足全部五项。SCA3 对深部核放电问题最有相邻价值，SCA1 有年龄分层 DCN 公开资源，SCA6 的八月龄年龄窗口可能更接近晚发病程。它们都不能替代目标实验，也不能打开正式 SCA profile。

## 文献和当前开源桥接

| 证据 | 适用范围 | 当前允许的使用 |
|---|---|---|
| Husson et al., 2014, J Neurosci, DOI `10.1523/JNEUROSCI.0401-14.2014` | PC 与小脑核局部抑制需要分开考虑 | 保留 PC→Lat_E 与 Lat_I_local→Lat_E 两条候选轴 |
| Telgkamp & Raman, 2002, J Neurosci, DOI `10.1523/JNEUROSCI.22-19-08447.2002` | PC 抑制的频率依赖/短时程特征 | 允许建立时序竞争模型，不能移植为 SCA 值 |
| Shakkottai et al., 2011, J Neurosci, DOI `10.1523/JNEUROSCI.2789-11.2011` | SCA3 相关 PC/小脑输出病理的相邻约束 | 只支持候选方向和需要记录规律性的判断 |
| Mayoral-Palarz et al., 2022, Disease Models & Mechanisms, DOI `10.1242/dmm.049514` | SCA3 小鼠小脑核/运动表型相邻证据 | 不映射为八月龄外侧核三类细胞参数 |
| Hourez et al., 2011, J Neurosci, DOI `10.1523/JNEUROSCI.0905-11.2011`; Hansen et al., 2013, HMG, DOI `10.1093/hmg/dds427`; Jayabal et al., 2016, Sci Rep, DOI `10.1038/srep29489` | SCA 亚型的 PC 内在/突触竞争方向 | 用于保持亚型分开，不能拼成统一 SCA profile |
| 当前公开 SCA1 DCN 资源（GSE211678/GSE246183 及 cycle v24–v31） | 年龄依赖表达和粗粒度核团身份 | 仅作公开邻近约束，功能电流和 TUS 参数仍缺失 |

## 文献审计字段

本表把当前窗口真正使用的文献和公开桥接逐项登记。`NR` 表示在本项目已读取的收据/源卡中没有可核验的原文分母，本窗口没有猜测动物数或细胞数。只有完成原文全文和补充材料复核后，才可以把 `NR` 换成分母。这样的缺失本身是阻止参数拟合的证据。

| 文献/来源 | DOI 或数据标识 | 原文位置/本窗口定位 | 动物数 | 细胞数 | 条件 | 定量结果或方向 | 可用范围 | 限制 |
|---|---|---|---|---|---|---|---|---|
| Husson et al. 2014 | `10.1523/JNEUROSCI.0401-14.2014` | Results/PC 与 cerebellar-nuclei inhibition；当前 cycle-17 文献映射 | NR | NR | 小脑核 PC 与局部抑制通路的生理研究，具体制备需原文复核 | 支持 PC 与局部核内抑制分开建模 | 正常连接类别和机制结构 | 没有 SCA 亚型、八月龄小鼠外侧核三亚群的 PSC 定量 |
| Telgkamp & Raman 2002 | `10.1523/JNEUROSCI.22-19-08447.2002` | Results/PC inhibition short-term dynamics；当前参数证据矩阵 | NR | NR | Purkinje 抑制频率依赖实验，制备和分母待全文回查 | 支持频率依赖、时序和短时程抑制竞争轴 | 可建立 timing/depression 接口 | 不能给 SCA PC-loss 百分比或 Lat_E IPSC |
| Shakkottai et al. 2011 | `10.1523/JNEUROSCI.2789-11.2011` | SCA3/退行性小脑输出相邻文献；cycle-16/17 设计映射 | NR | NR | 疾病模型的 PC/小脑输出功能与行为条件，精确构建体待原文回查 | 支持放电规律性和输出病理需要独立测量 | 约束低率/不规则性竞争方向 | 无目标层 PC→Lat_E IPSC、Lat_I 身份或 TUS transfer |
| Mayoral-Palarz et al. 2022 | `10.1242/dmm.049514` | Disease Models & Mechanisms 原文和当前 cycle-17 SCA3 邻近桥接 | NR | NR | SCA3 小鼠深部核/运动表型，年龄与构建体需原文确认 | 支持深部核输出可能异常和运动障碍 | 选择 SCA3 为相邻竞争模型 | 不能映射为八月龄小鼠外侧核三亚群均值 |
| Hourez et al. 2011 | `10.1523/JNEUROSCI.0905-11.2011` | SCA 亚型 PC intrinsic/synaptic competitor 文献 | NR | NR | 疾病模型 PC 内在/突触条件，具体线和年龄待全文回查 | 支持 intrinsic 方向必须独立于 PC-loss | 建立亚型分开和 intrinsic-only 候选 | 未提供当前目标层 F-I、PC/MF 时钟或 TUS |
| Hansen et al. 2013 | `10.1093/hmg/dds427` | SCA 亚型病程/PC 生理竞争文献 | NR | NR | 遗传模型，构建体和病程需原文回查 | 支持病程依赖而非单一共享方向 | 保留 age/course interaction | 不能把表达或行为均值换成电导 |
| Jayabal et al. 2016 | `10.1038/srep29489` | SCA 亚型 PC/小脑网络生理竞争文献 | NR | NR | 遗传模型，具体年龄和细胞计数待全文回查 | 支持不同亚型的内在和网络方向可分离 | 用于 subtype competitor prior | 不能替代外侧核身份解析和 PSC |
| GSE211678 | GEO accession | v24 `SCA1_DISEASE_STATE_ASSESSMENT_ZH.md` | 3 SCA1 + 3 WT 样本（全小脑，公开元数据） | 非细胞级功能记录 | 12 周全小脑表达比较 | 预设表达方向可用作 disease-state prior | 约束 SCA1 全小脑方向 | 不是 DN/CN 解析，也不是电生理 |
| GSE246183 | GEO accession | v25–v31 SCA1 DCN nuclei/cell-distribution audits | 元数据存在冲突，动物级分母按当前审计不可直接升级 | 细胞/核团分布可用，功能细胞数 NR | 年龄分层 SCA1/WT DCN 资源 | 支持年龄依赖方向翻转和粗粒度身份候选 | 组成和年龄竞争解释 | 无投射验证、PSC、F-I、TUS response |
| GSE160471 | GEO accession | cycle-17 `open_data_dn_inhibitory_identity_bridge_01` | 动物级功能分母 NR | 正常抑制性细胞矩阵可审计 | 正常小鼠小脑核身份候选 | 支持 i1/i2/i3 类别存在和跨核分布 | 仅作身份候选 | 不能把类别直接命名 Lat_I_local/Lat_I_NO 或导出电导 |
| 正常 PC–DCN bridge | v12 public PC–DCN pair dataset | cycle-17 `open_data_normal_pc_dcn_bridge_01` | 大鼠麻醉配对资料，动物数需原始记录核查 | 24 个配对，18 个短潜伏期负向配对 | 无超声，正常 PC–DCN 配对 | 0–5 ms 连接窗口和正常抑制符号先验 | 支持 PC→核边的正常符号/短时延 | 不能映射八月龄小鼠、SCA 或 TUS 参数 |

该表的 `NR` 项不允许进入正式拟合。主窗口若要升级任何一行，应先补齐原文位置、动物/细胞分母、制备温度、核团和身份信息，并通过动物级留出。

## 结论

本窗口不建议激活任何 SCA profile。SCA3 可作为“深部核低率/不规则性”的竞争假设，SCA1 可作为年龄依赖 DCN 细胞组成变化的竞争假设，SCA6 可作为 PC 内在通道病竞争假设。它们都不能证明 PC-loss，更不能替代八月龄外侧核的身份解析记录。
