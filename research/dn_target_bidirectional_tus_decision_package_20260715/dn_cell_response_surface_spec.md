# DN细胞超声响应面规范

## 原则

三类DN使用独立响应面。响应面将局部声学剂量转换为可验证的细胞协议输出，而不是直接返回任意正负电流。

## 输入

- `pressure_peak_kpa`
- `carrier_freq_hz`
- `prf_hz`
- `duty_cycle`
- `pulse_width_ms`
- `train_duration_ms`
- `inter_train_interval_ms`
- `phase_rad`
- `baseline_state_id`
- `temperature_delta_c`
- `cell_type`

## 输出

- 刺激前、刺激期、刺激后放电率变化。
- spike-time locking、ISI/CV、burst、pause和适应。
- 抑制解除后的反跳峰值、潜伏期和恢复时间。
- 响应方向：兴奋、抑制、双相、无效或不确定。
- 参数点证据等级、来源PMID/DOI和合法凸包。
- NEST适配器参数及其拟合误差；适配器不得改变原单细胞目标方向。

## 建模阶段

1. 原始实验参数点逐点录入，不插值。
2. 每类DN独立运行正常单细胞协议。
3. 使用PySONIC/NICE进行尺寸、膜电容和通道敏感性分析，但输出保持hypothesis-only。
4. 至少两个独立实验点方向一致后，才允许在凸包内插值。
5. 使用单调约束或分段插值，不建立全域多项式外推。
6. 将响应适配为`I_stim`、阈值调制或通道参数调制时，必须重新通过I–F、适应、反跳和恢复协议。

## 双向门

- 增强协议：DN_E刺激期或刺激后输出增加，且不是由删除silent cells造成。
- 抑制协议：DN_E输出下降，同时排除温升和听觉路径作为唯一解释。
- 三类DN至少9/10 seeds方向一致。
- 95% bootstrap CI不跨0。
- 关闭DN_I_local、NO→IO和DN_E直接响应后，效应变化必须符合预注册方向。

当前证据不足以填写任何DN超声增益，因此所有响应面初始状态为`blocked_missing_dn_cell_data`。
