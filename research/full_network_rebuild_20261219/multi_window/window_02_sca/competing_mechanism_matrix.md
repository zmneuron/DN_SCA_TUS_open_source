# 竞争机制矩阵与分群读出

## 运行合同

所有候选都在同一 `model_id`、同一 2,576 单元 scaffold、`dt=0.1 ms`、`exchange_ms=0.5 ms`、1 s 观察窗和 seed `23, 29, 31` 下运行。矩阵收据为
`competing_matrix_receipt.json`，每个候选 3 个 seed 共 24 个状态。`cell_composition_proxy` 不改变网络，只改变观察分母，不能解释为真实细胞丢失。

全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。
公开转录组或细胞比例不被转换为电导、突触权重或 TUS transfer。所有参数变化都是隔离的工程候选。

## 候选定义

| 候选 | 参数变化 | 依据和解释 | 预期 Lat_E / Lat_I_local / Lat_I_NO / IO 方向 | 最小区分观测 | 否定条件 |
|---|---|---|---|---|---|
| PC-loss-only | PC→三类外侧核抑制峰值乘 `0.80` | 正常 PC→核抑制符号和短潜伏期有相邻证据，缺 SCA 特异 IPSC 定量 | Lat_E ↑，Lat_I_local/NO 受释放和反馈影响通常 ↑，IO 方向不预设 | PC-evoked IPSC 峰值/电荷、PC 事件与三类核细胞同轴 spike | PC-evoked IPSC 不变或 Lat_E 不随通路隔离释放 |
| intrinsic-only | PC 因子保持 1.0，Lat_E bias 乘 `0.90` | SCA3/其他亚型存在 PC/DN 内在和网络读出竞争 | Lat_E ↓，局部/NO 通过网络耦合改变，IO 不定 | 单细胞 F-I、输入电阻、适应/反跳和自发 spike | F-I 与健康一致而突触端点改变 |
| local-inhibition compensation | PC 因子 `0.80`，Lat_I_local→Lat_E 峰值乘 `1.10` | 局部核内抑制必须和 PC 抑制分开 | Lat_E 的 PC-loss 增幅被部分抵消，Lat_I_local 仍可能 ↑，IO 不定 | Lat_I_local→Lat_E 诱发 IPSC、配对放电和局部阻断 | 局部 IPSC 无增益且 Lat_E 仍呈纯 PC-loss 方向 |
| input-timing-only | 静态通路和 intrinsic 不变，只加入合成共同 EPSC/IPSC 时间轴 | 共同输入、同步性和暂停可能改变 CV 而不改变静态权重 | 平均率可近似不变，CV/暂停可变，IO 取决于时间耦合 | PC/MF 共同时间轴、事件置乱、等事件数和时间移位 | 置乱/时间移位后读出仍完全相同 |
| PC-loss plus intrinsic | PC `0.80` + Lat_E bias `0.90` | 用来检验 PC 释放和内在低率的抵消 | Lat_E 方向由两轴竞争，规律性可能改善或恶化 | PC-evoked IPSC + F-I + 同一细胞 spike | 任一轴单独即可解释全部预注册终点 |
| PC-loss plus local compensation | PC `0.80` + local IPSC `1.10` | 检验局部反馈是否能掩盖 PC-loss | Lat_E 增幅变小，局部细胞和 IO 方向不固定 | 局部 IPSC、PC IPSC、Lat_E/Lat_I 成对记录 | 局部通路阻断不改变 Lat_E 方向 |
| cell-composition / measurement-bias | 网络参数不变，仅去除每五个 Lat_E GID 中的一个作为观察子集 | 细胞身份或取样比例变化可改变群体均值，不能写成病理电导 | 网络真实方向不变，观测均值可移动 | 细胞身份、完整 roster、动物级细胞组成和盲法取样 | 全量 roster 与身份核查后仍有同方向单细胞效应 |

## 三 seed 群体均值

以下为 3 seed 的工程均值。每个条目顺序为 `firing rate Hz / ISI-CV / CV2 / 长暂停比例 / burst fraction`。burst 定义为相邻 ISI `<10 ms`。当前窗口内多数群体 burst fraction 为 0，IO 约 0.02，属于固定短窗口的阴性结果。

| 候选 | Lat_E | Lat_I_local | Lat_I_NO | IO |
|---|---|---|---|---|
| H_sham | 15.064 / 1.210 / 0.230 / 0.084 / 0.000 | 8.973 / 0.915 / 0.570 / 0.453 / 0.000 | 32.247 / 0.270 / 0.101 / 0.000 / 0.000 | 1.057 / 0.775 / 1.059 / 0.783 / 0.021 |
| PC-loss-only | 24.164 / 1.173 / 0.123 / 0.035 / 0.000 | 12.667 / 0.817 / 0.528 / 0.360 / 0.000 | 37.798 / 0.280 / 0.092 / 0.000 / 0.000 | 0.991 / 0.785 / 1.063 / 0.774 / 0.023 |
| intrinsic-only | 7.982 / 0.779 / 0.313 / 0.127 / 0.000 | 6.784 / 0.864 / 0.615 / 0.586 / 0.000 | 28.313 / 0.216 / 0.104 / 0.000 / 0.000 | 1.131 / 0.725 / 0.995 / 0.773 / 0.018 |
| local-inhibition compensation | 24.130 / 1.171 / 0.122 / 0.032 / 0.000 | 12.649 / 0.786 / 0.497 / 0.363 / 0.000 | 37.774 / 0.280 / 0.092 / 0.000 / 0.000 | 0.991 / 0.785 / 1.063 / 0.774 / 0.023 |
| input-timing-only | 15.064 / 1.210 / 0.230 / 0.084 / 0.000 | 8.973 / 0.916 / 0.571 / 0.452 / 0.000 | 32.247 / 0.270 / 0.101 / 0.000 / 0.000 | 1.057 / 0.775 / 1.059 / 0.783 / 0.021 |
| PC-loss plus intrinsic | 16.566 / 0.806 / 0.154 / 0.044 / 0.000 | 10.649 / 0.777 / 0.489 / 0.412 / 0.000 | 34.381 / 0.265 / 0.095 / 0.000 / 0.000 | 1.021 / 0.791 / 1.074 / 0.773 / 0.021 |
| PC-loss plus local compensation | 24.130 / 1.171 / 0.122 / 0.032 / 0.000 | 12.649 / 0.786 / 0.497 / 0.363 / 0.000 | 37.774 / 0.280 / 0.092 / 0.000 / 0.000 | 0.991 / 0.785 / 1.063 / 0.774 / 0.023 |
| cell-composition proxy | 15.064 / 1.210 / 0.230 / 0.084 / 0.000 | 8.973 / 0.915 / 0.570 / 0.453 / 0.000 | 32.247 / 0.270 / 0.101 / 0.000 / 0.000 | 1.057 / 0.775 / 1.059 / 0.783 / 0.021 |

## 输入与突触读出边界

- `aggregate_port_proxy` 中的 `in_clamp_proxy_pC` 和 `ex_clamp_proxy_pC` 是 native conductance-bin 的工程端口代理，不是 voltage-clamp 记录。
- PC-evoked IPSC、local IPSC 和 MF-EPSC 没有真实波形。矩阵同时记录 scaffold 的工程峰值代理，分别为 PC→Lat_E `0.8 nS`、Lat_I_local→Lat_E `0.05 nS`、MF→Lat_E `1.5 nS`。这些数值不能称为 SCA 参数。
- 合成共同时间轴包含匿名 EPSC 事件 `100, 300, 600, 900 ms`，匿名 IPSC 事件 `100, 600 ms`，`dt=0.1 ms`。PC/MF 名称仅在读出标签中作为待测时间轴，不对 EPSC/IPSC 做通路身份赋值。
- 共同事件同步性为共享 2 个事件，PC 端比例 `1.0`，MF 端比例 `0.5`。没有同动物 PC/MF 记录时，该数值只是合成输入检查。

## 运行检查

`competing_matrix_receipt.json` 的 `row_count`、`fixed_graph`、`boundary`、`common_axis` 和 `all_requested_candidates` 均为 `true`。此前项目 cycle-17 的 `verify_competing_mechanisms.py` 也对 15 个既有状态和 `PC_loss_only, seed=29` 进行了独立重算，全部通过。所有结果都是工程筛选，不能宣称 PC-loss 是已确认的 SCA 机制。
