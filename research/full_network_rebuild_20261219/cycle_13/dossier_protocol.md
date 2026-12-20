# 亚型约束与正式登记表的互操作核对

2026-12-20 06:15 UTC，1a310585。独立审查已看到五个本征量的词表冲突。本轮仅以有清楚标记的虚构记录测试正式 CSV 入口到资料审查及同一登记表下的留出名册校验。不给动物指定病型或拟合任何动力学参数。只对已注册的测量方式和来源建立对应，尚不做原始波形质量或数值验证。

| 拟登记测量 | samples.csv 的 modality | component | 单位 | 资料中的 constraint |
|---|---|---|---|---|
| capacitance | passive_intrinsic | 空 | pF | C_pF |
| input_resistance | passive_intrinsic | 空 | MOhm | effective_resistance |
| time_constant | passive_intrinsic | 空 | ms | effective_tau |
| threshold | spike_threshold | 空 | mV | Vth_mV |
| fi_curve | fi_response | 空 | pA_Hz | intrinsic_response |
| epsc | synaptic_current | EPSC | pA | excitatory_waveform |
| ipsc | synaptic_current | IPSC | pA | inhibitory_waveform |

- 三项被动量可以共享同一个已登记的采集单元和样本，但不能将一次测量重复登记为新细胞。time_constant 对应条件摘要内的 tau。登记了阈值测量必须有主动发放条件下的判定依据，不能用被动测量或仅有频率的曲线代替。spike_threshold 是新增的专用记录类型。pA_Hz 是 F–I 的两列单位声明，不能作标量斜率。阈值与简化模型的重置发放阈值之间尚无实验证实的等同关系。
- 按同一批 CSV 登记 D_sham 训练、一个独立 D_sham 留出和一个用于反例的其他条件。训练记录应可用七个测量字段和五份独立样本元数据通过，不能据此宣称存在七个细胞或七只动物。所有相同单元的不同协议按真实 unit_id 去重。数据生成器另保留一个元数据来源清单和各样本原件/导出摘要，不写伪造的实测数值。
- 必测错配包括每项错误单位、错误约束、模态错配、EPSC/IPSC 互换或同一原件充当两项、同一测量重复、通用 intrinsic 不清楚类别、结局放电标签、未确认身份、训练/留出混用、错误来源和体内外混用。确认旧的中性模板和有明确成分的电流例继续可用。不能使 subtype intake 自动供给运行器。
- 原 CSV 从未接受名为 intrinsic 的记录。旧版内存对象有这一捷径，缺少录制类型且无法进入统一登记。停止在新资料中凭该宽泛字段推断测量类别。旧版未标记成分的人工电流示例只留作历史证据，不作为今后来源合格的依据。新合成示例明示成分，不能只因程序能运行而将其升级为真实病种。
