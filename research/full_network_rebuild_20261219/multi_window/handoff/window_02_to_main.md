# 窗口二 → 主窗口交接（SCA 机制与可辨识性）

## 交接状态

- 工作目录：`research/full_network_rebuild_20261219/multi_window/window_02_sca/`
- 主窗口状态：读取 cycle-17 `decision_status_20261228.md`、`final_audit.md`、cycle-16/17 参数证据。固定 reduced scaffold 可保留为工程基线，SCA profile、PC-loss 归因、TUS transfer 和行为闭环仍未通过生物学验证。
- 窗口一输入：启动时尚未生成，随后已读取 `multi_window/handoff/window_01_to_main.md` 及 `window_01_baseline/handoff_window01_to_main.md`。窗口一确认 `Golgi_L` 入度为 0、端口 EX/IN/SLOW 不是实测 EPSC/IPSC、M3 未实现，并建议暂不整合核心代码修改。
- 全局边界：`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 已完成并复算

1. 比较 SCA1、SCA2、SCA3、SCA6 和其他模型的基因型、年龄/病程、PC 病理、深部核、电生理和行为表型，并评估八月龄小鼠外侧核条件匹配度。
2. 实际运行 8 个候选（H_sham、PC-loss-only、intrinsic-only、local-inhibition compensation、input-timing-only、PC-loss plus intrinsic、PC-loss plus local compensation、cell-composition proxy），三个 seed，固定 `dt=0.1 ms`、`exchange_ms=0.5 ms`、1 s 观察窗，共 24 个状态。`competing_matrix_independent_recheck.json` 重新计算了行数、固定图、边界和分群均值。
3. 实际运行四态交换 `DD/UD/DU/UU`，seed=23，时间步和观察窗固定。报告 firing rate、ISI-CV、CV2、长暂停、burst fraction、aggregate inhibitory/excitatory port proxies、PC/MF 匿名共同时间轴和输入同步性。`mechanism_exchange_independent_recheck.json` 重新计算四态公式和闭合误差。
4. 独立复算既有 cycle-17 多 seed 竞争矩阵和本窗口新矩阵。行数、固定图、边界、共同时间轴和四态闭合均通过。
5. 找到不可辨识反例。两组不同参数在 Lat_E firing rate、CV2、ISI-CV、长暂停上均在预声明容差内，但 synthetic direct-LCN inhibit 与 excite 的方向相反。

## 当前最可信的竞争假设

- `PC-loss-only` 只能作为正常 PC→核抑制方向的工程竞争者。三 seed 中 Lat_E、Lat_I_local、Lat_I_NO 放电率上升，但这不等于 SCA 病理。
- `intrinsic-only` 可以产生与 PC-loss 相反的低率方向，说明低率或不规则性不能单独归因于 PC 抑制减少。
- `PC-loss plus intrinsic` 和 `PC-loss plus local compensation` 可抵消或掩盖静态 PC-loss 方向，必须保留为竞争者。
- `input-timing-only` 和 `cell-composition proxy` 说明共同时间轴、同步性和观察分母能够改变规律性或均值而不改变真实突触电导。
- 当前不存在足以选择某一 SCA 亚型的目标层功能证据。SCA3 只适合作为深部核低率/不规则性的相邻先验，SCA1 只适合作为年龄依赖组成变化先验，SCA6 只适合作为 PC 内在通道病先验。

## 不可区分机制

`local_compensation` 与 `no_local_compensation` 反例的四个 Lat_E 读出差值为

```text
firing_rate_hz       0.0133
cv2                  0.0079
isi_cv               0.0003
long_pause_fraction  0.0038
```

在同一 baseline 读出下，A 方案的 synthetic direct-LCN inhibit 使 Lat_E 下降 `2.1289 Hz`，B 方案的 synthetic direct-LCN excite 使 Lat_E 上升 `2.1289 Hz`。这阻止了“由放电读出确定 TUS 纠正方向”的推断。详细 JSON 为 `window_02_sca/tus_identifiability_counterexample.json`，说明文档为 `identifiability_counterexample.md`。

## 最小补充实验

1. 冻结 SCA 亚型、CAG/基因型、构建体、八月龄病程、性别和动物 roster。
2. 同一动物、同一外侧核和身份明确细胞取得 PC-evoked IPSC 峰值/电荷、Lat_I_local→Lat_E IPSC、MF-EPSC 和 Lat_I_NO→IO IPSC。
3. 同一时钟记录 PC 与 MF 事件、Lat_E/Lat_I/IO spike，加入事件置乱、时间移位和等事件数对照。
4. 对每类细胞取得 F-I、输入电阻、膜时间常数、适应、反跳、ISI-CV、CV2、长暂停和 burst fraction。
5. TUS 需要个体声场/脑内压力、温升、平滑包络、等声 active sham、耳蜗/听觉控制、off-focus 记录和独立动物留出。

## 可进入工程模型的参数

- 固定 manifest 已有的 PC→Lat_E、PC→Lat_I_local、PC→Lat_I_NO、Lat_I_local→Lat_E、MF→Lat_E 连接地址、延迟和 scaffold 峰值，作为工程基线。
- `factor=0.80`、Lat_E bias `0.90`、local inhibitory factor `1.10` 只能作为有界竞争扫描锚点。
- `dt=0.1 ms`、`exchange_ms=0.5 ms`、1 s 观察窗、seed 23/29/31、DD/UD/DU/UU 交换公式和合成共同时间轴接口可进入工程测试合同。
- 匿名 EPSC/IPSC 组件、ClampQuality、共同时钟、事件置乱和动物级 split 可以保留为数据接口。

## 禁止进入正式模型的参数

- 任何 SCA 亚型的 PC-loss 百分比、PC-evoked IPSC 电荷、Lat_I_local 或 Lat_I_NO 电导。
- 把 SCA1/2/3/6 公开表达倍数、细胞比例或 DCN 平均放电直接转成电导、突触权重、F-I 或 TUS transfer。
- 把 `in_clamp_proxy_pC`/`ex_clamp_proxy_pC` 当成真实 PC-evoked IPSC 或 MF-EPSC。
- 把 synthetic direct-LCN gain、signed current、0.48 MHz 频率先验或二维 mV 图形转成脑内 Pa、温升、治疗剂量或疗效。
- 把 GSE160471 的正常抑制性细胞类别直接命名为已验证的 Lat_I_local 或 Lat_I_NO 投射细胞。

## SCA profile 激活建议

**不建议激活任何 SCA profile。** 保持 `SCA_unspecified` 中性。所有候选继续留在 engineering hypothesis 层，直到目标层突触、内在、身份和动物级留出数据同时到位。

## 是否改变当前科学判断

没有改变主窗口的科学判断。窗口二强化了两个结论：

1. PC-loss 不是已确认的 SCA 机制，必须与 intrinsic、local compensation、input timing 和 cell-composition 竞争。
2. 在当前放电读出下存在不可辨识机制，不能从静态放电或 synthetic TUS 方向推断治疗方向。

该交接不授权修改共同 manifest、runner、健康基线或 TUS 核心模块。若主窗口需要核心修改，应先生成隔离 patch、测试和回滚方案，再单独审查。
