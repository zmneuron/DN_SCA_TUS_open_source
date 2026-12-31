# 窗口一 → 主窗口交接

日期：2026-12-28 UTC。窗口一所有文件位于本目录，未修改共同 manifest、runner、疾病模块或 TUS 核心模块。

## 可保留模块

- 固定 reduced scaffold 的 22 群、2,576 单元、50 通路、70,876 生成边和 46,540 注册核心边合同。
- native graph 入度/出度审计、事件时间轴、受体端口统计和 8 组可复算的 200 ms engineering smoke。
- M0_null、M1_LIF、M2_AdEx 的 DN-focused calibration 层及其“无观测目标不选模”的合同。
- EX/IN/SLOW 事件统计接口，前提是继续标注 `measured_EPSC_IPSC=false`。

## 必须修改或补证模块

- `Golgi_L` 上游结构必须补充 MF→Golgi 与 Granule→Golgi 的来源、地址规则、连接概率、权重和延迟，或明确保留匿名输入模型。
- 健康 cortex-integrated baseline 需要同制备、同核团、同细胞身份的单细胞 F-I、输入电阻、膜时间常数、反跳、自发 spike、MF-EPSC、PC-evoked IPSC 和局部 IPSC。
- M3 若仍是研究要求，需要主窗口提供正式定义、参数、事件接口和独立测试。当前源码没有 M3，本窗口不伪造。

## 缺失数据

- `real_samples=0`、`animal_count=0`，没有健康或 SCA 动物电生理、EPSC/IPSC 原始波形、年龄/温度/记录模式完整元数据。
- 没有同物种同年龄小脑皮层 MF/Granule→Golgi 连接概率和诱发波形。
- 没有可用于模型选择的独立观测目标和动物级留出。

## 通过条件

1. Golgi 不再是无入度群体，且两类上游输入有可追溯来源与身份。
2. 健康单细胞和突触读出在预注册容差内通过独立动物级留出。
3. 时间步、随机种子和初始条件敏感性在冻结图和预声明窗口内通过。
4. 任何模型选择都使用独立观测目标，不用 engineering smoke 评分。

## 否定条件

- 继续把 Golgi→Granule 作为“完整颗粒层环路”。
- 把 200 ms synthetic smoke、F-I probe、端口 EX/IN 统计或 D_sham 负对照写成健康生理验证。
- 用邻近论文、转录组倍数、公开深部核均值或二维超声 mV 图补齐缺失参数。
- 在没有原始波形和动物分层前激活 SCA 亚型参数、PC-loss 定量归因或 TUS 疗效结论。

## 是否建议修改核心代码

当前不建议主窗口直接修改核心代码。只建议在独立分支生成候选 patch、测试和回滚方案，等待最小连接数据后再审查。窗口一已保存负结果、M3 未实现失败记录、8 个事件文件、独立复算和输入哈希，主窗口可直接复核。
