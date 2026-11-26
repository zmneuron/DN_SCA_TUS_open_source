# DN-TUS 开源数据审计

日期：2026-07-28

## 结论

- 当前开源数据可增强跨脑区 tFUS 参数先验、分析流程和候选机制排序。
- 当前仍没有可分别校准 `DN_E`、`DN_I_local`、`DN_I_NO` 的直接 DN 超声数据。
- 三类 DN 的 formal Tier-A 计数均保持为 0，candidate 晋级继续阻塞。
- 任何 S1、POm 或转录组参数都不得直接写入 formal DN response surface。

## 已下载并校验

- DANDI 000173：118 个 NWB，30 只动物，2425 个 unit-table 行，27927469 个 spike。118 个文件 identifier 含 `sham`，真实/假刺激标签仍未解析。
- DANDI 000955：11 个 NWB，1 只动物，134 个 unit-table 行，1061662 个 spike。NWB unit 表没有每单元 CaMKII/PV 或 optotag 分类字段。
- DANDI 001200：54 个 NWB，2 只动物，516 个 unit-table 行，1328013 个 spike。`celltype_label` 的实际取值为 S1/POm；病毒类型只存在于 session 注释。
- GEO GSE184385：480 个 VGLUT2-related 细胞，15632 个基因行。
- DANDI 000945：75 个 NWB，10 只动物，4868 个 unit-table 行；包含 RSU/FSU 波形分类标签。
- DANDI 001199：229 个 NWB，13 只动物，3709 个 unit-table 行；标签主要为未知值或脑区。

## 标识符与元数据审计

- DANDI 000955 实际 PRF：[30, 300, 1500, 3000, 4500] Hz；pulse duration：[4, 40, 200, 600] μs；duration：[67] ms；drive voltage：[5, 7] V。
- DANDI 000955 描述写有 400 μs，但本地 identifier 实际出现 600 μs；模型应以逐文件 identifier 为准并记录此差异。
- DANDI 001200 实际 tFUS PRF：[30, 300, 1500, 3000, 4500] Hz；pulse duration：[200] μs；duration：[67] ms；drive voltage：[5, 10, 15] V。
- DANDI 001200 包含 27 个可按 identifier 解析的 tFUS 文件，以及 27 个 optogenetic/未解析文件。

## 转录组候选机制先验

- `Kcnn2`：388/480 个细胞非零，非零比例 80.8%。
- `Kcnk10`：220/480 个细胞非零，非零比例 45.8%。
- `Gabra1`：423/480 个细胞非零，非零比例 88.1%。
- `Gabra2`：337/480 个细胞非零，非零比例 70.2%。
- `Piezo1`：4/480 个细胞非零，非零比例 0.8%。
- `Piezo2`：13/480 个细胞非零，非零比例 2.7%。
- `Trpc6`：22/480 个细胞非零，非零比例 4.6%。

这些表达结果只用于候选机制排序；不证明通道介导超声响应，也不提供抑制性 DN 亚型参数。

## 证据转移矩阵

| 数据集 | 层级 | 允许用途 | formal 参数转移 |
|---|---|---|---|
| `dandi-000173-tfus-s1` | Tier-C | cortical in-vivo spike-response analysis pipeline；long-timescale pre/post tFUS plasticity prior；sham/off-target sensitivity analysis after label resolution | 否 |
| `dandi-000955-tfus-camkii-s1` | Tier-C | PRF and pulse-duration response-shape prior；awake cortical tFUS spike-analysis pipeline；hypothesis generation for cell-selective ultrasound effects | 否 |
| `dandi-001200-tfus-camkii-pv-s1-pom` | Tier-C | S1-versus-POm regional response prior；PRF, pulse-duration, and drive-voltage response-shape prior；session-level CaMKII/PV viral-condition sensitivity analysis | 否 |
| `geo-gse184385-counts` | Tier-B-prior | mouse excitatory cerebellar-nuclei channel-expression prior；ranking K/AHP and GABA-related candidate mechanisms | 否 |
| `dandi-000945-awake-s1-tfus` | Tier-C | awake S1 RSU-versus-FSU response-shape prior；animal-level PRF sensitivity analysis；artifact and anesthesia sensitivity analysis | 否 |
| `dandi-001199-s1-pom-tfus` | Tier-C | S1/POm pathway and target-location response prior；PRF, pulse-duration and drive-voltage sensitivity analysis；sham/control pipeline development where labels resolve | 否 |

## 必须保持的阻塞

- `DN_E` direct-ultrasound Tier-A：0。
- `DN_I_local` direct-ultrasound Tier-A：0。
- `DN_I_NO` direct-ultrasound Tier-A：0。
- 无 DN-focus/off-focus/sensory 配对数据。
- 无 DN 机制阻断实验。
- 无正常动物与 SCA 动物的预注册配对验证。
