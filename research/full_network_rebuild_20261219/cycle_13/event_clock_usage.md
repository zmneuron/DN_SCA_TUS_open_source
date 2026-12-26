# 分离合成事件时钟与积分步长

`FullNetworkRunner.run_raw` 和 `run` 可选传入 `tus_event_step_ms`。必须同时提供已声明的 exposure。该步长是外加兴奋性事件的分箱宽度，单位 ms。默认仍是每个神经步的右端到达。显式指定时，分箱覆盖整数个神经步且必须整除交换块。所有绝对时刻从仿真零点计，PRF 周期从给定门的 onset_ms 计，未足整箱的开启段按重叠长度赋权。每个分箱只在其右端入队。位于整段仿真终点的事件仍待发。它和该步内已积分的输入在收据中分开记录。

示例调用沿用已建的 runner 和合成门。实际使用前核对神经步、交换块及观察窗。未标定的增益不表示治疗参数。

```python
receipt, raw = runner.run_raw(
    "D_TUS", duration_ms=duration, observation_start_ms=start, record_inputs=True,
    exposure=synthetic_exposure, tus_gain_nS_per_pa=synthetic_gain,
    tus_event_step_ms=0.1,
)
clock = receipt.exposure_delivery["event_clock"]
```

`physical-ex-events/1` 记录 EX 端口、按调用顺序排列的全体 GID、逐箱到达时刻和单靶峰值，包括整段末端待发事件。物理摘要使用固定前缀及空字节、端口 0（小端 int32）、目标数（小端 uint64）、GID 向量（小端 int32），随后按到达顺序写入约分后的毫秒分子/分母和换行，再写小端 binary64 峰值。未注入时地址集合为空。它用于核对不同神经网格上实际排程是否一致，不能证明声场相同、压力已知或细胞类型特异效应。原有网格 tick 摘要继续保留。此参数只用于合成控制，不能代替机制交换中独立测定的输入。
