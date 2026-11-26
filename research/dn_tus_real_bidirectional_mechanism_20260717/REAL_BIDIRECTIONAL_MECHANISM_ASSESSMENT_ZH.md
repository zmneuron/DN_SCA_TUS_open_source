# 真实齿状核双向超声调控机制再评估

日期：2026-07-17

## 1. 核心结论

当前 `research.normal_v2_dn_tus_hypothesis` 已经证明“同一正常 V2 网络能够产生 DN_E 增强和抑制两种输出”，但尚未证明“超声在真实齿状核中通过当前三套电流适配器产生这两种效应”。

真正符合现有生物证据的双向模型不应继续采用“增强协议给 DN_E 正电流、抑制协议给 DN_E 负电流”的结构。更可信的结构应至少包含四条并行通路：

1. 快速、细胞状态依赖的直接膜兴奋性调制。
2. 机械敏感钾电导引起的阈值与增益改变。
3. 局部抑制或慢性环境 GABA 引起的抑制通路。
4. 与局部作用同时存在的耳蜗/感觉通路输入。

因此，当前最可信的双向实现路线是：

- **增强**：短时直接兴奋性/增益调制占优，并允许机械敏感钾电导对高放电 DN_E 产生增益增强、对低放电局部抑制细胞产生相对抑制或较弱响应。
- **抑制**：不能再由任意负电流实现；优先比较“局部 DN_I 招募”“重复脉冲诱发的慢性环境 GABA”和“持续驱动后的适应/AHP”三种机制，并由 DN 亚型实测数据决定最终机制。
- **NO→IO**：作为独立反馈效应报告，不能冒充 DN_E 局部抑制机制。
- **感觉混杂**：必须显式建模或作为独立输入分支控制；不能再假设所有网络变化都来自直接 DN 机械作用。

在没有 DN_E、DN_I_local 和 DN_I_NO 亚型分辨超声电生理数据前，模型必须继续保持 `hypothesis_only`。

## 2. 文献证据支持到什么程度

### 2.1 支持“双向效应真实存在”

- 超声能够在同一类神经元上产生状态依赖的抑制或增强。海马 CA1 研究显示，超声在近阈值、低放电状态下抑制放电，在较强输入和较高放电状态下提高放电增益；持续钾电导可解释阈值升高、AHP加深和高频放电能力增强。
- 在啮齿动物皮层，常规放电和快速放电单元对 PRF、占空比和麻醉状态具有不同的时间锁定和延迟响应，说明超声效应不能用所有细胞共享的一个 gain 表示。
- 重复脉冲超声可通过星形胶质细胞 TRPA1、环境 GABA 和神经元 GABA 受体形成慢性抑制。这为“不是负电流、而是慢性抑制性微环境”的抑制协议提供了实验先例。

### 2.2 支持“DN回路能够把差异响应转成双向输出”

- 齿状核/深部小脑核中的大型谷氨酸能投射细胞与 GABA 能细胞具有显著不同的内在放电和突触整合特性。
- 核橄榄细胞放电范围较窄，并接收较慢、强时间求和的 PC 抑制；其功能不等同于大型投射细胞。
- DN_I_NO→IO 抑制可暂时压制 IO 活动并重置振荡相位，因此超声调节 NO 细胞能够改变闭环状态，但这一作用通常比直接局部 DN_E 抑制更慢、更间接。

### 2.3 尚不支持的具体声明

目前没有足够直接证据证明：

- 500 kHz、1000 Hz PRF、10%占空比、500 ms 必然选择性增强大鼠 DN_E。
- 500 kHz、100 Hz PRF、50%占空比、1000 ms 必然选择性募集 DN_I_local。
- DN_I_NO 对这两套参数的增益分别为当前适配器中的数值。
- 当前负 `I_stim` 是真实超声诱发的膜电流。
- 当前压力图能够在保留 DN 剂量的同时充分避开 PC 层。
- 当前 DN_E→EMG GLM 给出的概率和潜伏期已达到定量生物验证等级。

## 3. 当前模型与真实机制的逐项差距

### 3.1 直接膜效应被压缩为正负电流

当前增强适配器在 300 kPa 时对 DN_E 使用 `+52 pA`，抑制适配器使用 `-48 pA`。这种执行方式可用于工程验证，但不能区分：

- 非选择性阳离子电导。
- 钾漏电导或机械敏感 K2P 电导。
- 阈值、膜时间常数和动作电位复极变化。
- 网络突触输入变化。
- 胶质细胞介导的慢抑制。

改进要求：将 `phenomenological_i_stim` 降级为兼容执行器；新的正式模型使用有明确反转电位、时间常数和证据标签的调制通道。

### 3.2 抑制协议的生物依据明显弱于增强协议

当前抑制由 DN_E 负电流和 DN_I_local 正电流共同制造。真实资料只支持“某些参数可能偏向不同细胞类型”和“慢性 GABA/适应可造成抑制”，并不直接支持当前 DN 亚型增益数值。

改进要求：抑制协议必须在以下三个竞争模型中进行模型选择，而不是预先固定答案：

1. `local_inhibitory_recruitment`：DN_I_local 放电增加，DN_E 通过突触抑制下降。
2. `slow_tonic_gaba`：重复脉冲先触发胶质/环境 GABA，再以慢性抑制电导降低 DN_E。
3. `adaptation_after_excitation`：刺激期先兴奋，随后由 AHP/Ca-K 适应产生预注册 post 窗口抑制。

第三种结果必须标为双相效应，不能把 post 抑制描述为刺激期直接抑制。

### 3.3 缺少感觉输入分支

最新的深部外侧小脑核大鼠研究支持混合机制：LCN 靶向可调节齿状核-丘脑-皮层通路，但同时激活听觉相关网络。模型若没有耳蜗/脑干感觉输入，就无法区分：

- 局部 DN 兴奋性变化。
- 声刺激包络引起的听觉/唤醒输入。
- 两者在 DN 或皮层输出上的汇聚。

改进要求：加入独立 `ultrasound_sensory_drive`，其开关、延迟和强度与直接 DN 适配器完全分离。正式直接 DN 效应必须在关闭该分支、化学/遗传性耳聋证据或充分的声学包络控制下仍然成立。

### 3.4 空间靶向尚未通过

当前运行时场的三类 DN 压力均位于假设响应范围，但 `PC P95 / DN P50 = 1.112`，远高于预设 `0.25`。这意味着现在无法用模型证明“DN接受有效剂量而PC层只接受低离焦剂量”。

改进要求：先替换抽象重叠坐标和未通过的真实 k-Wave 场，再讨论细胞机制。空间门失败时，任何网络双向性都只能证明模型逻辑，不证明 DN 靶向。

### 3.5 刺激后恢复不合理

当前真实 `n=1` 运行中：

- 增强后 DN_E 为 `36.48 Hz`。
- 抑制后 DN_E 为 `22.11 Hz`。

两者都明显低于刺激前约 `59 Hz`。如果没有数据支持持续后抑制，这属于适配器后效应过强，而不是成功的生理机制。

改进要求：只有在实验记录显示相应 post 抑制时才保留；否则应缩短 post 衰减、减小 post 幅度，并要求在预注册恢复窗口回到基线置信带。

## 4. 建议的新机制模型

### 4.1 四通道适配器

每类 DN 细胞使用独立参数，但共享同一局部声场：

```text
局部压力、载频、PRF、占空比、脉冲包络
├─ fast_mechano_excitation: 快速兴奋性/锁相调制
├─ potassium_gain_shift: 阈值升高、AHP加深、I-F斜率改变
├─ slow_tonic_inhibition: 延迟环境GABA或慢抑制电导
└─ sensory_drive: 耳蜗/脑干输入，独立于局部DN作用
```

输出不应是单一 `I_stim`，而应至少包括：

- `delta_g_exc` 或等价快速兴奋性状态。
- `delta_g_K` 或等价阈值/AHP调制状态。
- `delta_g_GABA_tonic`。
- `sensory_spike_drive`。
- 每项参数的证据等级、合法范围和不确定度。

### 4.2 生理上更合理的增强协议

首选机制：短时、较高 PRF 的快速兴奋性/时间锁定作用占优，慢性 GABA 尚未充分积累。

验收特征：

- DN_E 刺激期放电或锁相增加。
- DN_I_local 的增加弱于 DN_E，或其净抑制不足以抵消 DN_E 增益。
- 无持续病理 burst。
- 刺激后在数据规定时间内恢复。
- 关闭快速直接通道后效应显著下降。
- 关闭感觉分支后仍保留可测的局部效应。

机械敏感钾电导可作为状态依赖增益项：高基线放电的 DN_E 可能表现为高输入区增益增强，而低基线抑制细胞可能表现为阈值抬高。该方向具有机制合理性，但必须由 DN 亚型实验验证，不能只依赖海马结果。

### 4.3 生理上更合理的抑制协议

正式模型应并行测试三个候选，而不是直接决定负电流：

#### 候选A：局部抑制细胞募集

- 要求亚型分辨记录显示某一参数组合对 DN_I_local 的增益显著高于 DN_E。
- 抑制必须被 DN_I_local 消融或突触阻断显著削弱。
- 如果 DN_E 在单细胞中本身被直接强抑制，则不能把网络效应全部归因于局部抑制。

#### 候选B：慢性环境GABA

- 使用较长或重复脉冲波形，允许数百毫秒至秒级延迟。
- 加入胶质代理状态，不必立即扩建完整星形胶质细胞网络。
- 抑制应被 TRPA1/胶质或 GABA 受体相关实验控制所解释。
- 适合解释刺激后抑制和慢恢复，不适合伪装成毫秒级直接负电流。

#### 候选C：兴奋后的适应/AHP

- 刺激期先出现兴奋或高频放电。
- 随后 Ca-K/AHP 增强导致 post 窗口放电下降。
- 结果命名为 `biphasic_enhancement_then_suppression`。
- 若刺激期没有先行兴奋或适应指标，不得使用该解释。

## 5. 获得真实DN亚型数据的最小实验方案

### 5.1 细胞身份

- DN_E：谷氨酸能标记及投射细胞形态/投射信息。
- DN_I_NO：从 IO 逆行标记的 GABA 能细胞。
- DN_I_local：GABA 能、未被 IO 逆行标记并结合局部轴突/连接证据。

仅凭胞外波形将细胞分为 regular-spiking 与 fast-spiking 不足以替代上述三类身份。

### 5.2 离体协议

- 使用水听器校准的切片/离体声场，记录实际 PNP、载频、PRF、占空比和温升。
- 同时进行 cell-attached 放电和 whole-cell 电压/电流钳。
- 输出静息电位、阈电流、I-F、AP宽度、AHP、锁相、适应、pause、rebound 和恢复。
- 采用机械敏感通道、钾电导、GABA 受体和胶质通路阻断作为机制判别，而不是只比较平均率。
- 必须记录 standing-wave 和切片边界条件；离体压力不能直接等同于经颅在体压力。

### 5.3 在体协议

- 使用已配准的 k-Wave DN 焦点和 off-focus 场。
- 对三类细胞进行遗传/投射标记或可靠 post-hoc 身份确认。
- 同时记录 DN、PC、IO、听觉皮层或 ABR/耳蜗指标。
- 采用 sham、off-focus、平滑包络、听觉阻断/耳聋对照及相同声能的感觉对照。
- 对每个参数点报告 pre/during/post，不选择性忽略无响应细胞。

### 5.4 参数设计

第一轮不是连续优化，而是机制可辨识的离散矩阵：

- PRF：低、中、高三档，其中必须包含已发表细胞类型选择性研究使用的档位。
- 占空比：低、中、高三档。
- train：短刺激与重复长刺激分开。
- 压力：全部位于安全门和经颅校准范围内。
- 每个点同时记录三类细胞，不允许不同细胞人为接受不同压力。

选择增强/抑制协议时使用留一动物或留一研究验证，禁止先看网络结果后重新定义方向窗口。

## 6. 模型晋级判定

### 可立即实施的工程改造

1. 将当前正负电流适配器明确标为 legacy hypothesis executor。
2. 新增四通道机制 schema 和模型比较接口。
3. 新增听觉/感觉输入分支及其 sham/off-focus 开关。
4. 将 suppression 拆分为 local-inhibition、tonic-GABA 和 biphasic-adaptation 三个候选。
5. 修复 post 恢复，并完成机制消融和 spike-only `n=10`。

### 仍然阻塞正式candidate的证据

1. 通过配准门的 DN/PC 解剖和正式 k-Wave 场。
2. 三类 DN 亚型的直接超声 pre/during/post 数据。
3. 至少一个增强参数点和一个抑制参数点在独立实验中重复。
4. 直接 DN 效应不能由听觉/感觉分支解释。
5. 三类机制参数均落在实验凸包内。

## 7. 最终判断

**真实齿状核双向调控在生物学上是可行的研究目标，但现有公开证据尚不足以确认当前两套协议。**

当前增强机制具有中等合理性：短时直接兴奋性、状态依赖增益和 DN_E 主输出回路共同支持方向，但缺少 DN_E 亚型直接数据。

当前抑制机制可信度较低：局部抑制募集、慢性环境 GABA 和适应后抑制都可能产生 DN_E 下降，但尚无证据支持现有负电流和 DN_I_local 增益的具体数值。

因此，下一版模型应把目标从“调出一个正方向和一个负方向”改为“在三个竞争抑制机制与一个混合感觉模型之间做可证伪的模型选择”。只有模型在亚型电生理、空间剂量、感觉对照、机制消融和跨 seed 统计上同时通过，才可称为真实数据约束的齿状核双向超声模型。

## 8. 关键参考证据

- Yu et al. Intrinsic functional neuron-type selectivity of transcranial focused ultrasound neuromodulation. Nature Communications, 2021. PMID: 33947867.
- Yang et al. Parameter-dependent cell-type specific effects of transcranial focused ultrasound stimulation in an awake head-fixed rodent model. 2025. PMID: 40014879.
- Prieto et al. Spike frequency-dependent inhibition and excitation of neural activity by high-frequency ultrasound. Biomedical Optics Express, 2020. PMID: 33074301.
- Oh et al. Repetitive pulsed ultrasound modulates neural activity through astrocytic TRPA1 and ambient GABA. 2024. PMID: 38601023.
- Najac and Raman. Integration of Purkinje cell inhibition by cerebellar nucleo-olivary neurons. Journal of Neuroscience, 2015. PMID: 25589749.
- Bazzigaluppi et al. Properties of the nucleo-olivary pathway: an in vivo whole-cell patch clamp study. PLOS ONE, 2012. PMID: 23029495.
- Sato et al. Auditory pathway contribution to ultrasound neuromodulation. Neuron, 2018. PMID: 29804920.
- Guo et al. Ultrasound produces extensive brain activation via a cochlear pathway. Neuron, 2018. PMID: 29804919.
- Mohammadjavadi et al. Elimination of peripheral auditory pathway activation does not affect motor responses from ultrasound neuromodulation. Brain Stimulation, 2019. PMID: 30880027.
- Sariev et al. Deep cerebellar tFUS engages cortical circuits via convergent local and sensory-driven mechanisms. bioRxiv, posted 2025-11-16. DOI: 10.1101/2025.11.15.688639.
