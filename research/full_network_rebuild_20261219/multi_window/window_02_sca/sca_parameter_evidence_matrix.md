# SCA 参数证据矩阵

## 证据等级和硬边界

`engineering_proxy` 表示当前固定 scaffold 的数值，只能用于软件回归和竞争筛选。`public_neighbor_only` 表示公开资料支持相邻方向或连接类别，但没有年龄/亚型/目标细胞匹配。`pending_data` 表示必须等同制备原始数据。任何行都不能把转录组表达倍数直接转成电导或突触权重。

| 参数/轴 | 当前工程值 | 当前来源 | 证据等级 | 可以进入工程模型的用途 | 禁止用途和升级条件 |
|---|---:|---|---|---|---|
| PC→Lat_E inhibitory peak | 0.80 nS | frozen manifest `purkinje_to_dn_excitatory_glutamatergic` | engineering_proxy | 保留 PC-loss sweep anchor `factor=0.80` | 不得称为 SCA1/2/3/6 值。需同龄同亚型 PC-evoked IPSC 峰值/电荷和动物级留出 |
| PC→Lat_I_local inhibitory peak | 0.02 nS | frozen manifest | engineering_proxy | 在 PC-loss-only 和 local compensation 竞争者中按显式因子缩放 | 不得从公开转录组或总 PC rate 推断。需局部细胞身份、成对 IPSC 和阻断实验 |
| PC→Lat_I_NO inhibitory peak | 0.15 nS | frozen manifest | engineering_proxy | 保留核-橄榄抑制竞争轴 | 不得把 Lat_I_NO 当已验证投射细胞。需逆行/分子身份和 Lat_I_NO→IO IPSC |
| Lat_I_local→Lat_E inhibitory peak | 0.05 nS | frozen manifest | engineering_proxy | local compensation `factor=1.10` 作为未拟合候选 | 不能从“局部补偿”文字直接拟合，需诱发 local IPSC 峰值/电荷和配对 spike |
| MF→Lat_E fast/slow excitatory peak | 1.5 nS / 1.5 nS | frozen manifest | engineering_proxy | MF-EPSC 作为匿名兴奋输入接口，记录 fast/slow 分量 | 不得把所有 EX bins 直接称为 MF-EPSC。需 MF 隔离、波形和共同时间轴 |
| PC release factor | 0.80 in screen | `pc_inhibitory_release_loss(factor=.80)` | hypothesis_only | 允许竞争矩阵和四态交换 | 禁止正式模型、SCA subtype fit 或疗效结论 |
| Lat_E intrinsic bias factor | 0.90 in screen | manifest-resolved bias ×0.90 | hypothesis_only | intrinsic-only 与 joint competitor | 需 F-I、输入电阻、适应和反跳数据。不能由表达倍数换算 |
| local feedback factor | 1.10 in screen | `pc_loss_with_local_compensation` | hypothesis_only | 局部补偿竞争模型 | 需 local IPSC 和阻断留出 |
| input timing | synthetic EPSC/IPSC shared clock, 0.1 ms | `build_common_synaptic_time_axis` | synthetic_interface | 检查 DD/UD/DU/UU 轴闭合、事件置乱和同步性 | 不能命名 PC/MF 通路或拟合病理时延，需同动物 TTL 轴 |
| input synchrony | 2 shared events, PC fraction 1.0, MF fraction 0.5 | synthetic W02 axis | synthetic_interface | 作为同步性读出和负对照 | 不能解释为 SCA 同步性。需真实共同 PC/MF 时间轴 |
| PC-evoked IPSC | 未测。仅有 0.8 nS scaffold proxy | Husson 2014 supports separate PC/local inhibition; no SCA-specific lateral-nucleus PSC | pending_data | 保留独立数据入口和缺口 | 禁止把 proxy 写成 IPSC 峰值/电荷。需 voltage-clamp, cell identity, age/subtype match |
| local IPSC | 未测。仅有 0.05 nS scaffold proxy | Husson 2014 and current mechanism contract | pending_data | 作为补偿轴 | 禁止按抑制性 marker 倍数换权重。需局部诱发 IPSC |
| MF-EPSC | 未测。仅有 1.5 nS scaffold proxy | normal cerebellar input category evidence | pending_data | 保留匿名 EPSC 组件 | 禁止把合成 EX port 当 MF。需 MF stimulation/identity and clamp quality |
| Lat_E intrinsic F-I | 未测 | current scaffold only | pending_data | 只可做工程 F-I smoke | 不能由 SCA3 公开均值直接拟合 |
| Lat_I_local identity | normal identity candidate only | GSE160471 bridge | public_neighbor_only | 保留 local GABA population as a separable hypothesis | 不得称 i1/i2/i3 已确认对应 Lat_I_local |
| Lat_I_NO identity | normal candidate, projection unverified | GSE160471 bridge | public_neighbor_only | 保留 DN_I_NO output port | 不得将转录组类别直接映射到 nucleo-olivary projection |
| SCA1 disease direction | age-dependent coarse expression/pseudobulk trend | GSE211678/GSE246183, cycle v24–v31 | public_neighbor_only | 作为年龄依赖和组成变化竞争解释 | 不得导出 functional current、PC-loss 或 TUS transfer |
| SCA2 disease direction | subtype literature only, no target-layer paired dataset | Hourez 2011 and related SCA2 work | public_neighbor_only | 只作亚型选择和 intrinsic competitor prior | 不得激活 SCA2 profile |
| SCA3 deep-nucleus readout | adjacent rate/regularity evidence | Mayoral-Palarz 2022; Shakkottai 2011 | public_neighbor_only | 允许 low-rate/irregularity competitor | 不得映射为八月龄 Lat_E/Lat_I or PC IPSC |
| SCA6 calcium-channel phenotype | late-onset PC intrinsic prior | CACNA1A/SCA6 literature | public_neighbor_only | 作为 PC intrinsic competitor | 不得用作 PC-loss 或 LCN synapse parameter |
| TUS cell transfer | synthetic signed current only | current transfer interface | synthetic_only | 软件双向符号、路线白名单和 fail-closed 检查 | 禁止从 mV 图形或文献剂量推 Pa、温升或治疗 gain |

## 当前 profile 状态

| Profile | 是否激活 | 原因 |
|---|---|---|
| `SCA_unspecified` | 保持中性/未激活 | 亚型、基因型、年龄、病程和外侧核身份未冻结 |
| `PC_loss_only` | 仅工程竞争者 | 存在 PC 线路正常符号先验，但无 SCA 特异 PC-evoked IPSC |
| `intrinsic_only` | 仅工程竞争者 | F-I 和内在参数无目标层数据 |
| `local_inhibition_compensation` | 仅工程竞争者 | 局部 IPSC 未测，且与 PC-loss 在当前读出下不可辨识 |
| `input_timing_only` | 仅接口探针 | 合成共同轴，真实 PC/MF 时间轴缺失 |
| `PC_loss_plus_intrinsic` | 仅工程竞争者 | 用于抵消方向和不可辨识性测试 |
| `PC_loss_plus_local_compensation` | 仅工程竞争者 | 反例 A，不能升级为病理解释 |
| `cell_composition_proxy` | 仅观测偏差探针 | 没有修改 manifest roster，不能称细胞丢失 |

## 进入正式模型前的最小证据

1. 冻结一个亚型、基因型、八月龄病程和动物 roster。
2. 同一制备取得 PC-evoked IPSC、local IPSC、MF-EPSC、F-I 和自发 spike。
3. 以动物为单位建立训练/校准/留出，保留 PC/MF 共时时钟和置乱对照。
4. 先验证细胞身份和投射，再讨论 Lat_I_local 与 Lat_I_NO 的参数。
5. 只有独立留出能区分至少两个竞争机制时，才允许把对应参数从 `hypothesis_only` 提升。
