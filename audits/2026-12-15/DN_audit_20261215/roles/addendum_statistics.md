# 补核　GSE246183 的两只 30 周小鼠改变了哪些结论

**判断**　作者笔记本把 5822 归入 WT，58231 归入 SCA1。GEO 与补表 S1 的小鼠样本页完全一致。归档 H5AD 的实际标签恰在这两只鼠上相反。v28 主结果和 v31 动物表沿用了 H5AD，v30 对更正方向的记载正确，却误称 H5AD 已经更正。按作者分组重新汇总，30 周 34 项中有 13 项反号。两种分组都只能提供探索性趋势，原双侧检验在现有样本量下不可能达到 0.05。

## 一　如何判定哪个版本对应作者代码

| 30 周样本 | GEO 与 S1 小鼠样本页 | 作者按 batch 重新赋值 | H5AD 实存、v28 主列和 v31 | H5AD 中 DCN 核数 |
|---|---|---|---|---:|
| 5822，GSM7864627 | WT，第 27 行 | WT | SCA1 | 18 |
| 58231，GSM7864629 | SCA1，第 29 行 | SCA1 | WT | 62 |

- [逐样本对应](../tests/cohort_peer/labels.csv#L26)核对了 30 鼠的 batch、年龄、GEO 样本和分组。GEO、S1 样本页与作者 30/30 相符。其余 28 鼠的 H5AD 标签也与作者相同。[v28 历史判定](../tests/disease/input/research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_evidence.json#L84)、[v30 第 5–19 行](../tests/disease/input/research/open_data_v30_sca1_metadata_correction/derived/sca1_metadata_correction_evidence.json#L5)及[v31 第 12 行](../tests/disease/input/research/open_data_v31_sca1_dcn_coarse_identity/derived/sca1_dcn_coarse_identity_contract.json#L12)均须区分原文件标签与作者赋值。保留旧合同和结果，未来若复现作者分组，应使用 v28 已有的 table 分支，记录为有来源依据的标签纠正。
- [来源代码及保存输出](../tests/cohort_peer/notebook_extract.txt#L5)先读 211027_mouse.h5ad，再按样本列表给内存中的 genotype 赋值。后续写入目标为两个另名的 220325 插补文件，无回写原文件的语句。按作者分组得全体核数 WT 161,541、SCA1 156,771，恰好匹配保存的两条 MAGIC 日志。按原文件标签则为 164,722 和 153,590。该单元保存的执行序号为空，已有输出只能作为佐证。[本地解码和作者仓库核对](../tests/cohort_peer/crosscheck.out)的 Git blob 相同，均为 1afd4a2aed40ae7d0d470af950bca6a0445bbea9。没有证据支持另一次反向更正。不能从笔记本证明动物 DNA 基因型、全部下游分析所用版本或作者输入与公开文件逐字节一致。
- [核数核对](../tests/cohort_peer/metadata.out#L9)显示，作者分组的 DCN 核数为 WT 1,871、SCA1 642，原标签为 1,915、598。S1 簇计数页却为 590、1,887，即使调换列也不等于前两者。S1 样本页另有 18 周的 65731、65732 全体核数与 H5AD 不同。因而可采信其中与作者、GEO 一致的样本标签，簇计数仍不能支持基因型组成结论。

## 二　复算 1,020 行后保留的结果

[v28 合同](../tests/disease/input/research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_contract.json#L15)以动物为单位。按各鼠原表计数和文库量复算 log₂(CPM+1)，在各年龄取 SCA1 均值减 WT 均值。30 鼠 × 34 基因无重复、缺项或非有限值，保留 72 个零计数。两种标签、两套核数条件共 680 项，按旧口径可估 578 项。[独立结果](../tests/cohort_peer/quantities.out#L1)与原表效应最大绝对差小于 4×10⁻¹⁵，全部精确 p、BH q 相同。

| 口径 | 可估／计划 | 每组各删一鼠仍同向 | 且绝对差 ≥ log₂(1.5) | 最小 p | 最小 q |
|---|---:|---:|---:|---:|---:|
| H5AD 全鼠 | 170/170 | 79 | 42 | 0.10 | 0.4722 |
| 作者全鼠 | 170/170 | 81 | 40 | 0.10 | 0.4722 |
| H5AD，每鼠至少 20 个 DCN 核 | 136/170 | 67 | 35 | 0.10 | 0.5440 |
| 作者，每鼠至少 20 个 DCN 核 | 102/170 | 52 | 27 | 0.10 | 0.4080 |

[分层原表](../tests/cohort_peer/summary.csv)显示，排除低核数的 6 鼠后，12 周两种标签均余 WT 2 只、SCA1 0 只。30 周原标签余 2 比 2，作者标签余 1 比 3，后者无法做两组各删一鼠的稳健性检验。原表按此缺项。BH 按每个分组和筛选策略实际可估项分别计算，不能以筛掉更多条目后最小 q 变小主张改善。每组各删一只的全部组合与归档稳健标记完全一致。若误作两组总共删一只，578 条中有 64 条稳健标记、27 条大幅趋势标记会变。

**为什么没有显著结果也不能据此声称无效应。** 3 比 3 时每个年龄只有 20 种等大小分配。任何分配与其互补分配的均值差绝对值相同，双侧精确 p 最低为 2/20。2 比 2 最低为 2/6，3 比 2 即使只有一种最极端分配也至少为 1/10。并列只会抬高下限。故所有可估条件的原始 p 和 BH q 均不可能达到 0.05。稳定同向和幅度筛查只能产生待验证候选，各年龄来自不同个体，不能从符号变化推出个体轨迹或正式年龄交互。

[30 周逐基因变化](../tests/cohort_peer/direction_changes.csv#L138)中，13 项反号、21 项同向。Gabra5 从 −1.9013 变为 +0.6308，失去稳健性。Gabrb2 从 +0.0038 变为 −0.0501，两者均未达到幅度标准。Kcnn2 从 +0.2709 变为 +0.5930，后者达到原趋势条件。30 周大幅稳健项由 8 变为 6，仅 Kcnn1 和 Piezo2 同时保留。不得用方向一致率或候选数量来挑标签。

## 三　文献一致性与粗标记筛选的分母

1. [核级文献导出与逐鼠结果](../tests/cohort_peer/missing_and_agreement.csv)有 168/170 条对应，缺 12 周 Piezo1 和 30 周 Best1。另 5 条缺有限的核级 log₂ 倍数变化值。[主审原表摘录](../tests/disease/derived/non_numeric_S4.csv)记录两项 inf、三项 #NAME?。v30 将这五项都计入分母且记未同向，重现 114/168。只在 163 条有限值中比符号，H5AD 为 114/163、作者为 118/163。仅按另列的 source_direction 标签则为 118/168 与 122/168，不能混用。原严格筛选的 7 项均来自 5、12、18、24 周，双版本均同向 7/7，无法裁定 30 周标签，也不提供独立动物重复。
2. [v31 分母核验](../tests/cohort_peer/marker_coverage.csv#L16)覆盖 540 条动物读数，均有值，86 条未达到每类至少 5 核。旧表 75/90 项可估，最小 p=0.10，最小分族 q=0.25。沿用原筛选和每组至少两只的实际口径，按作者分组仅 74/90 项满足数量条件。30 周未检出标记的比例由 2 比 2 变为 1 比 3。对比例按分子核数筛选会移除低比例样本，所得趋势限于满足筛选的样本。本轮仅核分母与旧统计，未重建核表达或重算 v31 效应。以上证据不识别投射亚型、功能电流或超声响应。

## 复核记录

[规则与时间戳](../tests/cohort_peer/ledger.tsv)先后登记[主规则](../tests/cohort_peer/protocol.md)、[删鼠口径](../tests/cohort_peer/protocol_02.md)及[发现字段不一致后的缺失复核](../tests/cohort_peer/protocol_03.md)。2026-12-15 04:46:09 UTC 锁定[独立裁决](../tests/cohort_peer/verdict.md)及[哈希清单](../tests/cohort_peer/independent.sha256)，随后才核对主审表和[作者仓库记录](../record/author_github.json)。[交叉核验](../tests/cohort_peer/crosscheck.out)的 30 个样本、578 个可估结果、168 条方向对照、两套各 90 条标记分母和六处作者源码摘录相符。[元数据程序](../tests/cohort_peer/metadata.py)只读 H5AD 四列观测代码及类别，未对整份大文件重算哈希。[定量程序](../tests/cohort_peer/quantitative.py)只使用隔离副本既有小表。未执行作者笔记本，未访问未解封留出，未改原项目。
