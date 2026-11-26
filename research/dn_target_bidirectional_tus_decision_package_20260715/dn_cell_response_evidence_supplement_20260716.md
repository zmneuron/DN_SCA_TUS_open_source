# 三类 DN 超声证据审计（截至 2026-07-16）

## 结论

- `dn_excitatory_glutamatergic`：`blocked_missing_dn_cell_data`。
- `dn_inhibitory_local`：`blocked_missing_dn_cell_data`。
- `dn_inhibitory_nucleo_olivary`：`blocked_missing_dn_cell_data`。
- `mainline.normal_v2_dn_tus_candidate` 的细胞响应证据门：**未通过**。

现有研究支持低强度超声能够靶向小脑或深部小脑核，并支持细胞类型选择性、机械敏感通道、热效应和听觉/振动混杂均可能影响结果。但是，没有纳入论文同时满足：明确识别上述某一 DN 细胞类型、完整报告关键声学参数、并提供该细胞类型的 pre/during/post 电生理响应。因此没有任何记录被标为 `direct_experimental`，也没有向响应面填入数值。

## 证据边界

- PMID 32746292 等区域级研究只能证明深部小脑核可作为刺激区域，不能区分 DN_E、local DN_I 与 DN_I_NO。
- PMID 23029495 和 25589749 可约束核橄榄细胞正常电生理与 PC 输入整合，但不提供超声传递函数。
- PMID 33947867、35078979、37098060 和 40340797 只可作为其他脑区/细胞体系的机制代理。
- SONIC/NICE、PySONIC 和 MorphoSONIC 仅用于敏感性与实验设计，不得生成 candidate 的正式 DN 响应数据。
- PC、未分类 DCN 或其他脑区结果均不得通过重命名或 gain 缩放转成三类 DN 响应。

## Candidate 门

只有三类响应分别获得可追溯的实验数据，并且增强和抑制方向各有至少两个独立、方向一致的参数点后，才能解除当前 blocked 状态。正式插值只能位于各细胞类型自身实验凸包内，凸包外必须拒绝运行。
