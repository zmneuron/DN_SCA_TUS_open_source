# Native multi-channel EPSC/IPSC waveform ABI 设计草案

本文记录当前后端的原生多通道 EPSC/IPSC ABI。该 ABI 已实现为独立的工程递送入口，当前能力报告为 `native_multi_channel_waveform=true`。它只表示逐 GID 电流数组能够经过状态改变前校验后进入膜更新，不表示共同时间轴真实突触数据、通路来源或疾病机制已经验证。

## 目标

允许同一 common-clock 记录中的多个目标细胞分别接收自己的 EPSC 和 IPSC waveform，同时保留逐细胞身份、源哈希、数组哈希和 refractory audit。禁止把一个单细胞波形复制给多个 GID。

## 最小接口

当前 C 接口采用独立入口，避免改变现有单通道 `neural_advance` ABI：

```c
int neural_advance_multi(
    Net *ctx,
    int nsteps,
    int mode,
    double engagement,
    const double *dc,
    int n_channels,
    const int *gids,
    const double *epsc_inward_pA,
    const double *ipsc_inward_pA,
    double *stats,
    double *channel_charge,
    uint8_t *channel_refractory
);
```

数组约定如下：

- `gids` 长度为 `n_channels`，必须唯一、递增、属于可接收 current 的细胞。
- `epsc_inward_pA` 与 `ipsc_inward_pA` 采用 C contiguous `(n_channels, nsteps)`、float64、pA、每通道独立。
- 电流只在 membrane update 时作为 `I_EPSC + I_IPSC` 进入，不能转换为电导后再声称是突触电导。
- `channel_charge` 输出每个通道的 signed/absolute/refractory-excluded pA·ms，不能只返回群体和。
- `channel_refractory` 输出 `(n_channels, nsteps)`，用于逐通道 delivery audit。
- 入口必须在任意状态改变前检查时间步、GID、数组形状、有限性和审计缓冲区。

## Python 适配要求

`MultiChannelSynapticPlan` 是输入合同。后端适配器只有在 capability report 明确包含 `native_multi_channel_waveform=true` 时，才可将计划转为 C buffers。当前 runner 使用 `expand_multichannel_synaptic_plan` 将 local ID 解析为注册 GID，再调用 `NeuralCircuit.advance_multi_synaptic`。适配器必须核对：

1. 所有 channel 的 animal、recording、condition、split、start、duration、dt 和 evidence label 一致。
2. 每个 `local_id` 映射到唯一 GID，并与 verified cell table 一致。
3. 当前 runner 的 network clock 和 packet clock 完全相同。
4. 每通道 waveform 的源哈希、数组哈希和创建哈希在提交前后相同。
5. native 结果能逐通道重建，且不会调用 legacy signed-current fallback。

## 必须先通过的测试

- 两个不同 GID 使用不同 waveform 时，逐通道收到的数组与声明完全相同。
- 交换两个 GID 的 waveform 后，两个输出通道相应交换，群体和保持不变。
- 重复 GID、非递增 GID、越界 GID、缺少一条 EPSC/IPSC、不同 dt、不同 recording 或截断窗口均在状态改变前拒绝。
- 零 waveform 与没有 waveform 的旧单通道路径逐事件一致。
- Euler 和 exponential-midpoint 在相同 packet 下的数值差异有独立收据。
- native 失败时不会生成任何网络 output，也不会回退到 legacy 单通道 pA 路径。

当前实现新增 `neural_advance_multi`、`neural_check_multi_interval` 和 `neural_clear_multi`。Python wrapper 返回逐通道 refractory raster 和四列电荷矩阵，runner receipt 记录目标 GID、EPSC/IPSC 数组哈希、native call chain 和独立事件复核。该入口仍标记为 `engineering_only`，不能把 synthetic 或未来 animal packet 写成已验证的突触生理。

runner 还拒绝 multi-channel replay 与 active TUS exposure 共存，即使 generic TUS gain 为零。duration 和 `dt` 通过 picosecond clock 计算，避免二进制浮点取模造成常规窗口误拒绝。TUS conductance C 入口和 multi-channel current C 入口互相 fail-closed，不能在同一 native context 中叠加。

## 生物学准入边界

ABI 完成只代表递送能力，不等于共同时间轴的真实 EPSC/IPSC 已获得，也不识别 MF/CF、PC/local 或 NO 来源。真实数据准入仍需要逐动物身份、细胞身份、夹钳质量、共同记录时钟和动物级独立留出。没有这些资料时，grouped DD/UD/DU/UU 仍不能用于 SCA 机制归因。

对于 `evidence_label=animal` 的 packet，展开阶段还必须核对 identity sidecar 的 postsynaptic label。当前 canonical mapping 是 `Lat_E_L→DN_E`、`Lat_I_local_L→DN_I_local`、`Lat_I_NO_L→DN_I_NO`。这一门只防止跨细胞类型投递，不能证明突触前来源或 SCA 病理机制。

## cycle-125 接入状态

该 ABI 已不止是 runner delivery packet。`NetworkState.multi_synaptic_plan`、`mechanism._run_state` 和 `exchange_origin.compare` 现在能在 DD、UD、DU、UU 四状态中传递并核对同一输入轴。比较时使用 plan 元数据、逐通道 EPSC/IPSC 数组哈希和 resolved GID，排除随内在膜状态变化的 refractory/charge 读数。native C entry 还接收端口 stats 指针，确保 `record_inputs=True` 的 source audit 不会因多通道调用而丢失常规图源统计。

该接入的收据位于 `research/full_network_rebuild_20261219/cycle_125/multichannel_exchange_01/`。它只证明工程输入轴和数值递送的一致性。没有真实共同时间轴 EPSC/IPSC、细胞身份、动物级留出或路径特异来源标注时，不能把 `delta_input` 解释为突触机制贡献。
