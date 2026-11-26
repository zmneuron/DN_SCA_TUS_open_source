# 真实齿状核双向超声调控模型：实施与科学状态

## 当前完成状态

已新增并真实运行 `research.normal_v2_dn_tus_mechanistic`。该模型冻结 normal V2 的细胞数量、内在参数、连接和 NO→IO 闭环，只在运行副本中将三类 DN 神经元切换为新的电导型模型：

- `g_fast(t)`：快速机械敏感兴奋性电导。
- `g_K_US(t)`：超声相关钾电导与 AHP 增益。
- `g_GABA_tonic(t)`：延迟、累积和恢复的慢性环境 GABA 电导。
- `ultrasound_sensory_drive`：独立的感觉/听觉代理，经 mossy fiber/脑干通路进入网络。

新协议不使用 `I_stim`，连续端口 1/2/3 只传输电导控制值，不解释为真实膜电流。所有超声输入为零时，新 NESTML 模型与原 normal V2 模型逐 spike 一致。

## 两类选择性机制

### 同一超声对不同神经元产生不同作用

三类 DN 接收同一个物理声场，但使用三个独立参数族。低剂量增强协议下，快速电导峰值分别为：

- DN_E：0.267 nS。
- DN_I_local：0.117 nS。
- DN_I_NO：0.100 nS。

这意味着细胞类型差异来自独立的通道幅值、时间常数和基线状态，而不是给不同细胞分配不同声压，也不是共享 gain 后人工变号。

### 不同超声参数对同一神经元产生不同作用

声学参数现在进入有界剂量传递函数，压力和占空比共同决定通道幅值；train 持续时间进一步决定慢状态能否累积：

1. 100 kPa、500 Hz PRF、10% duty、250 ms：快速兴奋占优，作为低剂量增强点。
2. 300 kPa、1000 Hz PRF、10% duty、500 ms：快速兴奋后 K/AHP 累积，产生双相响应。
3. 300 kPa、1000 Hz PRF、30% duty、1500 ms：慢性 GABA 充分累积，产生刺激期抑制。

同一参数点不再允许仅通过更换协议标签任意选择相反机制。局部抑制、慢 GABA 和 AHP 仍作为竞争模型运行，但只有通过配对网络结果的机制才能进入研究级双向结论。

## 配对网络结果

网络存在明显的时间漂移，因此所有效应均改为相同 seed、相同时间窗下相对于 all-off 的配对差值，不能再把单次运行的 pre→during 变化直接解释为超声效应。

DN_E 的配对 `n=1` 结果：

| 条件 | during 配对效应 | post 配对效应 | 结论 |
|---|---:|---:|---|
| 低剂量 direct enhancement | +3.08 Hz | +0.41 Hz | 研究级增强方向成立 |
| sensory-only | +5.80 Hz | +3.85 Hz | 感觉混杂不可忽略 |
| direct + sensory | +11.25 Hz | +3.46 Hz | 两通路汇聚，非简单相加 |
| local DN_I direct | +6.78 Hz | −0.07 Hz | 未实现刺激期抑制，机制失败 |
| slow tonic GABA direct | −2.97 Hz | −2.77 Hz | 研究级刺激期抑制方向成立 |
| biphasic AHP direct | +11.24 Hz | −2.21 Hz | 先增强、后抑制方向成立 |

因此，当前研究模型的双向调控不是正负电流：

- 增强由低剂量快速兴奋电导实现。
- 刺激期抑制由高占空比、长 train 的慢性 GABA 实现。
- 双相效应由快速兴奋后 K/AHP 实现。
- 局部 DN_I 募集在当前参数下不能压过 DN_E 直接兴奋，已被明确判为失败机制，不能用于正式结论。

## 软件与基线保护

- 全套测试：191 passed，0 failed。
- mechanistic dry-run：通过。
- 多个真实 NEST `n=1` 条件：完成。
- canonical scaffold SHA-256：`a9278cba20d120111c9caa5badb98257f9e3b899da37d92482e6218a52f66b6d`。
- normal V2 参数 SHA-256：`c818cff72990a022f19215ad3536e780de73a3973f13b269c88ca8492938910e`。
- `mainline.normal_v2_dn_tus_candidate` 未创建，canonical 指针未改变。

## 为什么正式 candidate 仍然阻塞

当前完成的是结构完整、可运行、可审计的 mechanistic research model，不是已被真实生物数据完全验证的正式模型。主要阻塞为：

1. 当前正式三维声场仍未通过真实 DN/PC 空间靶向门，运行场为 hypothesis-only。
2. DN_E、DN_I_local 和 DN_I_NO 的 Tier-A 亚型直接超声数据仍为 0。
3. sensory-only 对 DN_E 的效应大于 direct-only，说明听觉/感觉混杂尚不能排除。
4. off-focus、机制消融、DN54–DN59 和配对 `n=10` 尚未完成正式验收。
5. 在上游真实声场和 Tier-A 证据缺失时运行大规模 `n=10` 不能解除生物学阻塞，因此本轮没有用计算重复冒充真实验证。

正式 readiness 保持 fail-closed；研究模型可用于提出实验假设、设计参数点和验证软件链路，但不得宣称已实现真实亚型分辨的齿状核临床或生物学双向调控。
