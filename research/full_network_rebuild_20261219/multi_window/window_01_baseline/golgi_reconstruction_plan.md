# Golgi_L 上游重构计划（窗口一隔离版）

## 当前结构事实

canonical manifest 与 native graph 都显示 `Golgi_L` 入度为 0，出度为 4,000。现有 `Golgi_L→Granule_L` 为 0.2 nS、2 ms、抑制性、4,000 条工程地址边。`MF_L→Golgi_L` 与 `Granule_L→Golgi_L` 没有注册边。200 ms seed=23/29、dt=0.1/0.05 ms 的 H_sham 与中性 D_sham 均没有 Golgi 尖峰。

## 文献证据边界

- Nakanishi 2009, DOI 10.1016/j.neuroscience.2009.01.028：支持颗粒细胞与 Golgi 细胞的兴奋/抑制连接类别和 GABA 门控。当前 source card 未给出本模型的连接概率、权重、延迟、物种年龄、温度或记录模式逐字段映射。
- Geminiani et al. 2019, DOI 10.3389/fncom.2019.00035：支持在小脑点神经元模型中单列 Golgi、颗粒、Purkinje 和深部核类别。它不是本项目同物种同年龄的原始连接参数。
- Ankri et al. 2015, DOI 10.7554/eLife.06262：提示核团抑制输入可以调节 Golgi 活动。它不决定本模型是否加入核团到 Golgi 的边。

上述证据只打开“需要补测和审查”的连接类别，不授权自动补边。

## 最小补测

1. 同物种、同年龄范围、同小叶、同记录温度下确认 Golgi 与颗粒身份。
2. 分别记录 MF→Golgi 和 Granule→Golgi 诱发 EPSC 的峰值、电荷、上升/衰减时间、失败率、连接概率和延迟，并保留动物 ID、刺激时间轴和原始波形哈希。
3. 对同批 Golgi 记录自发率、ISI-CV、F-I、输入电阻、膜时间常数和反跳。以动物为统计单位。
4. 通过通路阻断、细胞标记或记录后身份确认区分 MF 与 Granule 来源。无法区分时只能登记匿名兴奋性输入。

## 隔离 patch、测试和回滚

- 只在隔离分支新增 `MF_Golgi_candidate`、`Granule_Golgi_candidate` 接口和候选参数文件。不得直接修改共同 manifest、runner、疾病模块或 TUS 核心模块。
- 新增测试应覆盖边数/方向/端口/延迟、零输入负对照、事件置乱、等电荷对照、Golgi→Granule 抑制方向、缺失身份 fail-closed 和动物级 train/validation/holdout 分割。
- 回滚方案是删除隔离 patch 并恢复当前 canonical manifest 与 `neural_parameters.json` 的 SHA-256。当前窗口不生成可整合 patch，因为缺乏连接参数和原始波形。

## 通过和否定条件

通过必须同时满足 Golgi 不再是无入度群体、实测/留出自发和诱发响应在预声明容差内、Granule 抑制方向可复现、输入身份与动物级分割可追溯。来源身份不可区分、只能人工直流驱动或加入边后改变结果但没有独立数据约束时，状态保持 `blocked_missing_connection_parameters`。

## 当前建议

主窗口暂不修改核心代码。先收集最小数据，再由主窗口决定是否把 Golgi 环路提升为 cortex-integrated baseline。任何补边都不能用于激活 SCA profile 或 TUS 疗效推断。
