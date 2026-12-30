# 原生 TUS 连续电导 ABI（cycle-120）

本文记录当前已经实现的工程传输入口。它不改变默认 TUS 模式，也不表示声学标定、细胞响应或 SCA 机制已经获得验证。

## 入口

`neural_advance_conductance` 是独立于旧 `neural_advance(... wave ...)` 的 C ABI。每次调用接收：

- 递增且唯一的全局 GID 列表
- 每个 GID 独立的 `(g_fast, g_K, g_GABA)` `float64[channel, step]` 波形，单位 nS
- 每个 GID 独立的 `E_fast`、`E_K_US`、`E_GABA_tonic`，单位 mV
- 可选传统 `dc_pA`，仍按旧 current 合同处理
- 逐通道、逐时间步 refractory audit 缓冲区

调用在改变时钟、膜电位或事件队列前拒绝以下情况：重复或未排序 GID、越界 GID、相位编码器目标、形状不匹配、非有限值、负电导、非法反转电位或缺少 audit 缓冲区。调用完成后由 `neural_check_conductance_interval` 核对指针、时间步和通道数，再由 `neural_clear_conductance` 清除临时绑定。

膜更新使用

```text
I_ext(V) = g_fast (E_fast - V)
          + g_K (E_K_US - V)
          + g_GABA (E_GABA_tonic - V)
```

其中 `nS × mV = pA`。Euler 和 exponential-midpoint 都把外部电导并入总电导，旧 signed-current waveform 仍走原路径，没有隐式 fallback。

## runner 集成边界

`CanonicalConductanceBinding` 先通过 `expand_binding_to_network_packet` 将三个
canonical DN cell-type waveform 显式展开到注册的 `Lat_E_L`、`Lat_I_local_L` 和
`Lat_I_NO_L` GID。`FullNetworkRunner.run_raw(...,
conductance_binding=...)` 随后逐 neural step 调用
`NeuralCircuit.advance_conductance`，并在 receipt 中写出
`native_backend_call_chain`、目标 GID 数、调用次数和完整时间覆盖。该参数不能与
旧 signed-current 或 generic TUS gain 同时使用。缺少 ready binding、时间轴不完整或
路线为 sham 时在 runner 状态改变前拒绝。该调用链属于工程传输能力，仍不等于
声学校准或生物机制识别。

## 测试证据

`tests/unit/test_native_conductance_backend.py` 验证了双 GID 独立波形、零电导与旧路径一致、非法 packet 在状态改变前拒绝，以及逐通道 refractory audit。cycle-120 最新聚焦回归为 **151 passed**，独立复核见 [`cycle_120/regression_02/independent_recheck_04.json`](../research/full_network_rebuild_20261219/cycle_120/regression_02/independent_recheck_04.json)，整合收据见 [`cycle_120/integration_audit_05/receipt.json`](../research/full_network_rebuild_20261219/cycle_120/integration_audit_05/receipt.json)。

cycle-121 新增 `tests/unit/test_mechanistic_backend_runner_integration.py`，3 项通过。
独立 runner 收据和复核见 [`cycle_121/conductance_runner_integration_01/independent_recheck.json`](../research/full_network_rebuild_20261219/cycle_121/conductance_runner_integration_01/independent_recheck.json)。

## 证据边界

该 ABI 只证明数值递送和单位合同。当前仍缺少绝对脑内压力、温升时间序列、个体 3D 声场、三类 LCN 细胞 transfer surface、SCA 亚型和动物级留出数据。因此 direct-LCN、thermal、SCA profile、剂量、疗效和行为闭环仍分别保持 synthetic-only、blocked 或 Stop。

最后的 `emit()` 格式清理只影响编译警告，不改变 ABI 或膜方程。当前 `cc -std=c99 -Wall -Wextra -Werror` 已通过。
