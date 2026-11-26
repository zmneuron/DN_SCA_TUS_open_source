# Model Card

## 模型对象

模型表示 Purkinje cell、DN excitatory projection proxy、DN inhibitory proxy、inferior olive 与 mossy-fiber input 构成的 reduced PC-DN-IO 网络。NEST 使用 enhanced-EGLIF point neurons；SWC 只参与空间放置、标签与连接约束，不参与多区室 cable/HH 求解。

## 群体和连接

主线参考群体为 PC 360、DN_E 225、IO 112；DN_I 数量随 condition-specific scaffold 变化。连接使用 `FixedIndegree`、`AllToAll` 和 `VoxelIntersection`，主要包括 PC→DN_E、PC→DN_I、DN_I→DN_E、DN_I→IO、IO→PC/DN 和 mossy-fiber→PC/DN。

权重由 NEST 连接模型解释，延迟单位为 ms，外加电流单位为 pA。每次运行的 seed、resolved config、软件版本和输入/输出 hash 均写入 run 目录。

## TUS 层级

主线 TUS 是 pressure/PRF/duty 到 `I_stim` 的单细胞标定 surrogate。网络不直接求解颅骨声传播、sonophore cavitation 或真实 DN mechanosensitive-channel dynamics。

历史 `mainline.sca_tus_overlay` 同时含 PC-targeted surrogate current 和网络校准项，因此不能作为纯 TUS 因果效应。DN27–DN30 是 construction proxy；DN31–DN59 是 fail-closed 真实机制准入链。

## 证据标签

- `validated`：软件与当前模型层级验证通过，不等于临床疗效确认。
- `candidate`：通过部分重复或构建门，未替换 canonical。
- `proxy`：仅支持机制假说生成。
- `blocked`：缺真实输入或上游门未通过，不得生成机制 accepted 结论。

