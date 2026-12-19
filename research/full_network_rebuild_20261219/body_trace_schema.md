# 身体轨迹导入接口

代码位置为 `src/dn_sca_tus/full_network/body.py`。

CSV 必须包含：

```text
animal_id,time_s,limb,position_cm,velocity_cm_s,contact
```

支持的肢体标签为 `LF`、`RF`、`LH`、`RH`。接口会保留动物身份和接触状态，
并按肢体汇总速度和接触比例。当前没有神经输出到身体运动的生成器，导入结果
标记为 `measured_trace_interface_only`。

`split_body_trace()` 也按动物执行 `train`、`calibration`、`held_out` 和
`final_confirmatory` 分割，禁止同一动物的轨迹跨 split。
