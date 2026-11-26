# 三类 DN 直接超声响应独立复核

## 检索范围

- 截止日期：**2026-07-16**。
- 数据源：PubMed、CrossRef、OpenAlex，以及原始论文页面、可访问全文、补充材料入口和预印本版本。
- PubMed 使用 5 组检索：DN/小脑核区域超声、DN细胞身份、DN超声电生理、小脑超声补充数据、LCN研究作者追踪。
- CrossRef/OpenAlex 各使用 6 组检索：deep cerebellar nuclei、lateral cerebellar nucleus、dentate electrophysiology、GABAergic/glutamatergic subtype、pre/during/post 和作者追踪。
- 三源原始API响应和 SHA-256 位于 `source_data/` 与 `search_log.csv`。

## 合格数据定义

一项研究必须同时满足：

1. 明确识别 `dn_excitatory_glutamatergic`、`dn_inhibitory_local` 或 `dn_inhibitory_nucleo_olivary`。
2. 报告压力、载频和占空比/脉冲结构。
3. 在目标 DN 细胞上进行局部电生理记录。
4. 提供可提取的 pre/during/post 响应。

PC、其他脑区、未分类小脑核、皮层EEG、MEP、行为、组织学和下游海马/丘脑记录均不能替代。

## 纳入与排除结果

- 三源检索发现并人工裁决 13 条最相关区域级、通路级或错误细胞类型记录，详见 `screening_decisions.csv`。
- 新识别的重要区域级记录包括 2025 年 LCN-tFUS 皮层 EEG 预印本、2025 年小脑核-丘脑传播会议论文和 2026 年深部小脑核 tFUS/EEG 方法报告。
- 这些新增记录提高了“深部小脑核可以被超声靶向”和“必须控制听觉通路”的证据，但没有提供任何三类 DN 的局部、细胞类型明确的超声电生理数据。
- 已重点检查区域级研究的全文/补充材料入口。可访问内容显示记录端点为皮层 EEG、MEP、行为、组织学、通路传播或下游区域；未发现隐藏的 DN_E、DN_I_local 或 DN_I_NO 分型数据。
- 对自动化全文访问受限的 IEEE 会议论文，审计表明确保留访问限制；其索引标题和元数据本身也没有报告任何三类 DN 身份，因此仍不满足最先决的细胞身份门。

## 最终判断

| 细胞类型 | 合格研究 | 合格参数点 | 状态 |
|---|---:|---:|---|
| DN_E | 0 | 0 | `blocked_missing_dn_cell_data` |
| DN_I_local | 0 | 0 | `blocked_missing_dn_cell_data` |
| DN_I_NO | 0 | 0 | `blocked_missing_dn_cell_data` |

**科学阻塞得到独立确认。** 当前不能拟合正式三类 DN 超声适配器，不能建立有实验依据的增强/抑制双向协议，也不能注册 `mainline.normal_v2_dn_tus_candidate`。区域级结果只能用于靶向可行性、声学参数边界和混杂控制，不能用于三类细胞参数迁移。

## 可审计文件

- `search_log.csv`：每个数据库、查询、结果数、原始文件和 SHA-256。
- `source_data/`：PubMed、CrossRef、OpenAlex 原始响应。
- `screening_decisions.csv`：逐篇身份、声学参数、记录端点、补充材料和排除原因。
- `cell_type_evidence_matrix.csv`：三类 DN 最终证据矩阵。
- `final_evidence_status.json`：机器可读科学阻塞状态。
- `FILE_MANIFEST.csv`：交付文件大小和 SHA-256。
