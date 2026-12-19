# EPSC/IPSC 导入接口

代码位置为 `src/dn_sca_tus/full_network/synaptic.py`。

CSV 必须包含：

```text
animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor
```

`receptor` 只能填写 `EPSC` 或 `IPSC`。可以增加 `source_label` 和
`evidence_label`，但不填写时会保留 `measured_unspecified_source` 和调用者
提供的证据等级。

导入器会保留动物和细胞身份，拒绝缺失列、负时间、非正动力学时间常数和
非有限数值。事件标签不会被自动映射为 MF、CF、Purkinje 或局部抑制来源。

`charge_proxy_pA_ms` 只是峰值乘衰减时间的筛查代理，正式分析必须使用原始
波形积分。当前分支没有真实 EPSC/IPSC 文件被导入，也没有用合成事件校准主模型。

`split_synaptic_events()` 接受动物级 split mapping，支持 `train`、
`calibration`、`held_out` 和 `final_confirmatory`。同一动物的所有细胞和事件
必须进入同一个 split，缺少 assignment 或使用未知 split 都会报错。
