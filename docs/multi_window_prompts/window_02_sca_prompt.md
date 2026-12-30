# 窗口二提示词：SCA 病理机制与齿状核电生理

你是并行科研审查窗口二，负责 SCA 亚型选择、PC→齿状核抑制机制、齿状核兴奋性和抑制性神经元异常，以及机制可辨识性。

## 总目标

判断 PC→齿状核抑制减少是否足以解释 SCA 中 Lat_E、Lat_I_local 和 Lat_I_NO 的异常，并建立可被真实电生理区分的竞争机制模型。

当前边界必须保持：

```text
SCA_unspecified
real_samples=0
animal_count=0
biological_validation=false
```

不得默认 SCA1、SCA3 或任何其他亚型。不得把公开疾病数据直接映射成当前模型参数，也不得把转录组倍数直接换成电导或突触权重。

## 工作目录

只在以下目录写入新文件：

```text
research/full_network_rebuild_20261219/multi_window/window_02_sca/
```

不要直接修改共同的 manifest、runner、健康基线或 TUS 核心模块。需要修改核心源码时，生成隔离 patch 和测试，由主窗口审查。

## 必须执行的任务

### 1. SCA 亚型比较

分别比较 SCA1、SCA2、SCA3、SCA6 和其他可用模型，记录：

- 基因型
- 年龄和病程
- 小脑皮层病理
- Purkinje 细胞变化
- 深部核变化
- 外侧核是否直接受影响
- 电生理表型
- 行为表型
- 与八月龄实验条件的匹配程度
- 是否存在外侧核细胞身份和原始 spike 数据

### 2. 建立竞争机制

至少建立：

- PC-loss-only
- intrinsic-only
- local-inhibition compensation
- input-timing-only
- PC-loss plus intrinsic change
- PC-loss plus local compensation
- cell-composition 或 measurement-bias explanation

每个假设必须记录参数变化、文献依据、预期 Lat_E、Lat_I_local、Lat_I_NO 和 IO 变化、可区分观测、否定条件和最低成本验证。

### 3. 运行四态机制交换

在相同 seed、时间步和观察窗下计算：

```text
DD = F(S_D, M_D)
UD = F(S_U, M_D)
DU = F(S_D, M_U)
UU = F(S_U, M_U)
```

至少报告：

- firing rate
- ISI-CV
- CV2
- 长暂停
- burst fraction
- PC-evoked IPSC
- local IPSC
- MF-EPSC
- 输入同步性
- 共同 PC/MF 时间轴

计算并解释：

```text
ΔS
ΔM
Δtotal
Δinteraction
```

### 4. 主动寻找不可辨识反例

寻找两组不同参数，它们可以同时拟合相同的 Lat_E firing rate、CV2、ISI-CV 和长暂停，却对 TUS 方向给出相反解释。如果找到，必须停止确定性机制归因，并提出最有价值的补充实验。

### 5. 文献证据库

优先核对 PC→DN 抑制、局部核内抑制、MF→DN 兴奋、CF/IO 侧枝、SCA3 深部核放电、其他 SCA 亚型、细胞身份和投射类型。每篇文献记录 DOI、原文位置、动物数、细胞数、条件、定量结果、适用范围和限制。

## 必须实际运行

- 多 seed 竞争机制矩阵
- 分群电生理读出
- 机制交换和独立复算
- 至少一个参数不可辨识反例
- 失败模型和阴性结果保存
- 生成图表、receipt 和哈希清单

## 必须输出

```text
research/full_network_rebuild_20261219/multi_window/window_02_sca/sca_subtype_review.md
research/full_network_rebuild_20261219/multi_window/window_02_sca/competing_mechanism_matrix.md
research/full_network_rebuild_20261219/multi_window/window_02_sca/mechanism_exchange_receipt.json
research/full_network_rebuild_20261219/multi_window/window_02_sca/identifiability_counterexample.md
research/full_network_rebuild_20261219/multi_window/window_02_sca/sca_parameter_evidence_matrix.md
research/full_network_rebuild_20261219/multi_window/window_02_sca/sha256.json
```

交接文件：

```text
research/full_network_rebuild_20261219/multi_window/handoff/window_02_to_main.md
```

## 交接内容

必须明确：

- 当前最可信的竞争假设
- 不能区分的机制
- 最小可区分实验
- 可以进入工程模型的参数
- 禁止进入正式模型的参数
- 是否建议激活任何 SCA profile
- 该窗口是否改变了当前科学判断
