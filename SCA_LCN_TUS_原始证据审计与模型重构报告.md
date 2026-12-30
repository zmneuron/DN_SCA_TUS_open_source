# SCA 小鼠小脑外侧核双向经颅聚焦超声调控：原始证据审计与计算模型重构报告

**审计日：2026-12-29｜版本：v1.0（证据约束的研究设计，非疗效评价）**

## 0. 执行摘要与声明

- **当前研究的真实动物数据为零，SCA 亚型未指定。** 工程模型据用户描述为 conductance-LIF，超声由 `CellTypeTransfer` 变换为 signed current。未获得模型文件，不能确认代码内部实现、默认值、连接实际数、单元测试和运行结果。既有计算输出不能被称为真实 SCA 病理、真实剂量响应、治疗效果或已经鉴定的分子机制。
- 已读取用户本轮上传的超声参数数据.zip（含15个文件），核查换能器实物和报告照片、参数标签、坐标/场图、原始网格和颅骨扫描表，并复算相对输出。未提供水听器复灵敏度和原始波形、个体脑内压力、完整空间配准和热记录；也未提供模型源码。具体结果见第2节。
- 已发现小鼠 LCN 定位的 TUS 原始研究（如 Baek 2018/2020），主要为卒中、MEP、皮层脑电及行为终点；不等于直接、细胞型特异的 LCN 调控。2026 年人类小脑研究同样不能确认齿状核是生理效应唯一来源。未检索到能为 SCA 小鼠 Lat_E、Lat_I_local、Lat_I_NO 同时建立经过声学校准的剂量—时间响应面的原始研究。此为本轮检索结论，并非证明该证据永不存在。
- 最重要的改造不是用四个新的增益取代一个旧增益，而是把声学暴露、机械转导、细胞状态、突触回路及感觉/热混杂分为可独立测量、可关闭、可辨识的层级。**目前只能开放 hypothesis-only；所有生物剂量预测和优化均 blocked。**

### 0.1 证据等级与提取规则

本报告对**单条结论**分级，并不按期刊等级给整篇论文打分。

| 等级 | 与目标问题的对应关系 | 可用于 |
|---|---|---|
| A | 指定 SCA 基因型、鼠龄的小鼠 LCN，经局部声学标定且身份鉴定到相应细胞的因果性 TUS 实验 | 定量拟合及验证；本轮未发现 |
| B-R | 小鼠 LCN 或深核相关区域的细胞生理、分子、投射及连接原始证据；非 TUS 或不能解析 TUS 机制；标注具体取样核团 | 限定回路结构、条件特异的生理先验 |
| B-T | 小鼠 LCN 或 DCN 靶向 TUS，只有区域或远端、行为等读出；不证明局部特异性 | 声学、靶向及实验设计先验 |
| C | 小鼠其他脑区、同种动物但不同细胞或其他物种的原始机制/混杂研究；非目标核 | 候选机制、对照及先验假设，不作 LCN 定量参数 |
| D | 物理/膜片实验、理论、数值模型、跨尺度外推，或预印本证据 | 工程验证或 hypothesis-only |
| U | 缺失、无法识别、未验证 | blocked；不得填默认生物值 |
| STD | 方法报告规范而非原始机制论文 | 方法和报告规范 |

字段中的 **NR** 表示在已核查的来源位置未找到（不等于论文全文绝对未报道）；**NA** 不适用；**UA** 指未取得足以核查该字段的正文或补充材料；**H** 是待验证假设。样本单位应区分动物、切片、细胞、神经单位、树突、重复试次及膜片，不相互替换。所有原文剂量均保持作者原始定义和单位（自由场/颅骨后/估算靶区；P+、PNP、I_SPPA、I_SPTA）；不得以算出的近似值填充未报告的实测值。温升估算与测量分列，统计量 SD/SEM 不混用。

### 0.2 检索框架

以用户列出的种子研究为起点，检索 PubMed/PMC、出版社全文及可访问原始 PDF；采用前后相关引文追踪、题名/DOI 反查和交叉脑区机制检索。代表性检索组合：

- (lateral cerebellar nucleus OR dentate nucleus OR deep cerebellar nuclei) AND (focused ultrasound OR transcranial ultrasound) AND (mouse OR mice)
- (cerebellar nuclei OR Purkinje) AND (nucleo-olivary OR local inhibitory OR mossy fiber OR synchrony)
- (ultrasound neuromodulation) AND (Piezo1 OR TRP OR TRAAK OR TREK OR K2P OR membrane tension OR astrocyte OR tonic GABA OR cochlea)
- (spinocerebellar ataxia) AND (mouse OR mice) AND (deep cerebellar nuclei OR Purkinje OR inferior olive) AND (firing OR intrinsic excitability)
- hydrophone calibration, skull transmission, thermal, smooth envelope, active sham 等方法词。

纳入原始实验；对方法规范、预印本、跨物种代理分别标注。优先同物种同脑区和身份鉴定，再考虑分子与膜片层生物机制。未进行穷尽式数据库导出、注册检索方案、双人独立筛选、重复消除计数、完整风险偏倚评估或荟萃分析；因此本报告是**系统化定向原始证据审计，不是完成了 PRISMA 的系统综述**。原文定位通过各研究卡片的 Fig./Methods/Results/Abstract；无法获得精确位置时明确标注，不编图号。下文链接指向论文 DOI 或通行原文，供复核。

## 1. 研究问题重写与可证伪主要终点

**核心问题：** 在确定基因型、病程和行为状态的 SCA 小鼠中，脑内个体化声学暴露是否使 LCN 不同身份细胞产生可重复、具有时间依赖性的电导或突触输入变化？这些变化是否能与温升、听觉/体感输入及偏焦的小脑皮层调控区分？若发生双向输出变化，哪种机制或机制组合最能解释该变化，并能预测未参与拟合的独立动物数据？

建议不预定义“低压兴奋、高压抑制”或“E 激活、I 抑制”。双向至少区分：
1. 同一身份细胞、同一初始状态不同物理暴露下方向转换；
2. 同一声学条件下不同身份或不同初始状态的响应方向差异；
3. 刺激期和刺激后方向转换；
4. 细胞直效与完整回路净效应方向相反。

主要终点：目标细胞对去伪迹后固定观察窗的放电率差、时间分辨 PSTH、相对脉冲包络相位锁定、ISI-CV/CV2、burst/pause、AP/AHP、阈电流及 I–F、rebound 与恢复时间；同步记录 PC simple/complex spikes、LCN 三类细胞、IO 以及丘脑输出，条件可行时记录 MF 或上游代理。病理基线与刺激效应分开拟合。若数据仅是 LFP、行为、EMG、MEP、Ca 信号，不能代替细胞型动作电位或确认机制。

## 2. 用户超声资料审查（原始附件核验）

附件：`超声参数数据.zip`，SHA-256 `f10ad0f70b879c79e8a7c11f301f98faed154ecefba1d034cd77441562f92d09`。15 个实际文件，含 4 张换能器/厂检照片、3 张参数与坐标 PNG、3 张场及装置 JPG、2 份文字整理说明、2 个独立 XLS、1 个汇总 XLSX（合计15项；原始压缩包目录核验以实际文件清单为准）。核查以原始表及照片为优先，中文说明作为转录而非额外实验。未改变原始文件。

### 2.1 换能器及标称刺激参数

| 资料原位 | 核验结果 | 证据性质与用途 |
|---|---|---|
| 实物及包装照片；Olympus 厂检报告；两份 TXT |  名义0.50 MHz；V318 系列，包装 V318-SU-F0.78IN-PTF，序列号1229912（包装与文字整理）；元件0.75 in（19.05 mm） | 频率与几何先验；厂检型号细节以原厂证书复核 |
| 厂检 SPECTRUM MEASURANDS | 中心、峰频均0.48 MHz；−6 dB相对带宽83.13%；按中心对称近似约0.28–0.68 MHz | 门控脉冲回波的双程频谱，非本驱动链单程发射频响；带宽边界未直接读出 |
| 厂检 FOCAL LENGTH / WATER PATH | 标称0.78 in=19.81 mm；报告0.841 in=21.36 mm，差1.55 mm；F#栏0.5与几何计算约1.04–1.12不一致 | 标称焦距先验，不可等同配准后的脑中深度。须厂家核实有效孔径、焦距定义、F# |
| 厂检测试条件 | Panametrics 5052CD00546、LeCroy LT342、500 Ω阻尼、接收增益40 dB与衰减30 dB；钢球回波检测；−14/−20/−40dB波形持续时间6.080/7.680/19.960 μs（TXT转录） | 非当前水听器校准或TUS脉宽。TXT的“78 IN”“50 IN”有小数点疑义；照片可见“.78 IN”“ .50 IN”迹象，以证书为准 |
| `8a1198372316809ba34a88a3b004d393.png`、`9e0dc4eef5807929fe138f2c802c23a0.png` | 中心频率0.5 MHz、PRF 1 kHz、刺激间隔5 s、刺激时长300 ms、突发音宽度0.5 ms、标注 I_SPTA 640 mW/cm² | 刺激**设置标签**，非实测波形或经验证剂量。理想矩形 DC=50%，单train 300个周期、累计开通150 ms；5 s是起始间隔还是静息间隔未知。640 mW/cm²不得录入校准剂量字段 |
| `齿状核坐标.png` | AP −6.0 mm、ML −2.2 mm、DV −3.75 mm | 候选定位标签。无参考零点、脑图谱版本、鼠龄、入射几何和组织学验证；不可视为已证实LCN命中 |
| `探头示意图.jpg` | 头上探头/耦合示意 | 非尺度图，无耳蜗及皮层定量暴露、配准矩阵 |

特别注意：若假定理想矩形、刺激train内时间平均且0.64 W/cm²确为实测 I_SPTA，则 I_SPPA=1.28 W/cm²；若使用全重复周期时间平均则不同。但这两项条件**均未核实**，所以只保留原标签作为 `reported_unverified_intensity`，不创建任何绝对压力或强度记录。750 mV标签为输入设置；功放“400”可能是型号/档位，无法推定倍率、实际探头端电压、功率或阻抗。

### 2.2 二维声场矩阵逐项复算

| 原始位置 | 维度与数值范围 | 最大值所在原始单元格与图标签 | 仅同图幅值代理计数 |
|---|---|---|---|
| `xy.xls`, Sheet1；汇总 `25.10.1声场分布xy` B2:R18 | 17×17=289点；5.30–75.19 mV；两个版本逐元素一致 | 矩阵第9行第9列，汇总J10；`xy.jpg` 标0.5 MHz z=21 mm | ≥峰值×0.708：24点；≥峰值×0.501：48点 |
| `xz.xls`, Sheet1；汇总 `25.10.1声场分布xz` C2:S57 | 56×17=952点；5.30–65.38 mV；两个版本逐元素一致 | 矩阵第6行第9列，汇总K7；`xz.jpg` 标0.5 MHz y=0 mm | ≥峰值×0.708：61点；≥峰值×0.501：142点 |

两表共有标签“18mm”“400功放”“老探头”“输入750mV”。归一化可暂定义为每张矩阵 U/U_max，作为 `field_shape_prior` 的**相对 mV 形状**，计数不是物理面积、压力阈值面积或体积。图的轴显示网格索引，切面标签虽给出 z=21 mm/y=0 mm，但没有 xy/xz 各自的物理网格步长、共同原点和方向变换。xz亮区靠前边缘，轴向覆盖可能截断。两张矩阵最大值不同（75.19 vs 65.38 mV），不可自动拼成同一压力体。5.30 mV下限成因未明（背景/量程/真实幅值），不自动扣除。若确认线性幅值的同增益测量，可进一步把这些相对计数称为幅值−3/−6 dB阈值的网格计数；仍不能给出 mm³、脑内峰压、相位、耳蜗暴露或 LCN 覆盖率。

### 2.3 颅骨扫描：位置而非骨厚度

`超声声场分布.xlsx` → `25.9.30颅骨衰减`。无骨 E 列、有骨 L 列；D/K列明确“出准直器”位置，0–5.5 mm，每步0.5 mm；C/J列47–52.5，记录的探头位置为44.2 mm，完整坐标系统未定义。因此0.5 mm**只能归属这条一维扫描**，不能赋给两个二维扫场，更不能解释为不同骨厚度。F5:F11还有部分无骨重复/第二列，具体重复关系未知。保留缺测而不补零。

| 出准直器位置 mm | 无骨 E列输出 | 有骨 L列输出 | 有骨/无骨（相对读数） |
|---:|---:|---:|---:|
| 0 | 11.49 | NR | NR |
| 0.5 | 52.13 | 42.41 | 0.8135 |
| 1 | 54.78 | 49.47 | 0.9031 |
| 1.5 | 59.19 | 47.71 | 0.8060 |
| 2 | 60.96 | 42.41 | 0.6957 |
| 2.5 | 64.49 | 46.82 | 0.7260 |
| 3 | 67.15 | 48.59 | 0.7236 |
| 3.5 | 64.49 | 45.06 | 0.6987 |
| 4 | 60.96 | 45.06 | 0.7392 |
| 4.5 | 61.84 | 42.41 | 0.6858 |
| 5 | 62.73 | 38.87 | 0.6196 |
| 5.5 | 54.78 | 38.87 | 0.7096 |

单位：表头写“输出”，与同批二维图 mV 读数一致性待确认；不当作压力。I15公式为 `=L8/F8`，分子48.59、F8=67.15（E8也恰好相同），相对比0.7236039，即相对输出降低27.64%。无骨峰在3 mm（67.15），有骨峰在1 mm（49.47）；位置变化不必然意味着真实焦点移动，独立峰也不是同位比较。全表只有一条配对扫描，真实骨厚、骨区、样本数、角度、耦合、输出定义、校准和重复误差未记录。仅在同线性幅值测量链、同一声量、同一几何的条件下，3 mm幅值比可对应压力振幅比，插入损失约2.81 dB；若同介质行进波条件成立，强度比可为0.524。这些都是条件推导，**不是已测压力、强度、吸收或温升**。图表不能支持“不同厚度颅骨衰减模型”。

### 2.4 声学数据缺口与权限

| 字段 | 数据状态 | 处理 |
|---|---|---|
| nominal fc, 厂检两程中心频率/带宽 | 有记录；不等同在用发射频谱 | Keep: `frequency_prior` |
| PRF/PW/DC/train/间隔 | 标称标签；DC可推导 | Revise: 单独保存 nominal 和实测波形，不能混用 |
| 相对 mV 网格及位置扫描 | 原始表核验、复算 | Keep: `field_shape_prior`，无量纲/索引；禁物理换算 |
| 发生器到探头驱动链、压力校准 | 缺水听器证书/复频响、波形统计量、V_tx、I_tx | blocked: `pressure_map_pa`, `voltage_to_pressure_curve` |
| P+、PNP、峰峰压、声强、实际颅内衰减 | 未测可追溯数据 | blocked: 标称640 mW/cm²仅附件文字 |
| 物理步长、三维焦域、MRI/CT与脑图谱配准 | 仅平面/单轴标记，未完整 | blocked: −3/−6 dB volume、LCN/PC/耳蜗剂量 |
| 骨/脑声速、密度、衰减/吸收及温升/恢复 | 无个体测量 | blocked: k-Wave真实剂量、热边界 |
| 细胞类型响应 | 无动物数据 | blocked: biological transfer / dose optimization |

需要优先补齐：同探头同驱动链的校准证书、自由场 P+/PNP 和时序、不同输入幅值的校准曲线、原始三维扫描、成对个体离体颅骨与 MRI/CT/脑图谱配准；由实验室按动物伦理和设备规范验证压力与热，报告不确定度。现有资料不应录入 MPa、Pa 或治疗剂量字段。

## 3. 从换能器到细胞的物理因果链

### 3.1 声学链路及误差传播

```text
V_gen(t) → amplifier + load → V_tx(t), I_tx(t)
          → transducer response H_tx(f) → p_water(x,t)
          → individual skull + coupling + tissue → p_brain(x,t), particle velocity u(x,t)
          → intensity, absorbed energy, radiation force/stress, temperature
          → tissue displacement/strain → cell-specific membrane tension (unidentified)
          → channel gating → ionic/synaptic currents → spikes
          → LCN/PC/IO/thalamus network outputs
```

同时保留耳蜗及体感通路、上覆小脑皮层、热和电泄漏支路。压力场是直接物理暴露的输入，不是细胞机械应力或通道开放概率。

**绝对标定：** 在频率域，若 H_h(f) 为水听器复灵敏度 [V/Pa]、G(f) 为前放及采集链无量纲响应，可用

p(t) = IFFT[V_h(f) / (G(f) H_h(f))]

仅在校准带宽和信噪比允许的频带进行稳定反卷积，并考虑探头有限敏感面积的空间平均与谐波。窄带近似 p_peak ≈ V_h,peak / (|G|·|H_h|) 只适用于同一测量定义。逐级测量驱动电压—压力曲线（升降压重复、滞后、温度、谐波、残差、置信区间），不预设线性。以成对标定的波形计算 p+ = max p(t)，PNP = −min p(t)；p− 若用有符号定义，应明确其为负。自由场和颅骨后的量分列。

**压力透射：** 用同源同几何情况下的压力振幅比 T_p = p_tr/p_water（无量纲），插入损失 L_p = −20 log10(T_p) dB。在驻波或聚焦变化下局部比值可超过 1；不能把单个比值拟合成骨吸收系数。不同频率、颅骨位置、厚度、动物及入射角均有差异。超声载波非听觉频率不是感觉控制。

**声强：** 一般声能流密度的周期平均 I⃗=⟨p u⃗⟩，平面行进波才可近似 p_rms²/(ρc)。对称单频波可写 p_peak²/(2ρc)，不能改用峰峰压、不对称 PNP 或水听器电压。对实际脉冲：

- I_PA(x)= [∫_on p²/(ρc) dt]/T_on（行进波近似）；I_TA 按记录的整个 burst/train 或完整重复周期积分，明确平均窗口。
- I_SPPA / I_SPTA 是上述量的空间峰值；靶区均值不等于空间峰值。
- 理想单层矩形脉冲 DC=PRF×PW（秒），PWM 有斜坡、嵌套包络时需按实际波形积分。
- I_sppa 单位 W/m²；1 W/cm² = 10⁴ W/m²。绝不能由无校准 mV 得出。

**先验频率：** 若仅为工程数值示例，500 kHz、c=1540 m/s 时波长 λ≈3.08 mm；这不是焦斑宽度、LCN覆盖率或用户探头实测。k-Wave 三维模型的 c、ρ、α、频率幂、骨弹性/模式转换、网格步长与时间步需经测量和收敛验证；CT HU 到物性映射需匹配物种/设备，MRI/CT 与鼠脑图谱共配准并量化误差。后颅骨材料参数未测，不能从文献中一个固定衰减百分比获得。通过水槽和离体颅骨校准验证，保留不同颅骨样本的个体差异。−3 dB/−6 dB 如果明确定义为 20log10(|p|/|p|max) 则是 0.708/0.501 幅度；相应强度为 0.501/0.251。以强度 50% FWHM 对应 −3 dB，不能混同压力 50% FWHM。相对阈值不是生物阈值。

报告 ROI overlap：C_LCN=|Ω∩LCN|/|LCN|；S_LCN=|Ω∩LCN|/|Ω|。对 LC、上覆皮层、对侧核、IO、脑干、双耳蜗分别输出 P+, PNP、I_TA、ΔT、剂量分布及空间次峰；个体差异/配准不确定度与传播模型共同进行不确定度传播。采用 ITRUSST 2024 报告规范，明确自由场/脑内靶点/脑内空间峰值不同：[Martin et al., DOI 10.1016/j.brs.2024.04.013](https://doi.org/10.1016/j.brs.2024.04.013)，Methods/checklist（STD）。

### 3.2 声辐射力、应变与膜张力不能直接等同

对于局部吸收性均匀介质中的近似行进波，周期平均辐射力体密度可用 f_ARF≈(2α_abs/c) I⃗ [N/m³]；热源 Q≈2α_abs I [W/m³]。α_abs 的单位 Np/m 且仅表示吸收，不等同总插入损耗。聚焦、反射、驻波、弹性介质边界需要声动量通量/辐射应力的空间散度与界面力，不宜只代入压力平方。声场局部最大值也不必等于机械应变最大值。

从组织位移到应变的候选连续介质模型：

ρ_m ∂²d/∂t² = ∇·σ + f_ARF,  ε = (∇d + ∇dᵀ)/2,
σ = C:ε + η:∂ε/∂t（小应变、线性黏弹性假设，参数需机械测量）。

d 为组织位移 [m]，ε 无量纲，σ 为应力 [Pa]。膜张力 γ [N/m] 并非组织应变/压力本身；必须另有跨尺度局部几何、细胞形态、膜/皮质弹性和边界条件。静态压陷膜片的拉普拉斯关系只适用于特定几何和边界，不能把脑内交变声压代入“p×胞体半径”来求膜张力。可独立测量位移、应变与膜张力（如适用的光学机械测量、膜片方法），再拟合 γ=G(ε, strain rate, prestress, morphology, state)。无测量时把 G 标记 U，仅允许使用无量纲机械代理 M(t) 做假设扫描，不能输出真实张力或通道阈值。

原始依据（D/C）：Menz et al., *Radiation Force as a Physical Mechanism for Ultrasonic Neurostimulation of the Ex Vivo Retina*, [PMC6687898](https://pmc.ncbi.nlm.nih.gov/articles/PMC6687898/)；Abstract、Results（位移、频率依赖及驻波实验）支持视网膜离体系统的辐射力解释，非 LCN。Sorum et al. 2024，[DOI 10.1038/s41467-024-47208-5](https://doi.org/10.1038/s41467-024-47208-5)，Fig. 3、6（3.5 MHz，膜片超声激活曲线、同膜片压力和超声曲率比较），支持特定膜片中张力转导机制；不等于已测得小鼠 LCN 的 γ(p,PRF)。

### 3.3 热链路及其他可竞争机制

Pennes 热方程：ρ C_p dT/dt = ∇·(k∇T) − ρ_b C_b ω_b(T−T_b) + Q_US + Q_met。根据吸收场求 Q_US，随时间积分。颅骨/近骨及脑干温升、焦区温升和刺激后恢复均须验证；建议实际温度时间序列、热源功率不确定度和区域分布同时记录。短脉冲并不自动代表零温升；重复/嵌套占空比按实际全程暴露计算。不得把 Niu 的绝热估算或 Baek 的实验温升直接变为当前探头值。温度还可能通过 E_K、I–F、通道动力学和突触传递改变响应，需要独立热匹配，而非用负电流代替热效应。

潜在空化（尤其有外源核时）、声流、换能器电泄漏/声电相互作用、记录电极振动都应作为条件性备选或 QC。不是默认激活模块；没有气泡或具体控制数据，不报告空化存在/排除。声学透明电隔离对照需重新核查压力及包络；神经记录额外记录接入电阻、阻抗和空浴信号。Rintoul et al. 2026 [DOI 10.1038/s41467-026-73826-2](https://doi.org/10.1038/s41467-026-73826-2)（Abstract、Methods、in vivo mouse/control experiments）支持特定设备中声电贡献（C）。Collins & Mesce 2020 [DOI 10.1523/ENEURO.0213-20.2020](https://doi.org/10.1523/ENEURO.0213-20.2020)（electrode displacement paradigm；水蛭细胞）支持记录运动伪迹风险（C）。

## 4. 原始文献证据台账（索引与逐篇卡片）

以下分表用于快速判断领域适用性。详细原文位置、条件和未报告字段见随后各研究卡片。无一提供本项目 A 级数据。

| 种子研究 | 地域/证据等级 | 结论与不可转移边界 |
|---|---|---|
| Baek 2018/2020/2021 | B-T | 小鼠 LCN/DCN 靶向、声学/运动/皮层指标；焦区和间接回路不排除 |
| Nankoo 2026 | C | 人类小脑 MEP，Crus II为主、DN共同覆盖；无LCN分型电生理 |
| Niu 2022 | C | 大鼠海马突触可塑性、压力及热估算，不是 LCN 剂量或安全边界 |
| Asan 2021 | C | 大鼠小脑皮层 PC 时钟锁定，不等同均值兴奋，更非 LCN |
| Xu 2023 | C | 清醒小鼠小脑皮层局部 Ca 响应（88 kHz）；不等于 AP |
| Yu 2021 / Sherman 2024 | C | 皮层 PRF 选择性与细胞内异质性，不能强制 LCN 分型符号 |
| Zhu 2023 / Yoo 2022 | C | Piezo1 条件敲除或 Ca 通道转导，非 LCN 表达/响应参数 |
| Sorum 2021/2024 / Prieto 2020 | C/D | 钾通道膜片与状态依赖变化；高频促进涉及 Na 可用性恢复且潜有热贡献 |
| Oh 2019 / Mishima 2024 | C | TRPA1 相关两种相反方向；后者非 Oh，慢速环境 GABA 不等同即时抑制 |
| Sato 2018 / Guo 2018 / Mohammadjavadi 2019 / Kop 2024 | C | 听觉混杂条件依赖，可有独立非听觉成分，不能泛化为所有 TUS |
| Najac 2015 / Husson 2014 / Person 2012 / Prekop 2018 | B-R | 小鼠核团生理及连接差异；非 TUS 参数证据 |

### 4.1 声学与小脑靶点原始证据专项审计

抽取口径遵循第0.1节：B-T＝小鼠LCN/DCN区域靶向但缺细胞型直接因果证据；C＝跨区域、物种或尺度代理；NF同NR，NA＝不适用。所有研究均不能作为本课题SCA小鼠LCN治疗剂量。

#### 4.1.1 Baek et al., 2018：靶向外侧核的卒中动物研究（B-T；非 SCA）
原文：*Modulation of Cerebellar Cortical Plasticity Using Low-Intensity Focused Ultrasound for Poststroke Sensorimotor Function Recovery*. Neurorehabilitation and Neural Repair，DOI [10.1177/1545968318790022](https://doi.org/10.1177/1545968318790022)。定位：Methods: Animal Preparation / Sonication；Fig. 1 B–F（装置、脉冲、场形），Fig. 2（beam walking），Fig. 3（adhesive removal），Fig. 4（组织/水肿），Fig. 5（MEP/EMG）；Discussion。

- 健康和光栓塞卒中雄性 ICR 小鼠，4–5 周龄，28–32 g；氯胺酮/赛拉嗪（80/10 mg/kg）麻醉。卒中后1日靶向对侧 LCN。非卒中对照为手术 sham；卒中组不实施 LIFU。不同终点样本数不同：beam walk 对照9、卒中12、卒中+LIFU12；adhesive removal 卒中7、治疗10；水肿比较7、5；健康组织安全性3。细胞数NA。
- 载频0.35 MHz，25 mm有效孔径，23.85 mm焦长；1 kHz PRF，0.5 ms脉宽，50%占空，300 ms单次刺激，2 s试次间隔；2×20 min，中央20 min间歇。HNR-0500水听器自由水扫描，0.5 mm步长，横/轴向 FWHM 5.5/29.8 mm；峰位处 I_SPPA=2.54 W/cm²；非颅内直接实测强度；LCN 内正、负压未核验。Discussion另以 I_SPPA 约2.5 W/cm²、I_SPTA 1.25 W/cm²、MI 0.54描述；估算采用α=0.05 cm⁻¹、ρCp=3.796 J cm⁻³ °C⁻¹，单次0.3 s 温升0.009°C，而非实测且不代表重复刺激累积。带宽、耳蜗压力、真实LCN三维覆盖NF。
- Figs. 2–3 运动终点改善；beam-walk组间报告F(1,11)=7.659，p<0.05。Fig. 5 通过运动诱发电位/肌电观察整体输出，并不是LCN神经元胞内或单单位反应。作者承认波束尺寸大于LCN，听觉可能混杂；未定位到等声 active sham 或耳蜗隔离。PC、Lat_E、Lat_I_local、Lat_I_NO 的刺激锁相、ISI、CV2、AHP、rebound等均不能由该研究获取。该研究仅提供靶区可行性代理，卒中结果不等于SCA结果。

#### 4.1.2 Baek et al., 2020：LCN靶向后的整体脑电（B-T，仅原文摘要核验）
原文：*Deep Cerebellar Low-Intensity Focused Ultrasound Stimulation Restores Interhemispheric Balance after Ischemic Stroke in Mice*，IEEE Trans Neural Syst Rehabil Eng，DOI [10.1109/TNSRE.2020.3002207](https://doi.org/10.1109/TNSRE.2020.3002207)，[PubMed 32746292](https://pubmed.ncbi.nlm.nih.gov/32746292/)。本次访问原始摘要，IEEE全文未取得，不得声称已核验全文、方法或图表。
- 小鼠 MCAO（大脑中动脉闭塞）卒中模型，LCN 为声束靶点；连续3天施加刺激。主要观测感觉运动皮层硬膜外 EEG（pairwise-derived brain symmetry index、delta power）及 beam walking；摘要报道改善。动物数、年龄、麻醉、载频、PRF、占空、绝对压力/强度、温升、刺激时长、sham和听觉控制、具体效应量和图号：NF；决不以2018研究补齐。
- 细胞数NA，不足以归因PC、LCN三类细胞、IO或MF路径，不提供 SCA 疗效或剂量依据。

#### 4.1.3 Baek et al., 2021：DCN的机械/机械-热时间差异（B-T）
原文：*Mechanical and mechanothermal effects of focused ultrasound elicited distinct electromyographic responses in mice*，Phys Med Biol 66,135005，[10.1088/1361-6560/ac08b1](https://doi.org/10.1088/1361-6560/ac08b1)，[PMC8822499](https://pmc.ncbi.nlm.nih.gov/articles/PMC8822499/)。位置：Methods §§2.1–2.7；Fig. 1（定位、声场和时序），Fig. 2（MR热测），Fig. 3–4 与 Table 1（EMG），Fig. 5（tail），Figs. 6–7（组织）。
- 雌性 C57BL/6 6–8周、20–25 g；氯胺酮/赛拉嗪80/10 mg/kg，采用ECG R–R控制轻麻醉窗口。DCN靶区，并非细胞重建意义上的单独LCN（组织图包含 interposed 区）。主EMG实验共31只随机分组；热测8只（两组各4只）；安全实验12只（4强度各3只）。不同队列是否重叠需按Methods分别记录，不简单合并样本量。单细胞NA。
- 1 MHz（不是本课题0.5 MHz），单阵元孔径20 mm、焦长14 mm；HNP-200针水听器自由水校准，横向FWHM1.7 mm。PRF10 Hz，脉宽50 ms，50%占空；短组0.3 s，5 s ISI，每强度10次；长组15 s，80 s ISI，每强度5次，强度随机。I_SPPA=4.1、7.8、14.0、22.7 W/cm²（用峰值正压及14%颅骨衰减估算，ρ=1040 kg/m³、c=1560 m/s），Table1 I_SPTA=2.0、3.9、7.0、11.3 W/cm²（报告值）；并非活体 LCN 实测压力。负压和带宽NF。
- **Fig. 2** MR热测：短时组摘要报告0.2±0.1°C（Results §3.1 报最高强度0.2±0.2°C，保留口径差异）；15 s组4.1/7.8/14.0/22.7 W/cm²分别最高升温0.6±0.2/1.2±0.4/1.9±0.5/3.3±0.9°C，约30 s后回基线；最高强度声束沿途顶部/底部邻颅组织8.5±2.3/8.1±3.0°C。热热点可远大于靶区平均，不可仅以LCN ΔT判别全脑暴露。
- **Table1** 短组 EMG 平均延时（ms）50.4±5.0、106.6±56.5、61.3±14.9、34.4±7.7；成功率（%）20.0±20.0、40.0±15.9、64.4±11.5、94.0±2.4。长组短、长潜伏响应时间约0.2–1.4 s、8.7–13.0 s；Figs. 3–4 支持时程差别。**不是神经元突触或放电的 onset latency，也不等于直接机械/热因果分离**。两组时长和ISI同时不同，未提供独立等温且等声的热 sham、听觉消融或分离特定细胞。温度实测强，但路线因果等级仍B，无法定LCN细胞参数。

#### 4.1.4 Niu et al., 2022：颅后声场与突触后长时程变化（C）
原文：*Transcranial focused ultrasound induces sustained synaptic plasticity in rat hippocampus*，Brain Stimulation 15:352–359，[10.1016/j.brs.2022.01.015](https://doi.org/10.1016/j.brs.2022.01.015)，[PMC9295311](https://pmc.ncbi.nlm.nih.gov/articles/PMC9295311/)。方法：ultrasound setup/acoustic simulations/experiment design；Fig. 1（波形/2D颅后场），Fig. 2（流程），Figs. 3–6（fEPSP）。
- 雄性成年 Wistar 大鼠，300–500 g，具体周龄NF；16只（异氟烷7，氯胺酮/赛拉嗪9），靶向**海马内侧穿通通路 mPP**，在海马齿状回记录 fEPSP；不是小脑齿状核（dentate nucleus），也没有细胞类型身份。
- 0.5 MHz，25.4 mm孔径、名义38 mm焦距，5 mm凝胶波导；5种内层PRF 3–10 kHz，内层50%占空，3 kHz约83个载波周期（~166 µs），4 kHz约63周期（~126 µs）；外层50 Hz/50%（10 ms train，10 ms静默），5 min处理。HNR500颅骨后扫描，横/轴采样0.25/0.5 mm，约99 kPa spatial peak 压幅（离体去颅底颅骨实测）；3 kHz 颅后 I_SPTP=846 mW/cm²、I_SPPA=425 mW/cm²、I_SPTA=255 mW/cm²；水中1.61/0.975 W/cm²分别为I_SPPA/I_SPTA。按原文记录强度，因I_SPTA/I_SPPA与简单内外层占空乘积25%不相等，缺原始积分口径不能自洽重算。k-Wave使用全颅CT HU估计组织参数，这不代表直接测量LCN组织性质。
- 约0.43°C为忽略散热的估计温升，不是实时测量。平均fEPSP下降19.6%，可持续20–60 min；3 kHz有较大的积分抑制。偏焦 sham（对侧前皮层）试图控制声振动，但sham固定在第一轮，PRF在其后随机，间隔45–60 min，潜在 carry-over；未定位耳聋或听觉专门控制。不可将该 fEPSP 量值转化为 DN_E/DN_I 电导或 GABA 时间常数。

#### 4.1.5 Nankoo et al., 2026：个体声场与主动sham范式（C）
原文：*Low-intensity cerebellar transcranial ultrasound stimulation modulates motor cortex excitability*，J Physiol 604:10047–10069，2026-11-24 online，[10.1113/JP291425](https://doi.org/10.1113/JP291425)，[PMC13872987](https://pmc.ncbi.nlm.nih.gov/articles/PMC13872987/)。位置：Materials and Methods (participants, TUS transducer, acoustic modelling, experimental design), Fig.1（个体模拟框架）、Fig.2（控制及时间轴）、Results（Experiment1/2，模型区域重叠）。
- 健康成年人24名独立参与者，18–56岁（29.2±8.5）；实验1 n=15（4女），实验2 n=16（7女），其中7人重复；清醒非SCA。右小脑、左M1 TMS与右FDI MEP，非细胞记录。
- H246双阵元38 mm探头，500 kHz，30 mm**编程**轴向聚焦（不等于脑内实际峰位），校准光纤水听器0.2 mm步长扫描；横向约<5 mm、轴向约20 mm。自由场 I_SPPA=11.73 W/cm²，1 kHz、300 µs、30%、500 ms。温升、机械指数、颅内强度通过MRI个体化BabelBrain建模，而非活体实测；具体温升与压力数字本次NF。全部条件播放12 kHz/65 dB掩蔽音。翻转、V1活性、无输出3个sham。
- −3 dB区域覆盖：Crus II中位2.37%（IQR1.39–4.25），右齿状核中位1.53%（IQR0–6.18），对个体脑图配准表明主要声束分布在Crus II且波及DN与lobule VI；探索分析未定位特定生理驱动区域。不能把人类齿状核部分覆盖视作鼠LCN选择性。
- 实验1：450 ms（刺激期）和550 ms（刺激后）MEP分别相对baseline减少约30%和37%。实验2只在450 ms进行三种sham验证（原始活性MEP 0.687±0.333 mV；flip 0.923±0.386、V1 0.913±0.359、inactive 0.904±0.315），原文报道active显著低于各控制；550 ms未由同等active sham验证。说明采用同时间轴对照、个体暴露和不同sham十分必要；不能凭MEP的下降断言 Lat_E 受抑制。无不良事件及模型暴露满足研究所用安全指标，不外推安全性。

#### 4.1.6 补充原始声学方法证据
- Ye, Brown & Butts Pauly (2016), *Frequency Dependence of Ultrasound Neurostimulation in the Mouse Brain*, [10.1016/j.ultrasmedbio.2016.02.012](https://doi.org/10.1016/j.ultrasmedbio.2016.02.012)，[PMC4899295](https://pmc.ncbi.nlm.nih.gov/articles/PMC4899295/)。Methods: Hydrophone scans, Eq.1；Supplementary Figs. S13–S14。每只换能器及波导在水中用HNR-0500校准；离体小鼠颅顶 n=3，比较有/无骨峰压，再估计皮层压力，峰偏移<1 mm；假设脑ρ=1040 kg/m³、c=1560 m/s计算强度。载频比较延伸至2.9 MHz，观察运动反应并提出位移/空化等机制候选，不是LCN单细胞或直接膜应变测定。适用性C：校准思想与传播模型，绝不能复用14%（Baek 2021采用的）颅骨衰减系数。
- *Ultrasound trapping and navigation of microrobots in the mouse brain vasculature* (2023), [10.1038/s41467-023-41557-3](https://doi.org/10.1038/s41467-023-41557-3)。Supplementary Figs.3–5：颅骨耦合前后阻抗频谱与离体水听器；因耦合而共振频率移位约15 kHz；490 kHz、45 Vpp 特定装置条件下在离体颅骨下方水中测压，并将距离映射至脑结构，估计骨下约100 kPa、软脑膜下约85 kPa及500–600 µm深处70–80 kPa（并非这些活体脑组织的压力直接实测）。该工作专注微机器人，换能器与耦合方式不同；即使频率接近亦不能作为本探头 mV→Pa 的标定。这些数据只说明需要在实际加载状态测量传递函数与颅后传播。
- Li et al. (2025), *Cross-species characterization of transcranial ultrasound propagation*, Brain Stimulation 18:164–172，[10.1016/j.brs.2025.01.007](https://doi.org/10.1016/j.brs.2025.01.007)，[PMID 39809411](https://pubmed.ncbi.nlm.nih.gov/39809411/)。原始摘要核验，全文图表NF。500 kHz有限元+小鼠、大鼠、猪、人颅骨实验，跨物种合并焦距轴向变化−4.4至4.7 mm、轴向焦区变化−7.93至7.59 mm，且厚度增加引起强度损失；这些是跨物种的范围、非小鼠LCN特异误差。等级C（物理方法），提示颅骨不仅影响振幅，更影响轴向覆盖，不能用厚度衰减因子替代场配准。不得将原文人颅骨衰减套用于小鼠。

### 4.2 原始研究证据：细胞、声学参数和机制

抽取口径：NR*＝在本轮能核对的原文区段中尚未获得数值、原文是否报告未作断言；NA＝因实验设计不适用。原文标为压力或声强的数值按其测量条件保留，不把水中自由场、培养液、离体脑片、估计压力和实际颅内目标压力互换。样本 n 必须保留计数单位，不能把细胞、突触按钮、树突、培养皿、膜片或成像 session 当独立动物。等级：B＝小鼠强相关小脑皮层（非靶核）；C＝其他脑区、物种或离体模型机制代理；D＝未验证假设。无下述记录达到小鼠外侧核（LCN）特定三类细胞的直接实验等级 A。以下参数均是文献自身实验条件，不是项目处方。

#### 4.2.1 Yu et al. (2021) — PRF 与细胞类型依赖

- 书目信息：Yu K, Niu X, Krook-Magnuson E, He B. *Intrinsic functional neuron-type selectivity of transcranial focused ultrasound neuromodulation*. Nature Communications 12, 2519 (2021). DOI [10.1038/s41467-021-22743-7](https://doi.org/10.1038/s41467-021-22743-7)；[PMC原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8097024/)，定位 Fig.1、Fig.4–7、Table 1–2，Fig.6/下文的等占空比实验。
- 物种、年龄与状态：成年大鼠（350–550 g；具体周龄 NR*），躯体感觉皮层 S1 单单位体内电生理；氯胺酮/赛拉嗪（75/10 mg/kg）与异氟烷（4% 诱导、维持 1.5–2%）分别分析；采用小鼠光遗传细胞身份验证（CaMKIIα/PV）及听觉控制。大鼠入射约 40°，超声靶向保留颅骨，电极经小孔置入。RSU/FSU 是基于波形的分类，不等于确定身份的外侧核 E/I，更无法区分 DN_I_local 与 DN_I_NO。
- 声学：500 kHz；train 67 ms；固定脉宽 200 μs 的 PRF 30、300、1500、3000、4500 Hz，对应矩形包络标称占空比（由 PRF×PW 推导）0.6%、6%、30%、60%、90%。固定占空比 60% 条件实际脉宽分别为 20、2、0.4、0.2、0.134 ms（Table 2），试次间隔 2.5 s（有约 10% 随机抖动）。Table 1–2：I_SPPA=175.80 mW/cm²，I_SPTP=351.61 mW/cm²；等DC I_SPTA=105.48 mW/cm²。Fig.2 在离体新鲜鼠颅骨后测得空间峰值79 kPa（距颅骨1 mm内），轴向−3 dB延伸至5 mm深度；无颅骨空间峰值148 kPa。脑区温升为模型估计低于0.1°C，并非直接在体测温（67ms，整个试次的总DC低于3%）；精准刺激后恢复时间 NR*。定位 [Table 2 p7](https://pmc.ncbi.nlm.nih.gov/articles/PMC8097024/pdf/#page=7)、[声热计算Methods p15](https://pmc.ncbi.nlm.nih.gov/articles/PMC8097024/pdf/#page=15)，不能视为本项目剂量。
- 主要量化：Fig.5 异氟烷固定脉宽实验 10 只大鼠，245 RSUs、347 FSUs；RSU 的 PRF 效应 Kruskal–Wallis χ²=42.02，p=1.65×10⁻⁸；FSU χ²=6.16，p=0.19，类型×PRF 交互 p=4.09×10⁻⁷。Fig.6 等占空比：417 单位（174 RSU，243 FSU），RSU χ²=70.61，p=1.69×10⁻¹⁴；FSU χ²=7.84，p>0.09；类型×PRF 交互 p=4.51×10⁻¹⁰。Fig.4 氯胺酮条件下 3 kHz/4.5 kHz 与 30 Hz 的 RSU 响应有差异（p=0.003、0.0004），类型×PRF 交互并不显著。麻醉状态显著影响解释。
- 对照：颅骨靶向 sham（Fig.5）、固定占空比、光遗传验证 Fig.7、化学/遗传性耳聋补充实验。不可由这些对照推断其他装置中的听觉路径等于零。原始开放 spike 数据：[Figshare 10.6084/m9.figshare.14150336](https://doi.org/10.6084/m9.figshare.14150336)（10 动物数据集合，勿将每单位当独立动物）。
- 证据 C。支持将 PRF、PW、DC 和基础状态一起建模；不支持简单的低 PRF→I、高 PRF→E 开关，也不支持将 E/I 分类参数直接移植至小鼠外侧核。

#### 4.2.2 Asan et al. (2021) — 小脑 PC 的细粒度时序证据

- *Entrainment of cerebellar Purkinje cell spiking activity using pulsed ultrasound stimulation*. Brain Stimulation 14:598–606 (2021). DOI [10.1016/j.brs.2021.03.004](https://doi.org/10.1016/j.brs.2021.03.004)；[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8164992/)；Fig.2 水听器标定；Fig.3–6 spike 时序和平均放电。
- 6 只雄性 Sprague–Dawley 大鼠，320–350 g（周龄 NR*），氯胺酮/赛拉嗪腹腔 100/12 mg/kg、补充氯胺酮，经后部开颅（小脑 VI–X 区域上方颅骨已除去），PC 主要记录于 VI、偶见 VII；通过复杂峰放电识别。18 个 PC（50 Hz 条件 10 个；100 Hz 8 个）。体温调控不等于焦点温升测量。
- 500 kHz，PRF 50 或 100 Hz，PW 0.5、1、2 ms，占空比按 PRF×PW 分别为 2.5/5/10% 和 5/10/20%；单段记录 10 s、每 500 ms 刺激/间隔交替，不能解释为全程连续发射。Fig.2 水中校准估计带锥焦点 3.94 kPa/V，无锥 2.6 kPa/V、过焦点 2.5 mm 位置约 2.5 kPa/V；探针低端 1 MHz，500 kHz 使用频响估计。声压给出约 88–438 kPa（上界估计），I_SPPA 0.26–6.4 W/cm²；不可等同于完整颅骨后的精确 LCN 压力。
- 主要效应：脉冲后约 0.5–1 ms 短潜伏期 spike 锁定，此后发放概率下降；刺激前 39.8±1.4 Hz、刺激时 41.3±1.5 Hz，均值±SEM，p>0.32，未见平均发放显著改变（Fig.3–6）。这正是“平均放电不变≠输出时序不变”的原始证据。脉宽效应在部分条件呈趋势但多组比较不显著，不应夸大。
- 一定程度的空间验证：焦点移开数 mm 后锁定消失。完整经颅、耳聋、等声 active sham、局部温度匹配，以及 PC 单细胞机械通道因果阻断 NR*；离焦/群体输入仍可能解释时序。
- 证据 C（大鼠相关小脑皮层）。支持为 PC→DN 突触输入增加相位/时序分析，不支持给任何 DN 类型赋该潜伏期/声学剂量。

#### 4.2.3 Xu et al. (2023) — 清醒小鼠小脑皮层 Ca 成像

- *Low-intensity ultrasound directly modulates neural activity of the cerebellar cortex*. Brain Stimulation 16:918–926 (2023). DOI [10.1016/j.brs.2023.05.012](https://doi.org/10.1016/j.brs.2023.05.012)；[出版者原始 PDF](https://www.brainstimjrnl.com/article/S1935861X23017795/pdf)，Fig.1 物理设置、水听器，[Fig.1–2 p2](https://www.brainstimjrnl.com/article/S1935861X23017795/pdf#page=2)；Fig.3 PC、Fig.4 偏移对照、Fig.5 声学时间/强度变化、[Fig.6 p7](https://www.brainstimjrnl.com/article/S1935861X23017795/pdf#page=7)；[Methods p8](https://www.brainstimjrnl.com/article/S1935861X23017795/pdf#page=8)。
- 小鼠 8–12 周雄雌，异氟烷约 2% 手术，头部固定清醒成像；开颅光窗 VI–VIII 小叶。颗粒细胞（GrC）轴突及 PC 树突 Ca 成像。88 kHz horn，水听器在 horn 前 3 mm 表征，非 0.5 MHz 经颅模型。
- Fig.2：10 s 连续波 0.1 W/cm²，176 个有响应的 GrC boutons，刺激停止后仍可维持约 5 s 的 Ca 活性。Fig.3：5 s 连续波 0.1 W/cm²，30 s 间隔 10 次，168 枝 PC 树突中 130 枝响应；首个刺激后出现持续 Ca 响应。上述计数是亚细胞结构，不是动物 n 或独立细胞 n；动物 n NR*。不可用荧光变化直接替代 spike 率、AHP、CV2 或 τ_recovery。
- Fig.4：刺激向侧方偏移约 3 mm，未见显著成像响应；Fig.5：80/500 ms × 0.14/1.32/4.4 W/cm²，每试次约 20 s，14–20 次试验。Fig.6：Prrt2 突变运动异常模型与 WT（8 vs 4 只；WT 0/4；Fisher p=0.002），不是 SCA 亚型或治疗研究。TUNEL 未见所检测的凋亡信号，不等于温升边界或长期安全证据。
- 证据 C。支持上覆小脑皮层/PC 的偏焦和持续响应可构成核输入改变的竞争解释；反证“所有核放电改变都源于直接声学激发”。未验证 PC 放电极性、外侧核覆盖、颅内声压、局部温升与听觉 active-sham。

#### 4.2.4 Zhu et al. (2023) — 内源性 Piezo1 干预

- *The mechanosensitive ion channel Piezo1 contributes to ultrasound neuromodulation*. PNAS 120 (2023). DOI [10.1073/pnas.2300291120](https://doi.org/10.1073/pnas.2300291120)，[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC10161134/)，[Fig.1 与 Results p2](https://pmc.ncbi.nlm.nih.gov/articles/PMC10161134/pdf/#page=2)；Fig.2 行为/EMG；后续区域选择性与 CEA 的神经元/星形胶质细胞比较见 Fig.3–4、Methods、SI。
- 雄性 Piezo1 条件基因小鼠，4–8 周龄进行立体定向注射（氯胺酮/赛拉嗪）；4 周后制备运动皮层急性脑片。Syn-Cre 条件性 P1KO 与空载对照。Fig.1H–J 超声 Ca 成像：对照 277 个细胞/4 只；RR+ 98 个细胞/4 只；P1KO 283 个细胞/5 只。0.5 MHz 平面换能器，0.35 MPa、PRF 1 kHz、DC 50%、300 ms（矩形 PW 0.5 ms，推导）；该压力属于脑片装置，不是本项目脑内压力。
- Fig.1H–J：ΔF/F 均值±SD：对照 115.3±147.8%、RR+83.83±146.2%、P1KO 38.65±38.27%，KO 残余响应提示其他途径。Fig.1E–G 的 Yoda1（20 μM）对照60.36±43.92%、RR+14.27±17.26%、P1KO 46.88±54.95%。作者讨论亦明确，尚不能由该证据证明 Piezo1 开启足以引发 AP。Ca 信号不等效于放电率。
- 体内 Fig.2 同载频/PRF/DC，脑区与运动反应、EMG，0.35 MPa 下改变脉冲串时长。CEA 中条件性 neuron/astrocyte 比较提示区域差异。听觉皮层监测/包络等控制需核对 SI，不能视为已完成耳聋和所有声学混杂控制；脑片实验不存在外周耳蜗输入。局部温升、单细胞 spike onset/ISI/AHP/recovery NR*。
- 证据 C。Piezo1 为 g_fast_exc 或 Ca 依赖放大链候选；不能直接赋予 LCN 的三类细胞 Piezo1 密度、导通概率、阈值和时间常数。RR 并非 Piezo1 唯一选择性阻断；基因和药理结果相互补充但不应神化。

#### 4.2.5 Yoo et al. (2022) — 机械→Ca→放大机制

- *Focused ultrasound excites cortical neurons via mechanosensitive calcium accumulation and ion channel amplification*. Nature Communications 13:493. DOI [10.1038/s41467-022-28040-1](https://doi.org/10.1038/s41467-022-28040-1)，[原文](https://www.nature.com/articles/s41467-022-28040-1)，Fig.1 强度/时长/时序；Fig.2 温度、除气、骨架、突触控制；Fig.4–5 通道参与；[Fig.6 p8](https://www.nature.com/articles/s41467-022-28040-1.pdf#page=8)；Methods：Primary neuron preparation / Ultrasound stimulation setup / Fluorescence imaging.
- C57BL/6J E18 胚胎皮层原代培养，体外 12–14 天，非成年动物完整脑。GCaMP6f 与膜电压光学记录，独立培养皿作为统计单位；每皿 ~50–300 个 soma，并非动物重复数。300 kHz transducer（另测 670 kHz）；纤维光学水听器、三轴位移；主条件 15 W/cm²、500 ms 连续脉冲、20 s 间隔（PRF 不适用于单个 CW 载波脉冲）。强度/时长系列见 Fig.1；直接压力 NR*（MI 由作者报告为 0.9 的特定条件，不倒推本项目压力）。
- Ca 累积呈百毫秒量级 onset、秒量级峰/衰减，而非每载波周期的瞬时 AP。Fig.2 纤维光学测温 0.005±0.003 °C（20 次测量），300 kHz 测试条件均低于 0.02 °C；去气与常规介质差异 p=0.6033（各 4 独立实验），5 Mfps 成像无宏观气泡和可分辨的大尺度变形；细胞骨架处理削弱响应，AP5/CNQX 后响应仍大体存在。并不排除纳米尺度气泡/变形或微环境温度的所有贡献。非在体耳蜗实验。
- TRPC1/TRPP1/2/Piezo1 参与初始机械 Ca 信号（敲低不完全，不能提出唯一责任通道）；Fig.6 TRPM4 敲低（对照 7、敲低 12 独立实验，p=.0024）和 T 型 Ca 阻断 TTA-P2（5 独立实验，p=.0331）降低幅度，支持下游放大；Fig.7 过表达提高响应，TRPM4 可将 Ca onset 加速至低于 100 ms（15 W/cm² 下）。
- 证据 C。支持 g_fast_exc 不能默认“瞬开瞬关”，快速机械通道与 Ca/电压慢放大可分离；培养液测得温升不能外推颅内；不能给成年 LCN 任何确定通道贡献比例。

#### 4.2.6 Sorum et al. (2021、2024) — TRAAK/K2P 与膜张力

- 2021 *Ultrasound activates mechanosensitive TRAAK K⁺ channels through the lipid membrane*. PNAS 118:e2006980118. DOI [10.1073/pnas.2006980118](https://doi.org/10.1073/pnas.2006980118)，[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8017979/)，[Fig.1 p3](https://pmc.ncbi.nlm.nih.gov/articles/PMC8017979/pdf/#page=3)；纯化重构膜片、异源表达和神经元实验见后续图。
- Fig.1：Xenopus 卵母细胞 inside-out patch、TRAAK；5 MHz、1.2 W/cm²、示例 10 ms 声脉冲，比较 −15 mmHg 膜片压力刺激（机械钳压，不是超声负声压）。PRF/周期列不适用。声刺激与机械压条件 I–V 一致于 K⁺ 选择性。通道激活 τ 0.23±0.02 ms、关闭 τ 0.28±0.02 ms（声刺激15 records；机械压12 records；3膜片/3细胞），机械压 τ 0.91±0.07 和1.21±0.06 ms；比较 p<0.0001。声强响应 n=6 patches/3 cells。非机械敏感 TASK2 不响应（SI Fig.S1 C,D）。纯化蛋白重构膜片进一步支持无需其他细胞成分即可发生声激活。
- 后续 Sorum et al. 2024 *Tension activation of mechanosensitive two-pore domain K+ channels TRAAK, TREK-1, and TREK-2*, [10.1038/s41467-024-47208-5](https://doi.org/10.1038/s41467-024-47208-5)（TRAAK/TREK1/TREK2 的机械激活，纯化/膜张力条件），约 4.4–6.4 mN/m 半激活张力范围须结合各通道和对应装置读取。该研究同时验证低强度聚焦超声可提高膜张力以激活TRAAK/MscS；文中比较TRAAK声强中点为2.25 MHz下0.38 W/cm²、3.5 MHz下1.82 W/cm²及既往5 MHz下0.8 W/cm²（作者提醒因膜片失稳可能低估）。原文 [Discussion](https://www.nature.com/articles/s41467-024-47208-5)。其膜张力数据不等同超声声压；膜片曲率、脂质构成、耦合和边界条件均影响转导。温升、在体耳蜗条件 NA 或 NR*。
- 证据 C/D。对“超声→膜张力→K⁺ 电导”给出高机制特异性的减法实验，但 5 MHz 与外侧核经颅 0.5 MHz、异源表达与真实 LCN 原生表达完全不同。仅支持 g_K_mech 的可检验形式，τ、半激活参数及剂量响应必须重测。K⁺ 电导增加是否使净放电上升依赖膜状态，不能等同负电流。

#### 4.2.7 Prieto et al. (2020) — 依赖基础发放状态的双向效应

- *Spike frequency–dependent inhibition and excitation of neural activity by high-frequency ultrasound*. J Gen Physiol 152:e202012672. DOI [10.1085/jgp.202012672](https://doi.org/10.1085/jgp.202012672)；[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC7534904/)；Methods Ultrasound/Electrophysiology、Fig.1–5、后续 AP 波形与有限元温度仿真。
- 35–50 日雄性 SD 大鼠，异氟烷麻醉用于取材，500 μm 急性海马 CA1 脑片全细胞 current clamp；记录非在体麻醉。43 MHz、50 W/cm² 自由场 I_SPPA；1 s CW 脉冲、至少 12 s 间隔，焦斑约直径 90 μm，长度 500 μm（作者近似模型）；Fig.1 2 s 电流阶跃，声刺激提前 500 ms，交替有/无声 20 trials；66 个细胞汇总，稳定性 n=10 细胞；动物总 n NR*。
- Fig.2：相同刺激在近阈电流低发放时抑制，在高输入电流高发放时促进；I–F 线性段斜率由 0.108±0.007 增至 0.145±0.012 Hz/pA，最大放电 23±1 至30±2 Hz（n=9）；近阈分析 n=7。Fig.3：电流阶跃开始后1s 才给声刺激，仍见双向反应（n=6；+50 pA条件可分析3）。Fig.4 刺激期首尖峰延迟增加，高发放后续 ISI 缩短；约20 Hz状态首尖峰延迟16±2 vs12±1 ms（n=12, p=5.2×10⁻⁴）。Fig.5 静息膜电位快速电容瞬变 onset τ10.4±1.2ms、offset τ9.7±1.7ms（n=15），并有较慢超极化，AHP 和 AP 时程改变；具体数值需从相应图逐项抽取。
- 作者提出温度/机械敏感 K2P 通道导致持续 K⁺ 电流；有限元声热仿真提示轻微温升（低于2°C）很可能为主要因素，不能写成纯机械 K2P 阻断已证实。直接温度匹配、具体 K2P 条件敲除未由这篇研究确立；无耳蜗路径（脑片）。43 MHz、50 W/cm² 离体条件不适于原样外推 0.5 MHz LCN。
- 证据 C。支持模型需要 baseline_state、I–F、AHP、电导改变等维度；值得将 g_K_mech 与 g_K_thermal 分开；LIF reset 本身不足以获得可信 AHP 或钠失活机制。并不证明小鼠 LCN 基线高/低状态的效应分界。

#### 4.2.8 Sherman et al. (2024) — 对“E/I按PRF可预测”的直接挑战

- *Ultrasound pulse repetition frequency preferentially activates different neuron populations independent of cell type*. J Neural Eng 21:056008. DOI [10.1088/1741-2552/ad731c](https://doi.org/10.1088/1741-2552/ad731c)，[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC11381926/)；[Fig.2–3 p7](https://pmc.ncbi.nlm.nih.gov/articles/PMC11381926/pdf/#page=7)，[Fig.5/6 p10](https://pmc.ncbi.nlm.nih.gov/articles/PMC11381926/pdf/#page=10)，[Fig.7 p12](https://pmc.ncbi.nlm.nih.gov/articles/PMC11381926/pdf/#page=12)，[Methods 声学与仿真 p17](https://pmc.ncbi.nlm.nih.gov/articles/PMC11381926/pdf/#page=17)。
- 清醒头固定小鼠运动皮层 GCaMP7f 成像，PV tdTomato 标记与非 PV（推定 E，但非 PV 不等于全部 E）；开颅玻璃光窗；年龄 NR*。Fig.2 初始统计 7 只、12 imaging sessions；配对三PRF分析 Fig.7 有 21 刺激与13 sham sessions，269 PV、1943 非PV，动物数须另核模型方法，不能把 sessions 当动物。
- 0.35 MHz，PRF 10、40、140 Hz 以及 2 kHz（初期参数），三PRF配对实验 DC20%，PW 理想值20、5、1.429 ms（末值非整数载波周期；按实际仪器为准）每次1 s train、刺激前后各10 s、区组随机，每PRF25次。初期实验1 s/50 s、20试次。水听器校准后估计 522 kPa 峰值用于 k-Wave 模型的 25-cycle 声源（非活体局部组织实测）；0.12 mm 网格，通过带凝胶鼠颅骨模型做验证；自由场和颅内压力不可互换，温升 NR*。
- Fig.3 初始条件：共3353 个神经元中567个(16.9%)有显著 Ca 事件密度上升；10 Hz 162/861(18.82%)、40 Hz 22/281(7.83%)、140 Hz 183/1019(17.96%)、2kHz 200/1192(16.78%)。脱耦合 sham 87/1915(4.54%)；40 Hz 初始试验 vs sham p>0.05，其他PRF显著。Fig.7 配对三PRF比较：PRF特异细胞比例 PV约80%、非PV约84.5%，Fisher p=.28，与“每种 PRF 直接选择特定 E/I 类型”不一致；平均响应与自然 Ca 事件相似，不代表记录了 AP 相位。
- 脱耦合 sham 是移除超声凝胶（减少声传播）的操作，可控制部分气传声音，但不能匹配骨传振动/耳蜗刺激、不能代替耳聋与听阈验证。作者引用先前腹部/头部对照，不能据此排除本项目感觉通路。
- 证据 C。与Yu研究表面结果并不冲突：两者声学参数范围、麻醉、采样尺度、细胞鉴定与统计端点不同。PRF 响应应建立同细胞、同声学/状态条件的多维概率分布，避免硬编码 E/I 分类。Sherman 的仿真 Table列举水 c1482 m/s、ρ1000 kg/m³；脑/软组织 c1562、ρ1035、α0=0.58 dB/(MHz^γ·cm)、γ1.3；骨 c2850、ρ1732、α0=3.54、γ0.9。仅可作为文献数值先验与敏感性分析起点，不是当前小鼠的校准实测。

#### 4.2.9 跨研究推论与不可迁移性

由上列机制代理可得假说而非结论：
1. 快速放电时序的改变可在平均频率不变时出现（Asan）；因此每类 LCN 神经元需同步输出平均率、相位锁定、延迟和 ISI 结构，而非率作为唯一指标。
2. 膜张力到机械敏感通道的因果链具有减法支持（Sorum），但颅骨后的压力到原位 LCN 膜张力未闭合；不能由 MAP/声压换算一个带符号电流。
3. Piezo/TRP 和 Ca 放大支持直接兴奋候选（Zhu/Yoo）；K2P 代理与高频超声依赖基础状态的双向效应（Prieto）支持独立的 K 电导和温度路径。没有足够证据确定在 LCN 中哪一类细胞会先兴奋或抑制。
4. Yu 的 PRF 类型差异和 Sherman 的不同 PRF 招募异质细胞，不允许把 PRF 当作普适 E/I 选择器。需使用同细胞类型、多声学实测点的响应面，独立动物外部验证。
5. 已有清醒小鼠小脑皮层 Ca 响应（Xu）提示从上覆PC/GrC间接改变DN输入的竞争路线；它不能填补 DN_E、DN_I_local、DN_I_NO 的 pre/during/post 单细胞数据空白。
6. 所有原始研究的声学量、模型假设、温升和实验条件均有独立适用范围；在实际 LCN 标定、细胞身份、因果干预数据齐备之前，所有上述通道在本项目均为 hypothesis-only，定量标定 blocked。

### 4.3 听觉、偏焦与胶质机制：原始研究逐条证据台账

**读取约定：** 本节以可核实的原始论文（期刊版、作者原始预印稿、勘误）为依据；NR 表示本次未从原文可靠抽取或未报告，不能解释为零；NA 为对该实验设置不适用。压力仅保留作者报告的定义和测量位置，非脑内实测一律不作脑内剂量。图中未明示的数值不数字化猜测；n 均注明动物/细胞/记录/电极的统计单位。此组研究无小鼠 LCN 鉴定细胞的直接 TUS 因果证据。按第0.1节均为C级代理（无A）；所有 TUS 参数迁移至 LCN 均为 blocked。

| 研究及原文位置 | 动物、脑区、状态、样本 | 声学条件（仅属于该研究） | 主要结果、控制、证据边界 |
|---|---|---|---|
| **Sato et al. 2018**, Neuron 98:1031–1041.e5，[DOI:10.1016/j.neuron.2018.05.009](https://doi.org/10.1016/j.neuron.2018.05.009)，[全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8127805/)，Fig.2–5，Fig.S1–3，STAR Methods | 成像雄性 Thy1-GCaMP6s GP4.12Dkim 小鼠，>20周、>35g，颅骨磨薄约50 µm；EMG 雄性 C57BL/6J 8–12周、25–30g、完整颅骨；准备异氟烷2%、实验0.6%。靶向后部视觉皮层；宽场 Ca 成像、前肢 EMG；非类型鉴定单细胞。Fig.2/4成像 N=10，Fig.2听觉侧偏 N=7；Fig.5化学致聋 N=8、盐水 N=7、去耦合凝胶 N=5。 | 500 kHz、PRF 1500 Hz、每脉冲100周期＝0.2 ms、DC 30%、120脉冲/80ms；I_SPTA 0.034、0.11、0.38、1.3、4.2 W/cm²；自由水场标定光纤水听器（NPL标定），焦斑直径4.4 mm，焦距25 mm。明确脑内PNP/局部ΔT/恢复温度 NR；Fig.S2/S3离体耳蜗声学测量非活体剂量。 | Fig.2–4：超声与可闻声的远隔皮层时空活动相似，存在耳侧偏；Fig.3对比4.2 W/cm²超声、108 dB声音；Fig.5超声/声音运动反应均被化学致聋削弱，脱耦合控制。未抽取图示精确效应量，不能把群体Ca或EMG换算为神经元放电。**C：证明听觉混杂足以产生远隔网络活动，非证明所有局部 TUS 都由听觉驱动。** |
| **Guo et al. 2018**, Neuron 98:1020–1030.e4，[DOI:10.1016/j.neuron.2018.04.036](https://doi.org/10.1016/j.neuron.2018.04.036)，[期刊原始摘要](https://pubmed.ncbi.nlm.nih.gov/29804919/)，[作者原始预印稿 v2](https://www.biorxiv.org/content/10.1101/233189v2.full.pdf)，[勘误10.1016/j.neuron.2018.07.049](https://doi.org/10.1016/j.neuron.2018.07.049)，Fig.1/4/5/7、Table S3 | 麻醉豚鼠，A1、中央下丘 ICC、初级体感皮层 SC1 等；多位点胞外记录，非细胞分型；Fig.1示例32个记录位点，A1和ICC同时记录N=2；Fig.5B SC1 N=7，5C N=4。年龄、性别、麻醉剂剂量及整体动物总数 NR。 | Fig.1C示例220 kHz，100 kPa、0.1ms单脉冲、500ms试次间隔（不是train）；Fig.4示例100kPa、10ms PD、500ms TD；Fig.5B 200kPa、PRF1kHz、PD0.5ms、20脉冲、6s试次间隔（脉冲组约20ms，DC50%）；220kHz载频来自原图，不外推至全部设置。压力符号/局部温升 NR；部分为暴露脑表面上耦合，并非完整颅骨。 | Fig.1视觉示例超声及70dB SPL宽带声均激活A1所有32记录位点；Fig.4听神经切断去除大部分响应；Fig.5B激活SC1位点比例平均60.3%（N=7）；Fig.7移除耳蜗液使A1/SC1超声反应消失。勘误明确Fig.7B左右原标错（左A1、右SC1），SC1移除前61.5±7.2%（非±70.2%）。**C：耳蜗机械传递混杂的强因果证据；豚鼠、异脑区，不得转为LCN阈值。** |
| **Mohammadjavadi et al. 2019**, Brain Stimulation 12:901–910，[DOI:10.1016/j.brs.2019.03.005](https://doi.org/10.1016/j.brs.2019.03.005)，[全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC6592746/)，Fig.1–4；Experimental design、Supplement Fig.S1；[作者原始预印稿](https://www.biorxiv.org/content/10.1101/428342v1.full.pdf) | 雌性小鼠32只，8–12周22±4g（WT C57BL/6 21，TRIOBP纯合7，Samba LOXHD1纯合4）；ABR麻醉氯胺酮/赛拉嗪100/10 mg/kg，EMG 67/6.7 mg/kg。Exp1A WT/聋各7、1B各4；Exp2 WT N=8；Exp3原稿每组4；Exp4 WT N=6。运动靶/前肢EMG及ABR，无单细胞。 | 500kHz平面V301、5或15mm水填充波导；光学水听器在水中距波导出口约2mm标定；作者忽略颅骨衰减，不能作脑内压力。Exp1A 80ms矩形CW，1/2.79/3.78 W/cm² (I_SPTA)，Exp1B 2.79；Exp2/3等I_SPTA=2.9、80ms，矩形CW、PW1.5kHz、PW8kHz、平滑CW (双12ms ramp)，PW DC80%（计算PW=0.533/0.100ms）；Exp4 80/160/320/640ms，I_SPTA=2.9。PNP/局部ΔT NR，体温监测非脑内测温。 | Fig.1两遗传致聋仍可诱发运动；Fig.2不同包络ABR，平滑CW消除可检ABR；Fig.3平滑CW仍有运动反应，作者原稿两因素ANOVA听力组差p=.635（此非等效检验）；Fig.4比较运动持续时间与刺激持续时间、零输出sham。**C：在该设置外周听觉非运动反应的必要条件，但仍未定位到特定直接神经元，体感/温热/离焦作用不能排除；与Sato不矛盾。** |
| **Kop et al. 2024**, eLife，[DOI:10.7554/eLife.88762](https://doi.org/10.7554/eLife.88762)，[原文](https://elifesciences.org/articles/88762)，Table1、Fig.3–5/7、Appendix5/7 | 清醒健康成人，4实验3地点；ExpI n=12 (4女,25.9±4.6岁)，II n=27 (13女,24.1±3.7)，III n=16 (8女,31.4±7.9)，IV n=12 (11女,23.0±2.7)。M1手运动区、对侧面运动区主动控制、白质偏焦区；TMS-MEP/主观听感，无单细胞。 | Table1 ExpI 500kHz/0.3ms/1kHz/30%/100或500ms/I_SPPA自由水32.5或65 W/cm²/P1.02或1.44MPa；II 250kHz/0.3ms/1kHz/30%/500ms/6.35或19.06/P0.45或0.78；III500kHz/0.1ms/1kHz/10%/500ms/9.26/P0.54；IV250kHz/0.3ms/1kHz/30%/400ms/4.34、8.69、10.52/P0.37、0.53、0.58。表头PRF单位与数值表观冲突，以Fig.7明确1000Hz为准。Appendix5仿真声/热场，不是实测脑温。局部ΔT数值 NR。 | 对比on-target、active control、声音独立sham及TMS baseline；时间锁定/连续听觉遮蔽，ExpIII比较声音长度/频率，ExpIV不同响度；Fig.4运动抑制与听觉刺激时长相关，并非只在靶点出现。精确效应未经数值表核对。**C：支持听觉控制需主动匹配，不是LCN细胞效应，亦不意味着所有人体/动物TUS无直接作用。** |
| **Oh et al. 2019**（并非2024），Current Biology 29:3386–3401.e8，[DOI:10.1016/j.cub.2019.08.021](https://doi.org/10.1016/j.cub.2019.08.021)，[机构托管原文](https://centers.ibs.re.kr/Upl/downfile/Ultrasonic%20Neuromodulation%20via%20Astrocytic%20TRPA1.pdf)，[2020勘误10.1016/j.cub.2020.02.042](https://doi.org/10.1016/j.cub.2020.02.042)，STAR Methods e4/e7、Fig.6/7、S1B | 包括大鼠脑片MEA、细胞培养、HEK表达及小鼠体内运动反应；小鼠海马CA1免疫电镜雄性hGFAP-GFP 8–10周N=3（**不是全部实验的N/年龄**）。MEA 33℃恒温；体内麻醉与各电生理动物/细胞n及效应量 NR。 | 脑片MEA：500kHz、1.16kHz PRF、20.97µs PD、约2.43% DC（计算）、11.52kPa spatial peak pressure，3min train/3min基线。体外Ca成像pMUT：430kHz、2kHz PRF、0.25ms PD、50%DC（计算）、100ms train、67.3kPa@66V。离体鼠颅骨扫描经校准针水听器、0.5mm步长，S1B；不是用户装置标定。超声期脑内温升、体内PNP/完整体内脉冲参数 NR。 | MEA阻断TRPA1（HC030031）、Best1/氯通道候选阻断、NMDA受体阻断；胶质TRPA1–Ca²⁺–Best1–谷氨酸–NMDA介导兴奋，Fig.6 Best1 KO尾运动减弱，Fig.7作者机制图。听觉主动控制 NR；细胞/脑片层面的通道机制不受耳蜗环路直接牵涉。**C：胶质兴奋机制代理，不能简化成胶质TRPA1必然抑制LCN，也不能把11.52kPa解释为小鼠LCN有效压力。** |
| **Mishima et al. 2024**, Frontiers in Cellular Neuroscience 18:1361242，[DOI:10.3389/fncel.2024.1361242](https://doi.org/10.3389/fncel.2024.1361242)，[原文](https://www.frontiersin.org/journals/cellular-neuroscience/articles/10.3389/fncel.2024.1361242/full)，Methods、Fig.1–5、Fig.S1 | C57BL/6J新生P0小鼠海马神经元/星形胶质细胞共培养，14–21DIV；无胶质组使用E17胚胎（需留意神经元来源的差别），星形胶质层GFAP+约90–95%，无胶质组<1%；记录期NA麻醉（取材低温麻醉）。单次刺激放电n=8，膜电位n=13；Fig.2D control n=25，PW×10 n=9，PW×20 n=19；Fig.2H control n=5/bicuculline n=8；以上为记录而非动物数，动物数 NR。 | 5MHz、2mm探头、距样品3.5–4.5mm、最大约150kPa、FWHM2.1–2.2mm；实验正峰值100kPa；单组PW 0.5ms×200，100Hz、5%DC、2s，作者I_SPPA .38、I_SPTA .0192 W/cm²；报告的PII单位值与时长/强度代数不相符，故不用于剂量换算。CW 100ms/100%DC、I_SPPA .7 W/cm²；重复PW每10s，×20持续约192s。正峰压不是PNP，温升NR。 | 单次PW无AP频率变化(p=.4169)、膜电位变化(p=.06271)或微小突触电流改变。反复PW×20后8–10 min平均自发放电约减半，记录期内未见恢复；×10较弱，重复CW无效。Fig.2H bicuculline(10µM)阻断；低剂量gabazine(500nM)偏phasic阻断不消除抑制；Fig.3 mIPSC无明显变化；Fig.4无胶质组不发生抑制、TRPA1激动剂AITC(100µM)模拟、HC-030031(40µM)阻断。Fig.5支持tonic GABA_A电流升高。未直接证实GABA_B，亦未区分释放/摄取改变的全部因果路径。**C：分钟级、重复脉冲依赖的胶质/环境GABA抑制代理；不是快速负电流或LCN直接标定。** |

**机制对读：** Oh 2019 与 Mishima 2024 方向相反并非矛盾：物种/脑区/制备/载频/刺激组织/量测窗口均不同；胶质 TRPA1 的下游可以是兴奋性谷氨酸传递，也可在另一系统与 tonic GABA_A 抑制相关。不能用单个固定符号或“胶质慢效应必抑制”替代。本项目中星形胶质通路的正负和时间常数均为 hypothesis-only；预注册 fast excitation 与 tonic inhibition 双重机制对照。

### 4.4 小鼠深核相关回路原始研究：仅作为非超声结构与动力学先验（B-R，Best大鼠为C）

| 文献 | 可使用的原始结果 | 不能推断 |
|---|---|---|
| Najac & Raman 2015, J Neurosci，[DOI:10.1523/JNEUROSCI.3583-14.2015](https://doi.org/10.1523/JNEUROSCI.3583-14.2015)，[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC4293410/)，Fig.1–4 | 小鼠断奶阶段外侧/间位核，IO逆行标记NO。细胞贴附自发频率 NO 19±1 Hz (n=51)，大细胞 47±8 Hz (n=13)，最大可维持频率约70与400Hz；PC→NO电刺激IPSC衰减37±6ms，光刺激23±7ms，较大细胞2±0.2ms；20–150Hz输入产生时间总和。研究条件下NO未见明显持续反跳。 | 可按投射身份区分慢NO与快速大细胞的输入滤波；大细胞不能自动等同全部E；不能复制数值至成年SCA；NO超声响应未测。 |
| Husson et al. 2014, J Neurosci，[DOI:10.1523/JNEUROSCI.0401-14.2014](https://doi.org/10.1523/JNEUROSCI.0401-14.2014)，[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC6608357/) | GlyT2-Cre小鼠间位/外侧核切片，光遗传激活局部来源抑制，核内IPSC快（3.07±.99ms；PC IPSC2.67±.66ms），甘氨酸受体分量约15%，其余主要GABA_A。 | 核内GlyT2也包括可能不同输出的细胞；不能把甘氨酸分量当连通概率、所有DN_I_local的同一受体动力学，更不可视为超声优先招募证据。 |
| Person & Raman 2012, Nature，[DOI:10.1038/nature10732](https://doi.org/10.1038/nature10732) | 小鼠核神经元接受约40个PC强快速收敛，研究测得IPSC衰减约2.5ms；同步PC抑制输入可精细组织核放电时序，异步输入则偏持续抑制。 | PC平均频率下降≠核频率必升；输入协方差、同步率和pause须保留，不直接迁移所有连接权重。 |
| Prekop et al. 2018, J Neurosci，[DOI:10.1523/JNEUROSCI.1456-18.2018](https://doi.org/10.1523/JNEUROSCI.1456-18.2018) | Sox14标记抑制性群体、外侧/间位核中与Gad1高度重叠，投射主要至对侧IO。 | Sox14/Gad1不是无歧义投射标签，Lat_I_NO仍需逆向追踪确认，不合并Lat_I_local。 |
| Best & Regehr 2009, Neuron，[DOI:10.1016/j.neuron.2009.04.018](https://doi.org/10.1016/j.neuron.2009.04.018)；Lefler et al. 2014, Neuron，[DOI:10.1016/j.neuron.2014.02.032](https://doi.org/10.1016/j.neuron.2014.02.032) | 前者大鼠核橄榄突触高频输入（>10 Hz）异步、持续 GABA 释放；后者投射光遗传干预显示抑制可降低IO有效电耦合及改变亚阈振荡。 | 不能用即时负电流代表NO→IO；保留异步释放、慢效应和IO同步机制，并保留物种限制。 |
| Najac & Raman 2017, J Physiol，[DOI:10.1113/JP274598](https://doi.org/10.1113/JP274598) | 小鼠攀缘纤维侧支直接兴奋核细胞，P12–14 evoked EPSC常>1nA、P20–60约350pA，估计收敛从约40降至8；与PC抑制共同决定净反应。 | IO不仅通过PC复杂脉冲反馈，直接CF collateral应考虑；年龄未定时不可硬编码。 |

**SCA亚型不明的反向实验证据：** Mayoral-Palarz et al. 2022 [DOI:10.1242/dmm.049514](https://doi.org/10.1242/dmm.049514)，[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC9367011/) Fig.3E–F：CMVMJD135 SCA3转基因小鼠在清醒头固定静止状态，DCN胞外记录，未按LCN三类细胞分型。12周 WT→SCA3放电71.9±18.9→53.4±21.5 Hz（WT 6只/39细胞、SCA 8只/33细胞）；34周74.1±19.8→64.7±19.8 Hz（WT 12只/33细胞、SCA16只/65细胞）；60周80.3±26→63.9±19.2 Hz（WT5只/24细胞、SCA3只/25细胞）。对应ISI-CV由.371±.114→.648±.199、.427±.054→.599±.170、.421±.121→.599±.152。相反，Shakkottai et al. 2004 [DOI:10.1172/JCI20216](https://doi.org/10.1172/JCI20216) 通过人为削弱DCN SK电流产生共济失调并增加自发放电。前者为特定SCA3病模（非LCN细胞型），后者为SK驱动的因果模型（非所有SCA）。**这两者足以否定“所有SCA必然因PC抑制下降而DN_E高频”的普遍假设**，不证明当前未定亚型的任何方向。疾病标签在真实动物基线数据之前只能为synthetic perturbation。


### 4.5 新近相互制约证据（2023–2026，避免仅凭2018早期研究归因）

- **Guo et al. 2023**, iScience 26:108372，[DOI:10.1016/j.isci.2023.108372](https://doi.org/10.1016/j.isci.2023.108372)，[全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC10690554/)，Fig.1–2/5、Fig.S3、Discussion。清醒、诱导性致聋 Pou4f3+/DTR×Thy1-GCaMP6s 小鼠，脑皮层宽场钙成像；以 DT 消融毛细胞，设未致聋遗传/盐水组和90dB声音/光、sham，确认诱导致聋。成年雌雄、>8周、20–35g；Fig.1各组N=10，Fig.2各组N=6；整体N、可鉴定细胞n、局部温升数字NR。注意DT不仅消融耳蜗亦影响椭圆囊毛细胞（Fig.1A），SCA运动/前庭解释需独立对照；270/916kHz、CW 500ms、100%DC、无PRF，报道压力范围100–2400kPa；清颅制备下270kHz 500kPa以内显著降低偏焦活动，916kHz至900kPa消除可检离焦活动，270kHz波束横向压力FWHM约8.85mm、916kHz约1.4mm。压力为原文峰值负压。在TPX窗/916kHz条件，Fig.S3至1300kPa/ISI155s未检出直接皮层激活，随压力焦点荧光下降受温度敏感性影响；Fig.5更高暴露出现约200%峰值ΔF/F及约1min传播的异常去极化并有组织损伤。**C：温度引起荧光变化不能自动判为神经抑制；高压诱发放电/荧光并不等于有效无损伤调控；这些非LCN试验暴露亦非本项目剂量/伤害界值。**
- **He et al. 2026**, Advanced Science 13:e15991，[DOI:10.1002/advs.202515991](https://doi.org/10.1002/advs.202515991)，[全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC13159160/)，Fig.2–3、S4。致聋小鼠V1双光子钙成像，检测场整体和稀疏神经元；总计雄性C57BL/6小鼠39只，8周购入、20–25g；Fig.2F视觉对照及Fig.2G–H超声对照各N=7，每组9试次；记录期未明示麻醉，手术为氯胺酮/赛拉嗪；各细胞n、局部温升数值NR。玻璃窗而非完整颅骨，窗造成实际声场衰减约43.75%（原文Discussion），水听器驱动电压标定见Methods 4.3/4.4。1MHz、负峰值0/69/178/315/450kPa、PD50ms、PRF10Hz、DC50%、500ms、刺激间隔30s。315kPa下约0.6129%细胞被作者按Ca响应标准识别为超声敏感，450kPa约1.144%，总体稀疏<1.5%；作者以刺激后3s内且试次响应率>30%认定（Methods4.8），并非已测膜通道开闭或逐脉冲锁相，双光子采样3Hz；不能把这些比例当LCN普适募集概率。与未聋组比较，在178kPa整体钙信号反而更高（p=.0072，本文设置），支持听觉输入可与局部输入相互作用。**C：同物种、不同脑区、Ca成像间接电生理；以小群神经元而非群体平均值识别直接效应，对LCN有设计启发而非参数迁移依据。** 2023宽场未检出与2026双光子检出稀疏细胞并不等价于学术矛盾，测量分辨率、波形、制备及压力等均有差别。


## 5. LCN 细胞身份及最小闭环：非超声结构先验与待辨识连接

按功能和投射分群，不以细胞大小或 GABA/Gly 染色单独确定身份。Kebschull et al. 2020, *Cerebellar nuclei evolved by repeatedly duplicating a conserved cell-type set*, [DOI 10.1126/science.abd5059](https://doi.org/10.1126/science.abd5059)，Fig.1–4 单细胞转录组与投射，提示细胞类群远比三群复杂。三类是工程降阶，不是完整分类。

| 边/类群 | 建模原则 | 证据等级及验证 |
|---|---|---|
| Lat_E | 谷氨酸能 Slc17a6/VGLUT2 + 位置与外投射（例如丘脑逆标），不能将全部兴奋性细胞都视为丘脑投射；分开兴奋性细胞异质性 | B-R；身份验证、补齐 I–F、Rin、C、AHP、反跳 |
| Lat_I_local | GABAergic/glycinergic 局部功能层，与 GABA 标记的 NO 不等同；Sox14/Gad/GlyT2 标签需结合形态、轴突、逆行示踪与功能突触；也存在其他抑制投射，不能把所有 IO 阴性就是局部 | B-R + U；配对电生理、光标记、局部轴突重构 |
| Lat_I_NO | 逆行 IO 投射标签＋细胞类型确认；与大型细胞的抑制输入时间过程显著不同 | B-R，Najac & Raman 2015；局部侧支待实测，不默认与 local 相同 |
| PC→Lat 各类 | GABA_A 主导抑制，按类群分别拟合突触时程、汇聚、短时塑性及同步结构；不能用六个独立PC却宣称四十独立汇聚来源，也不能把PC总率等同有效抑制 | B-R，Person & Raman 2012，Najac & Raman 2015；实际连接和调制需核验 |
| MF→Lat | 候选谷氨酸能侧支输入，区分外周/前庭/脑桥等输入，AMPA/NMDA 及短时可塑性依类型校准；MF→PC 经过颗粒细胞/PF 等中间层 | B-R/具体类型U；来源示踪和诱发EPSC |
| IO→PC、IO→Lat | CF→PC 复合峰及年龄依赖核团侧支；不要将CF对核团的直接兴奋与经PC的间接抑制混同 | B-R，Najac & Raman 2017 |
| Lat_I_local→Lat_E | 候选 GABA/Gly 局部抑制；GABA_A 与 GlyR 成分及延迟分开；不能直接拿群体光激活占比作为单突触权重 | B-R（Husson 2014）；目标LCN连接概率/权重U |
| Lat_I_NO→IO | GABA能抑制回路，纳入异步释放和 IO 电耦联；IO→PC→Lat 回程可发生方向反转 | B-R/跨物种C（Best & Regehr, Lefler 等）；投射特异阻断、IO spike/同步 |
| Lat_E→丘脑 | 谷氨酸能核丘脑输出，经丘脑至皮层及其它反馈，输出读数不是实际运动恢复 | B-R；逆标识别与靶特异诱发EPSC |
| Lat_E→Lat_E/I、Lat_I→Lat_I | 缺乏本项目匹配的逐边直接定量证据，不采用任意全连接、共享延迟或共享权重 | U；连接作为结构候选，网络敏感性分析不能验证其存在 |

感觉通路独立建模：耳蜗/前庭受体→脑干/中枢感觉网络→相关 MF 和 PC/IO 输入（具体连接和延迟待实测）；躯体振动→躯体感觉通路→小脑输入。上覆皮层偏焦作用是 PC simple/complex spike、同步和 PF/局部抑制的变化；不等于 MF/PC 都被统一增加发放。丘脑作为输出层，必要时添加反馈但不预定义回路增益。

SCA 亚型未定：应先建立 WT 参考网络和疾病候选情景，再按基因型、周龄、病程、区域及性别收集数据；SCA3 研究存在 DCN 平均发放降低与变异增大的实例（见证据卡），故不采用“所有 SCA 都是 PC 抑制下降→DN_E 高频”的普适前提。不将 PC 数量、突触数、释放概率和权重同时任意乘折减系数，否则可能把轻度单项变化乘成严重断路；必须分别验证。至少分解 PC 细胞/轴突存活、突触有效性、simple/complex spikes、时间相关性与内在电生理，独立估计。

## 6. 双向机制竞争矩阵：可证伪预测

下表均为**条件预测（H）**；方向指在其它因素不变、候选机制占主导时，不代表已观测。CV、burst 等受基线频率、抑制模式和分析窗口影响，没有普适单向预测；应测量并模拟同时匹配而不是任意设定。证据级别指现有机制依据而非小鼠 LCN TUS 认定：当前机制参数全部 U。

| 假设及代理证据 | 刺激期间/时间特征，辅助细胞指标 | 刺激后、E与I相对变化的条件预测 | 最小鉴别实验与反证 |
|---|---|---|---|
| H1 快速非选择性阳离子机械门控（Piezo1/2、TRP，Zhu/Yoo C） | inward current、Rin变化、阈电流可能↓；若受包络门控，onset短、相位集中，可能有固定时序而均率不变；burst/pause/CV2取决于阈与相位 | 快速通道关闭则回归；若有Ca依赖适应可出现双相，三类中效应大小由表达、力学、状态决定，不预设E>I | 目标LCN切片身份鉴定、同步测温与局部压力；突触阻断保留膜电流；机械通道候选特异敲除/拮抗及救援、I–V和换离子；若锁相随驱动伪迹或突触阻断消失、不见内在电流，则削弱H1局部解释 |
| H2 机械敏感K电导（K2P/TRAAK/TREK等，Sorum D/C；Prieto C） | outward K current、输入电阻降低、阈电流增加、I–F改变，低活动可能pause；高活动下若缩短AP/恢复Na可用性，反可促进频率/规则性。K2P不必引起真实AHP增加 | 快速K门控关闭则快速恢复；持续 AHP/反跳需额外动力学；E/I差异取决于各自EK、K/Na通道和基线去极化 | 同类不同背景电流与I–F、AP宽度、AHP、Rin、I–V及EK依赖；阻断/敲除特定K通道；匹配热、验证动作电位波形。若反转电位非K且效应不随K机制操作变化，反对该解释 |
| H3 Lat_I_local招募（Husson B-R 非TUS） | I_local先兴奋，Lat_E抑制性事件增加、随后pause；可能有包络相位差或复杂CV2，E可因短暂同步抑制后精确放电 | I_local恢复后解除抑制/反跳（依细胞低阈Ca/Na，不是必有）；E下降与I_local↑时序相关，NO不要求同向 | 身份与配对/光标记；E膜片GABA_A/GlyR IPSC；局部投射特异沉默或阻断；在其它直效保持时E抑制显著减弱才支持，而仅二者均率反相关不足 |
| H4 Lat_I_NO→IO反馈（Najac B-R；Best/Regehr C） | NO变化可先于 IO 放电/电耦联与 PC complex spike 改变，继而间接改变 Lat；方向依反馈路径 | 闭环延迟可引发后续pause、同步/反跳改变，E和两I可同向或异向；不预设NO必抑制或增加 | 逆标NO，PC complex spike、IO同步；投射特异NO→IO沉默；固定/重放IO或PC输入。若阻断后LCN响应不变且IO/PC不变，削弱此环路作为主因 |
| H5 偏焦 PC/上游 MF（Asan/Xu C） | PC时序或频率、皮层Ca、MF输入先变化；E和两I受不同突触动力学，可能呈反相或同相；锁相可能由上游继承 | 上游输入的持续或短时塑性可产生恢复差异，平均率不变也可明显改变CV2/burst/pause | 目标及偏焦个体声场；同步PC simple/complex与MF/EPSC；输入钳制/动态钳重放；偏焦复制且固定输入后效应消失支持间接机制 |
| H6 胶质TRPA1→环境GABA_A（Mishima C） | 单次短刺激或可无即时放电/phase-lock；重复累积 tonic holding current、Rin下降，shunt/超极化取决于E_GABA；pause↑、均率↓但CV2不定 | 有延迟、分钟级持续在培养研究中存在，目标τ未知；E/I均可依受体表达受抑。Oh 2019还提示胶质谷氨酸兴奋的竞争途径 | 细胞外GABA及tonic holding current、胶质Ca、GABA_A适当阻断、TRPA1条件操控和谷氨酸/NMDA对照；GABA_B独立核查，不预设。若单次短锁相快速可解释全部效应且无tonic变化，削弱慢GABA主因 |
| H7 Ca-K/AHP、Na失活/恢复（内在状态，H） | 先激活Ca或高频burst，之后适应、频率下降、ISI延长；锁相可渐弱，AHP/阈电流和Rin可能变化 | AHP延长、pause、rebound或恢复通道时程依基线；不同细胞Ca负荷/通道谱导致差别；可无外部GABA电流 | Vm/Ca同步、控制spike数和基础电流、必要时Ca-K特异阻断与温度匹配，I–F和AHP；GABA阻断后仍有Ca依赖post而通道操作减弱，支持H7；将所有post设为即时负电流无法检验 |
| H8 sensory-auditory/体感/前庭（Sato/Guo/Mohammadjavadi/Kop C） | ABR/脑干或感觉诱发信号先行，取决于包络边沿、PRF与状态；可有锁相及网络级率、CV/暂停变化，不能由均率辨别 | 输入驱动及适应可能持续；E/I变化随感觉网络与PC/MF，不对应局部机械阈 | 匹配听觉主动sham、听觉控制并验证ABR、体感振动/前庭对照、平滑/矩形包络与实测波形；无ABR不排除其他感觉；若局部阻断/局部压力变化仍能解释剩余效应，可支持另一成分 |
| H9 热（Baek 2021 B-T、Prieto C） | ΔT、dT/dt随积累，依温敏通道/突触、基线状态；常见缓慢变化但不可规定方向，无需脉冲锁相 | 恢复可能跟随局部热过程，热与适应可并存；E/I差异需温度-I–F实测 | 温度时间-空间匹配、独立热源、声学匹配不同热累积；热对照复制则支持，热匹配后剩余仅反对纯热，非证明机械 |
| H10 伪迹或设备耦合（C/D） | 电信号与触发同步、空浴也见、spike波形污染、膜片seal/串联电阻改变 | 关闭驱动即消失或持续电极位移；可制造虚假E/I差异（波形分类偏误） | 空浴、dead preparation/等效电负载、隔离、独立电压/振动记录、光学交叉验证与盲阈值；先排伪迹再评价生物机制 |

激发或抑制的**判据应是实际细胞在固定时窗的变化**，不可把通道名字等同于放电方向。如通道类别是K、其电流为外向，在高去极化状态仍可能通过AP复极/Na恢复增加重复放电。GABA_A 电导增加在E_GABA接近或高于休息膜电位时可能主要通过shunting减少输入增益；应测 E_GABA，不固定为普适 −70 mV。TRPA1 本身不是“抑制性胶质通道”。将Ca-K适应与胶质tonic GABA放入不同状态和不同观测方程。

## 7. 五条竞争路线与最小实验（顺序式，不是动物施刺激处方）

共同物理时间轴包括每脉冲实际起止和包络、train起止、两次train间隔、全程热和记录时标；用同一触发源监测发生器、实际探头驱动、声学测量和记录系统时延。每只动物记录经验证的个体声场、图谱配准、目标/非目标声学和热历程、ABR/体感评估。操作者、记录分析盲法；实验剂量/动物福利与干预按批准方案和专门技术标准审查，当前不制定治疗强度或通用安全阈。

| 路线 | 设计 | 可辨识性/混杂 |
|---|---|---|
| direct-LCN | 焦点对准LCN；实测/估算不确定度明确；同步标记Lat_E/I_local/I_NO，以局部突触阻断、细胞内电流和膜物性测量验证直效 | 整体效应≠直效；另有上覆皮层、耳蜗、热与电学暴露 |
| sensory-auditory | 在不产生目标脑超声的声/骨传导主动sham中匹配听觉时间与反应；ABR及感觉诱发电位；特定耳聋/听觉操控验证 | 耳聋可影响发育/网络、前庭或基线步态；听觉掩蔽/ABR无响应≠全感觉关闭；体感振动另臂 |
| off-focus | 配准后的偏离LCN焦点，量化目标低暴露与上覆PC、邻核、耳蜗/脑干、副瓣暴露；适当时单独皮层焦点 | 偏焦不是零剂量，也不天然等声，需比较完整暴露分布而非单纯“向外移几mm” |
| thermal | 无目标超声的独立温变控制，尽可能匹配目标和沿途的ΔT(t)、升温率、空间分布及恢复；记录同波形不同热累积 | 热曲线无法完全匹配时报告残差；温升匹配不等于组织应变匹配 |
| sham | 同固定、耦合、操作、麻醉和随机化，仅声输出关闭；另设主动sham及等效驱动/电学隔离 | 被动sham仅检验操作和漂移，不足以控制可闻声、振动或发热 |

**包络对照：** 矩形和有斜坡的平滑包络按真实水听器波形比较。在尽可能匹配载频、峰压、包络持续时间与总输入能量的条件下，核对实际脉冲频谱、ABR、机械和热历程；当这些条件无法同时匹配时，预先声明主要匹配量及残差，不认为改包络只改变听觉。选择少量有信息的独立PRF/PW设计（固定DC或固定PW各一层，非把DC作为第三个独立自由变量）。

### 阶段与门槛

1. **A0 物理台架：** 校准水听器和全测量链、驱动–压力曲线、重复扫描；成对离体颅骨、k-Wave声场验证及个体解剖配准；以独立热测校验模型；检查电泄漏及换能器/记录同步伪迹。提交校准、位置、暴露和不确定度。门槛：独立条件重复验证、量纲一致、三维地图与温度原始序列备齐。没有这些不能进行声学剂量标定。
2. **A1 WT 身份鉴定与离体LCN电生理：** 在经校准且热/电伪迹受控的离体装置，对三类细胞分开测 baseline 与 pre/during/post；静息/自发状态、I–F、Rin、阈、AP/AHP、突触电流、相位锁定；有效膜机制用突触阻断和相应通道/遗传操控分离。离体声场必须重新标定，不直接代表在体。门槛：至少有每类多个独立暴露点及足够独立动物/批次，方向和时程可复查；若无效应，报告置信区间和检出能力。
3. **A2 WT 在体路线区分：** 上表五路线随机交叉或独立分组，辅以平滑包络、体感/前庭控制和耳蜗验证。至少获取刺激前基线、全刺激期、多个post时窗直至恢复或右删失；同步PC与目标核/IO，检查响应伪迹。门槛：效应大小/时间对照及残余路由可辨识，不用 EEG/MEP 代替身份记录。
4. **A3 选定 SCA 亚型与病程：** 独立WT/疾病基线，确认突触输入和内在参数变化，重复同一五路线设计，分组控制鼠龄、性别、行为/麻醉。进行 PC 和 MF 固定输入/重放、内在参数交换、I_local 沉默、I_NO→IO 投射特异沉默、感觉控制及闭环机制检验。动物实验的“固定内在参数”只能通过具体可实现的动态钳或条件操控近似；模型交换不是等同的动物操作。
5. **A4 独立验证：** 预留整只动物及独立校准批次，不共享任何拟合信息。在多于一个暴露点验证各类细胞全时间过程、机制消融的改变、PC/IO/丘脑网络读出。仅在模型预测和因果验证均通过后，讨论参数选择；不把电生理变化自动解释为行为获益。

## 8. 数学模型：从工程 signed current 到可辨识电导—网络架构

### 8.1 共享物理时间轴、分布式驱动与三类独立响应面

对每个细胞 c、动物 a 和位置 x_i，保存真实曝光描述 z_i(t)= [P_+, PNP, f_c, PRF, PW, DC, T_train, envelope, ΔT_i(t), baseline_state, history, genotype, age]。P_+和PNP由实际波形或经验证预测得到；载频不是PRF，PW是burst宽度，DC对非矩形需明确定义。状态包含 pre-rate、膜电位、R_in、初始Ca/适应、局部输入及麻醉/行为；变量存在结构相关（DC=PRF×PW），只在合法参数流形上构建模型。三群 c∈{Lat_E, Lat_I_local, Lat_I_NO} 各自的 F_c^fast、F_c^K、F_c^tonic，状态向量与感受不同，不共享一个带符号 gain 或固定极性；支持域按每类、物种/脑区、基因型和状态分别定义。

允许多层表达：
- level 0: hypothesis-only，使用明确无量纲变量及符号/机制组合扫描。不解释成绝对压力、细胞响应或疾病治疗。
- level 1: 目标同类型实际曝光数据拟合，有重复及误差区间（不是从代理文献抄参数）。在实测且确有邻近样本支持的联合空间内插值；不能用各变量独立min/max组成未覆盖的笛卡尔盒。连续变量可在标准化后检查凸包、局部邻域支持及估计误差，分类状态严格匹配；高维稀疏或单参数点一律不给插值权限。重复同一剂量不构成多个独立参数点。
- level 2: 新动物前瞻验证与机制干预通过；在验证域内才允许条件性预测。暂时 level 0；physical response 为 blocked。代理文献仅限定竞争模型，不改变授权状态。

### 8.2 基础细胞方程与四状态支路

保留电导型积分发放框架作为快速网络层。令电导单位 nS、Vm/E 单位 mV、电流 pA、C pF、时间 ms（保证1 nS×1 mV=1 pA；pF×mV/ms=pA）。对细胞 i：

```math
C_i dV_i/dt = -g_L (V_i-E_L)
              - sum_j g_ij(t) (V_i-E_ij)
              - g_fast_exc,i (V_i-E_cat,i)
              - g_K_mech,i (V_i-E_K,i)
              - g_GABA_tonic,i (V_i-E_GABA,i)
              - I_adapt,i + I_bias,i
```

所有实际电导非负；若是相对于基线的变化 Δg，则可以正负变化但总g≥0。E_cat、E_K、E_GABA根据同类细胞离子状态及实验约束。混合离子通道不能一律设 E_Ca=+120mV；非选择性阳离子电导与Ca分数分别估计。V≥V_th 时发放、复位及不应期是 LIF 工程规则，不是观测的生物动作电位或AHP。各时程在后续使用多区间实际响应辨识：

```math
tau_fast,c(z,h) da_f/dt = a_f_inf,c(z,M,h) - a_f
tau_K,c(z,h)    da_k/dt = a_k_inf,c(z,M,h) - a_k
g_fast_exc = gbar_f,c * a_f; g_K_mech = gbar_k,c * a_k

dA_Glia/dt = F_TRPA1,c(z,M,T,state) - A_Glia/tau_glia
dG_ext/dt = R_GABA(A_Glia,history) - U_GABA(G_ext)
tau_G,c dg_GABA_tonic/dt = g_inf,c(G_ext,state) - g_GABA_tonic

tau_s ds/dt = -s + F_sensory(auditory, vibration, vestibular, envelope, state)
lambda_MF/PC/IO(t) = F_input(base, s(t-delay), off_focus, temperature)
```

a_f,a_k∈[0,1]，gbar≥0，A_Glia/G_ext、s为潜变量；tonic和sensory均非已证实机制，必要时加入胶质谷氨酸分支而非给GABA负增益。激活/去激活可以不同τ，压力范围、PRF范围与温度状态依实测；不附任何似是而非的常数。M 可来自有物理约束的膜机械模型；未标定张力时仅作为无量纲机械代理。若有直接膜张力测量，可测试 `a_inf=1/(1+exp((ΔG0−γΔA)/(kB*T)))` 的候选平衡门控模型；此为通道两态近似，不声称该通道在LCN已验证。γ为N/m、ΔA为m²、能量J，参数必须实测，不能把Pa直接放入指数。

独立 `sensory_drive` 是多通路输入（可为向量），通过 MF、PC 和 IO 的事件/突触电导到达 LCN，而不是又一项无条件正电流。PC 的直接局部暴露走PC自己的响应模块；偏焦、热用独立可关闭的物理映射；有感觉/热效应并不排斥同时有机械效应。内在适应 Ca-K 独立于四个核心状态，必要时：

```math
dCa/dt = - (Ca - Ca_rest)/tau_Ca + J_Ca(V,g_f,spikes,T)
g_AHP = gbar_AHP * f(Ca)
I_adapt = g_AHP * (V - E_K) + w
tau_w dw/dt = a (V-E_L) - w ; w <- w + b on spike
```

J_Ca 若输出浓度变化，需电流/体积/Faraday常数、缓冲模型与单位转换；经验 spike jump 只能称代理，不能报告真实浓度。Ca-K模型不是恢复 Na 可用性或低阈Ca反跳的替代；若 AHP、AP宽度、rebound、depolarization block 是机制核心，先用实际 Vm 钳制验证的 AdEx/广义 LIF 或含Na、K、Ca、HCN等必要通道的单细胞模型校准，再降阶到网络。仅LIF虚拟reset没有真实AP/AHP轨迹，不能验证“机械通道缩短AP”。

### 8.3 突触方程和时间尺度

对 PC、MF 等输入保留事件序列，`dg_j/dt = -g_j/tau_decay,j + Σ_k w_j u_k R_k δ(t-t_k-d_j)`（如需要 rise/decay 双指数，分别拟合归一化）；使用规范非负电导，抑制通过反转电位而不是双重取反。短时塑性参数 U/τ_rec/τ_fac 定义来自具体模型（例如Tsodyks–Markram）及频率条件；不能将同一参数既用于全部PC突触又用于 NO 异步释放。NO→IO 增加慢异步释放候选与 IO 耦联状态，须有实验约束。I_local→Lat_E 与 I_NO→IO 必须有不同边和开关。

工程上载频500 kHz周期2 μs，而过去网络仿真常用0.2 ms步长（不是本轮代码核验）。不能直接在这个网络步长数载波周期，更不能声称重现载波锁相；10 kHz PRF周期0.1 ms也低于该步长。先在高时间分辨声学层计算波形/包络与可验证的机械状态，再按信号带宽采用经过误差/收敛检验的降阶接口；对真实脉冲相位锁相须足够分辨并避免混叠。无高分辨实测，仅可检验慢包络/群体响应。

### 8.4 四状态机制交换（同一基因型候选的计算反事实）

有效疾病基线 D 需实验约束，U不是“正常”或“治愈”，而是独立校准的TUS相关输入或内在条件。对同一初始状态、声学时间轴、重复种子、记录窗和网络拓扑：

| 条件 | PC/MF/IO及感觉输入 | 目标核内在参数 |
|---|---|---|
| DD | D 输入重放 | D 内在 |
| UD | U 输入重放 | D 内在 |
| DU | D 输入重放 | U 内在 |
| UU | U 输入重放 | U 内在 |

输入条件使用完整时序、跨细胞关联与短时塑性历史，而非只替换平均率；内在包括 fast/K/tonic（是否计入tonic需预注册其局部/突触来源定义）与适应。定义任意读出Y，输入主对比 UD−DD，内在 DU−DD，交互 UU−UD−DU+DD；完整改变 UU−DD。另报告在U背景下的边际对比。若使用闭环动态回路、改变了输入生成，则不再是“保持输入不变”的完全交换，须独立标记 closed-loop 机制消融。前馈 replay与closed-loop均做 I_local、I_NO→IO、sensory和off-focus消融；行为疗效不能由这些对比得出。

### 8.5 严格接口与权限

```python
# 伪代码，非对现有项目的实际修改或已测试实现
def query_transfer(cell_type, exposure, state, mode, datastore):
    if mode == "hypothesis-only":
        return HypothesisTransfer(dimensionless=True, provenance="assumed")
    if not exposure.is_traceably_calibrated():
        raise Blocked("missing hydrophone/field/temperature evidence")
    rows = datastore.verified_rows(cell_type=cell_type,
                                  species="mouse", region="LCN",
                                  genotype=state.genotype,
                                  state_category=state.category)
    if not rows.has_independent_animals_and_distinct_exposure_points():
        raise Blocked("no type-specific measured response surface")
    if not valid_physical_design(exposure) or not local_supported(rows, exposure, state):
        raise Blocked("out-of-domain or sparse joint support")
    return fit_with_uncertainty(rows, exposure, state)
```

旧 `CellTypeTransfer` 允许用于软件兼容与数值回归测试（`legacy_signed_current`）；其结果标记 engineering surrogate，不能反向解释为机械通道或真实Pa/pA映射。禁止默认 gain、默认温升0、缺失压力0或以随机噪声掩盖未辨识参数。测试时人为关闭的模块写 `disabled_by_intervention`，与 `unknown`（缺失）以及实际测得无效应区分。

## 9. 参数与数据结构（以原始试次和证据追溯为中心）

建议存储以下关联表（Parquet/HDF5或CSV+JSON元数据）；不要将所有电生理时间序列塞入一行均值。保留原始单位及换算方法，测量值、估计值、假设值、校准版本分别存储。

| 表及主键 | 必备字段 |
|---|---|
| calibration_id | probe_model, serial, drive_chain_id, amplifier/load, generator_waveform_id, transducer_voltage_v, current_a, hydrophone_id, sensitivity_complex_hz_v_per_pa_uri, gain_response, calibration_date, water_temp_c, sampling_rate_hz, hydrophone_uncertainty, raw_waveform_uri, Pplus_pa, PNP_pa, voltage_metric, carrier_frequency_hz, bandwidth_hz, condition, hash |
| field_id, animal_id, exposure_id | scan_origin, coordinates_mm(unknown→null), axis_convention, dx/dy/dz_mm, free_water/skull/estimated_brain, skull_age/thickness/angle, c_m_s, rho_kg_m3, alpha_abs_np_m, attenuation_power, spatial_transform, source_phase, Pplus/PNP/intensity_map, acoustic_uncertainty, ROI_overlap, ΔT(t)_uri, thermal_recovery, validation_batch |
| exposure_id / trial_id | route, control, waveform_id, carrier_frequency_hz, prf_hz, duty_cycle, pulse_width_ms, train_duration_ms, inter_train_interval_ms, envelope_shape, target coords, animal and calibrated field, pressure definition/position, pressure_peak_pa [definition required], temperature_delta_c, stimulus onset/offset timestamps, complete history |
| animal_id | species, strain, sex, age, genotype, stage, disease_model_validation, anesthesia, behavior_state, hearing_test, vestibular/control_status, ethical_protocol, recording_batch |
| cell_id | animal_id, region, cell_type, identity_method, projection_target, retro_label, marker, coordinates, whole_cell/unit_id, QC/access resistance, pre-state, baseline Ca/Vm, evidence_link |
| trial_id + cell_id | raw_spikes_uri, Vm_uri, Ca_uri, synaptic_current_uri, pre/during/post_time windows, pre_rate_hz, during_rate_hz, post_rate_hz, onset_latency_ms, phase_reference, vector_strength/phase_locking, isi_cv, cv2, burst_fraction, pause_fraction, AHP_amp_mv, AHP_tau_ms, rebound_latency_and_spikes, recovery_tau_ms, censored, resting_potential_mv, input_resistance_mohm, rheobase_pa, IF_curve_uri, artifact_mask_uri, repeats |
| parameter_id | mechanism, cell_type, direction conditional, gbar_nS, reversal_mv, tau_on_ms, tau_off_ms, pressure/prf/DC/PW/fc/train/thermal range, state_category, valid_joint_support_uri, covariance/CI, route, fit_version, n_animals/n_cells/n_trials, validation_status, parameter_source, evidence_hash |
| evidence_id/hash | DOI, exact_original_location, citation, species/age/brain/cell/condition, study_design, raw/effect_size/unit, uncertainty, grade, data_origin(measured/estimated/reported_unverified/hypothesis), source_file_checksum, extraction_version, limitations |

最小可执行单记录（当前不能填真实动物或生理响应）：

```json
{
  "cell_type": "Lat_E",
  "animal_id": null,
  "cell_id": null,
  "pressure_peak_pa": null,
  "pressure_definition": null,
  "carrier_frequency_hz_nominal": 500000,
  "prf_hz_nominal": 1000,
  "duty_cycle_nominal": 0.5,
  "pulse_width_ms_nominal": 0.5,
  "train_duration_ms_nominal": 300,
  "reported_unverified_I_SPTA_mW_cm2": 640,
  "temperature_delta_c": null,
  "pre_rate_hz": null, "during_rate_hz": null, "post_rate_hz": null,
  "phase_locking": null, "isi_cv": null, "cv2": null,
  "pause_fraction": null, "recovery_tau_ms": null,
  "evidence_hash": "f10ad0f70b879c79e8a7c11f301f98faed154ecefba1d034cd77441562f92d09",
  "status": "blocked",
  "data_origin": "attachment_nominal_only_not_cell_trial"
}
```

该例仅说明接口缺失状态，不是一条真实Lat_E试次；不进入拟合数据集。Lat_I_local、Lat_I_NO 同样 **0条真实试次**。每种机制未知参数维持 U，不赋予假精确数值。将将来实际校准文件与仿真代码config、git hash、随机种子、环境版本一起写manifest。

## 10. 统计、可辨识性和独立验证

### 10.1 观测量和效应量

- 单细胞在对应有效窗口内 r=N_spikes/T_valid；群体平均为逐细胞率（或以一致暴露时长计算总spikes/N/T），不把群体总事件数解释为单细胞率。固定预/during/post窗口以及去伪迹/不可观察时间，输出差值 Hz、相对变化（基线接近0时不作比值）及区间。
- Onset latency 采用明确预定的事件/时窗判据，避免只选响应显著试次产生截断。锁相计算 R=|Σexp(iφ_k)|/N，并对不同频率和spike数做相位打乱或随机移时；相位参照定义为实际burst/包络边沿，不能把包络相位当500kHz载波相位。跨试次重复、没有spike及事件数不足的情况需标记。
- ISI-CV=SD(ISI)/mean(ISI)；CV2=mean[2|ISI_(k+1)−ISI_k|/(ISI_(k+1)+ISI_k)]；预先规定最小spike及ISI数，rate匹配或分层分析非平稳片段，区分不规则性与速率变化。burst/pause定义在实验数据与预注册基线阈值上，报告持续时间与比例，不通用复制皮层阈值。
- AHP幅度/面积/恢复以实测膜电位相对定义；rebound用匹配超极化后潜伏、峰率及spikes。LIF reset值不得当成AHP实验指标。I–F比较阈电流、斜率及非线性区间。
- 若 post response 可用指数，拟合 Δr(t)=A exp(−t/τ)+offset，需实际验证模型适配。复相/缓慢漂移时采用时间分辨区间或多相模型；未恢复记录右删失，不能硬填τ或以窗口长度代替，特别是Mishima的分钟级效应。

### 10.2 统计单位、功效及预注册

以动物为独立生物单位，细胞嵌套动物、试次重复；设备/实验批次为层级，随机化顺序及条件、基线状态与去伪迹规则预先登记。神经元多不等于n动物多；将功效分析基于先导动物间/动物内方差、ICC、目标最小生理效应和预期失访，而非先设一个虚构动物n。功效未估时不给固定样本量。方法示例：计数Poisson/负二项或点过程模型使用log(T_valid) offset，含细胞型×route×时间窗×曝光×genotype的预注册核心交互，动物/细胞随机效应，试次时序/累积暴露；连续AHP/Rin及恢复用适当混合模型、层级bootstrap或生存模型。样本量不支持全高阶交互时减秩/分阶段。报告绝对效应及CI/可信区间，事先控制主要/次要多重比较；sham“无显著差异”不等于等效，等效性需先定界值。对听觉/热匹配记录误差，做敏感性分析。

随机交叉需预先验证洗脱，慢效应残留用独立块/随机分组，不把5s标称间隔当充分恢复。以动物和校准批次为切分单位，禁止同只动物的细胞既在训练又在“独立”测试；独立动物外预留某个支持域内部暴露点验证插值。先仅拟合WT、再疾病基线和TUS变化，不用疾病标签替代电生理。

### 10.3 机制辨识

仅观测 r(t) 时 `g_fast_exc`、`g_K_mech`、tonic GABA、输入频率/同步、适应与温度存在结构性不可辨识：多组电导可以产生同一发放率。通过 Vm、I–V、Rin、Ca、tonic/phasic IPSC、PC/MF/IO 的同步实测及正交干预，比较 M0（legacy）、M1（direct fast）、M2（+K）、M3（+tonic）、M4（+sensory）、M5（+thermal/off-focus）、交互模型；用预留动物的对数预测密度/误差、时序指标、posterior predictive checks和消融方向评估，而非调参后的训练拟合度决定机制。参数相关矩阵、profile likelihood或后验可辨识性显示不可分辨时标记blocked，宁可保留多个竞争机制，不指定唯一通道。统计相关和反事实仿真均不等于因果验证。

## 11. 当前模型逐模块漏洞与 Keep/Revise/Rebuild/Stop

源代码、配置、运行产物未附上。因此下表是以用户描述的已有接口为边界的结构审计与重构要求，不宣称已读代码、已修改、已跑NEST或已验证。

| 模块 | 已知实现/状态 | 决策、问题、验收标准 |
|---|---|---|
| conductance-LIF | 用户确认工程实现；具体状态/参数未知 | **Keep** 快速网络骨架；**Revise** 单位、反转电位、真实类型基线；AHP/反跳需另外验证而非擅自称“已实现” |
| CellTypeTransfer | 用户确认 pressure→signed current简化接口，pressure是否真实标定不可证 | **Keep** legacy兼容；**Stop** 生物阐释；**Rebuild** 物理→mechanical→conductance→network分层 |
| 相对声场 | 原始附件中有矩阵与频率标记；没有源码证明已载入 | **Keep** 相对场先验；**Rebuild** 校准及个体场；无Pa即阻止绝对剂量接口 |
| TUS timing | 附件标称500kHz/1kHz/0.5ms/300ms/5s，与代码是否一致未知 | **Revise** nominal vs measured时间轴，各层步长与事件对齐；回归测试 |
| 细胞身份 | 三类名称为研究目标；源码是否独立建模未知 | **Rebuild** Lat_E、Lat_I_local、Lat_I_NO 同类型独立基线和响应面；投射鉴定、不同突触谱 |
| 快速/K/tonic/sensory及热 | 机制尚未被LCN数据验证；不得称已实现或定量 | **Rebuild** 可独立关闭且分τ，先hypothesis-only；有数据后逐层授权 |
| PC/MF/IO/local/丘脑 | 研究限定相关网络，当前实际拓扑和延迟未知 | **Revise** 结构/边证据、绝对汇聚和短时塑性；**Rebuild** NO闭环和分路输入重放 |
| SCA病模 | 无真实数据、未选亚型 | **Stop** 真实疾病预测及过度兴奋普适假设；**Rebuild** 选定基因型后拟合病程、输入与内在 |
| 验证和优化 | 动物数据0；模型是否有工程测试未知 | **Keep** 若有工程回归测试；**Rebuild** 上述拟合/独立验证；**Stop** 治疗剂量搜索、临床/行为疗效表述 |

### 11.1 最小优先顺序

1. 同一探头、同一驱动链、同一几何的校准、真实三维声场及热验证（必需）。
2. 三类鉴定的小鼠 LCN 细胞按 pre/during/post 的电生理响应与状态数据（必需）。
3. 五条路线、平滑/矩形、局部通道及突触/感觉控制的因果区分（必需）。
4. 指定 SCA 亚型的病理机制和四状态机制交换、独立验证；只有达到下一步门槛才谈机制特异参数选择。

每个门槛都允许结论“在当前检出能力和曝光范围内未支持某机制”。若直接效应没有可靠证据，不应为了保留模型的预期双向现象强行添加电导。当前最合适的论文定位是**证据约束的多尺度研究设计、工程基线和机制假设框架**，而非“TUS逆转SCA病理”。

## 12. 逐条结论等级和可发布边界

| 结论 | 级别/来源 | 允许表述 |
|---|---|---|
| 厂检中心0.48 MHz、名义0.50 MHz及相对二维网格存在 | 文件直接核验，工程先验（非A） | 真实附件核验，尚非绝对声校准 |
| 3mm处相对下降27.64%，不是骨厚依赖强度 | 文件复算，工程先验 | 相对输出，记录位置与读数定义限制 |
| 小鼠LCN发生区域靶向TUS相关远端变化 | B-T，Baek 2018/2020 | 特定卒中实验结果，不等同SCA或LCN直效 |
| PC时序、皮层PRF选择性、Piezo候选 | C，Asan/Yu/Sherman/Zhu/Xu | 可证伪路径来源，不是LCN参数 |
| K2P、胶质TRPA1与GABA存在代理机制 | C/D，Sorum/Prieto/Oh/Mishima | 假设性电导、状态与时间过程，不能规定方向/τ |
| PC汇聚、NO与大型核细胞不同、GABA/Gly及IO反馈 | B-R/局部C，Person/Najac/Husson/Best等 | 结构动力学先验，按物种/区域/年龄限定 |
| SCA可能出现DCN放电降低/不规则 | B-R（特定SCA3），Mayoral-Palarz；不能泛化 | 亚型限定证据；当前项目SCA尚未定义 |
| 小鼠LCN三类细胞压力-响应/膜张力/机械通道因果、治疗效应 | U；A证据未获、动物数据0 | blocked；不输出真实数值、确定方向或疗效 |

**主要限制：** 本报告未取得在用水听器校准、实际压力、完整空间坐标、热记录及模型代码；附件参数图中的声强仅标签。若部分文献仅取得摘要或可访问段落，已标注 NF/NR/UA，不能称完成全文所有字段核验。未进行注册系统综述或荟萃分析；细胞身份及三类模型为研究设计中的降阶决策。机制矩阵、方程、实验组织、统计分析和数据结构是本报告建议，并非实施结果、已拟合模型或实验验证。任何应用于真实动物的参数需由获批动物伦理方案、实验室校准及独立验证界定。
