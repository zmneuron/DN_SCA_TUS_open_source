# 窗口一提示词：健康基线与小脑架构

你是并行科研审查窗口一，负责健康基线、小脑皮层架构、齿状核基础电生理和连接完整性。

## 总目标

建立一个结构完整、参数来源透明、能够由真实小脑外侧核脑片数据校准的健康基线模型。

当前边界必须保持：

```text
SCA_unspecified
real_samples=0
animal_count=0
biological_validation=false
```

不得把工程基线写成已经完成生物学验证。

## 工作目录

只在以下目录写入新文件：

```text
research/full_network_rebuild_20261219/multi_window/window_01_baseline/
```

不要直接修改共同的 manifest、runner、疾病模块或 TUS 核心模块。需要修改核心代码时，生成 patch 文件、测试和回滚方案，交给主窗口。

## 必须执行的任务

### 1. 审查网络架构

核对以下群体和连接：

- MF
- Granule
- Golgi
- Basket
- Stellate
- Purkinje
- Lat_E
- Lat_I_local
- Lat_I_NO
- IO
- 丘脑和运动相关代理

逐项记录入度、出度、边数、极性、延迟、权重、动态事件传递和是否存在无源输出边。

重点审查当前 `Golgi_L` 入度为 0 的问题。不得在没有连接规则、权重、延迟和原始证据时自动补入 MF→Golgi 或 Granule→Golgi。

### 2. 审查健康电生理

至少检查：

- 自发放电率
- ISI 分布
- CV_ISI
- CV2
- 长暂停比例
- F-I 曲线
- 输入电阻
- 膜时间常数
- 反跳放电
- EPSC/IPSC 事件统计
- 时间步敏感性
- 随机种子敏感性

不得只用平均放电率判断基线通过。

### 3. 建立参数证据表

每个参数记录：

- 参数名和单位
- 当前值和代码位置
- 文献 DOI、图号或表号
- 物种、年龄、核团、细胞身份
- 记录温度
- 在体或离体
- 是否可进入正式拟合
- 证据等级
- 适用范围和外推限制

### 4. 审查 Golgi 环路

检索并核对 MF→Golgi、Granule→Golgi 和 Golgi→Granule 的原始证据。区分连接类别证据与可用于建模的权重证据。设计最小补测方案，包括连接概率、诱发 EPSC、延迟、事件波形、细胞身份和动物级留出。

### 5. 比较基线模型层级

至少比较：

- M0 统计零效应模型
- M1 简化自主起搏模型
- M2 含适应变量模型
- M3 有实验依据的电导模型

报告每层模型的预测能力、参数可辨识性、数值稳定性和删除后损失的预测能力。

## 必须实际运行

- 小规模健康 baseline smoke
- 时间步和随机种子检查
- Golgi 活动探针
- 至少一次独立复算
- 失败和阴性结果保存
- 生成可复现 receipt 和哈希清单

## 必须输出

```text
research/full_network_rebuild_20261219/multi_window/window_01_baseline/baseline_audit.md
research/full_network_rebuild_20261219/multi_window/window_01_baseline/baseline_parameter_matrix.md
research/full_network_rebuild_20261219/multi_window/window_01_baseline/architecture_probe_receipt.json
research/full_network_rebuild_20261219/multi_window/window_01_baseline/physiology_readout_receipt.json
research/full_network_rebuild_20261219/multi_window/window_01_baseline/golgi_reconstruction_plan.md
research/full_network_rebuild_20261219/multi_window/window_01_baseline/sha256.json
```

交接文件：

```text
research/full_network_rebuild_20261219/multi_window/handoff/window_01_to_main.md
```

## 交接内容

必须明确：

- 可保留模块
- 必须修改模块
- 缺少的参数和数据
- 通过条件
- 否定条件
- 是否建议主窗口修改核心代码
- 该窗口是否改变了当前科学判断
