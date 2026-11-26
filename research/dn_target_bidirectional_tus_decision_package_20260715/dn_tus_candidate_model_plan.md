# `mainline.normal_v2_dn_tus_candidate`模型计划

## 晋级前置条件

该模型暂不进入registry。只有以下资产齐备后才创建candidate：

1. 一张通过坐标、覆盖、PC离焦和安全审计的外部压力图。
2. 三类DN独立响应面，或明确记录某类无直接响应的实验依据。
3. sham、偏离DN焦点和刺激后恢复协议。
4. 至少一个增强和一个抑制参数点通过单细胞方向门。

## 候选数据流

```text
stimulation configuration
→ acoustic-field loader
→ scaffold coordinate transform
→ local pressure/phase sampling for all DN and PC cells
→ DN_E / DN_I_local / DN_I_NO response adapters
→ NEST stimulation waveforms
→ local DN and NO→IO network
→ pre/during/post metrics and mechanism ablations
```

## 推荐公共接口

```bash
dnsca acoustic validate --field field.h5 --scaffold normal_v2.hdf5
dnsca benchmark dn-tus --protocol cell-response --cell-type DN_E|DN_I_local|DN_I_NO
dnsca benchmark dn-tus --protocol bidirectional|confound|network
dnsca run --model mainline.normal_v2_dn_tus_candidate --stimulation-config protocol.yaml --n-runs 10
```

`protocol.yaml`必须引用压力图和响应面hash；CLI不得接受绕过schema的任意电流覆盖。

## 实施顺序

1. 压力图schema、坐标变换和PC离焦审计。
2. DN三类单细胞实验数据录入及离散响应点。
3. PySONIC/MorphoSONIC敏感性分析，不迁移PC参数。
4. NEST适配器拟合和单细胞协议验证。
5. sham、DN焦点、偏离焦点三组网络运行。
6. DN_I_local、NO→IO、DN_E直接响应三项消融。
7. `n=10`方向、区间、silent fraction和恢复门。

## 不允许的捷径

- 把现有PC lookup的等效电流直接施加到DN。
- 为得到双向效果而手工指定正负电流。
- 只修改焦点名称而继续使用覆盖PC和DN的宽场。
- 用SCA或治疗终点选择正常DN响应参数。
- 将thermal、auditory或network overlay效应表述为DN直接机械机制。
