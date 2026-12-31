# 机制不可辨识性反例

## 反例构造

两个参数集合在固定 scaffold、seed `23`、`dt=0.1 ms`、1 s 观察窗下比较。

| 方案 | PC 因子 | Lat_E intrinsic | Lat_I_local→Lat_E | TUS 解释 |
|---|---:|---:|---:|---|
| A `local_compensation` | 0.80 | 0.90 | 1.10 | 直接外侧核 inhibit |
| B `no_local_compensation` | 0.80 | 0.90 | 1.00 | 直接外侧核 excite |

两组参数不是同一组参数。它们在未加 TUS 的 Lat_E 读出上几乎相同：

| 读出 | A | B | 绝对差值 | 预声明容差 |
|---|---:|---:|---:|---:|
| firing rate Hz | 13.6089 | 13.6222 | 0.0133 | 0.10 |
| CV2 | 0.1840 | 0.1919 | 0.0079 | 0.01 |
| ISI-CV | 0.7882 | 0.7879 | 0.0003 | 0.01 |
| 长暂停比例 | 0.0606 | 0.0644 | 0.0038 | 0.01 |

因此在声明的工程等价范围内，四个放电读出不能区分 A 和 B。该结论与现有
`runs/identifiability/receipt.json` 的独立低成本反例一致，状态为
`non_identifiable_under_declared_readouts`。

## TUS 方向相反的工程结果

对 A 施加 synthetic direct-LCN inhibit（Lat_E signed current `-10 pA`），对 B 施加 synthetic
direct-LCN excite（Lat_E signed current `+10 pA`）。两种请求均使用同一压力、频率、PRF、占空比和观察窗，
但 signed transfer 方向相反。结果为：

| 方案 | TUS 后 Lat_E firing rate Hz | 相对 sham | TUS 后 CV2 | 相对 sham |
|---|---:|---:|---:|---:|
| A + inhibit | 11.4800 | −2.1289 | 0.2157 | +0.0317 |
| B + excite | 15.7511 | +2.1289 | 0.1704 | −0.0215 |

这构成了一个方向性反例。相同的基线放电读出可以兼容“抑制性 TUS 降低 Lat_E”或“兴奋性 TUS
提高 Lat_E”的两种机制解释。由于 transfer 行是 synthetic，不能把其中任一方向称为治疗方向，
也不能把差异归因于 SCA 生物学。`tus_identifiability_counterexample.json` 的
`same_baseline_under_declared_tolerances` 和 `opposite_TUS_interpretations` 均为 `true`。

## 需要补充的最小实验

1. 同一动物、同一外侧核细胞身份下同时记录 PC-evoked IPSC 峰值/电荷、Lat_I_local→Lat_E IPSC 和 MF-EPSC。
2. 对 PC 与 MF 事件做 TTL 共时钟、事件置乱和等事件数时间移位对照。
3. 记录细胞附着自发 spike、F-I、输入电阻、适应、反跳和完整 ISI，以区分 intrinsic 与局部补偿。
4. 对 TUS 做逐目标脑内声压、温升、等声 active sham、听觉/耳蜗控制和 off-focus 记录。
5. 以动物为单位冻结训练/校准/留出，并在揭盲前锁定四个主要读出和等价容差。

在这些数据到位前，继续调静态 PC 因子或 TUS gain 不会提高机制可辨识性。本反例不改变
`SCA_unspecified` 和 `biological_validation=false`，也不支持激活任何 SCA profile。
