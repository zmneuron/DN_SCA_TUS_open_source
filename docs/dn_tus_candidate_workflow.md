# 深部齿状核双向超声候选工作流

## 0. 预注册与真实数据导入

当前冻结起点位于 `research/dn_tus_preregistration_20260724/`，实验交付
模板位于 `research/dn_tus_experiment_handoff_20260724/`。任何正式数据先
按 `models/schemas/dn_tus_evidence_pack_v2.schema.json` 导入；缺少原始
trace、hash、细胞身份、动物级 split 或对应控制条件时立即拒绝。

整合包包含七个 `dn54_blocks` 时，导入器会生成 `dn54_data_pack`，可直接
传给：

```bash
dnsca extension run dn54 \
  --input research/imported/<pack_id>/dn54_data_pack \
  --output-dir runs/dn54
```

导入成功只代表合同与来源合规，不代表机制或 candidate 通过。

截至 2026-07-16，工程接口已经建立，Ratlas-LH MRI–microCT 融合头模已获取，官方 k-Wave Python/CPU 后端已在 ARM64 运行，并完成真实解剖二维颅骨传播与三档网格研究。正式 candidate 仍被两项独立证据门阻断：缺少许可证、DN/PC 掩膜配准与三维收敛均合格的正式 3D 声场，以及缺少 DN_E、DN_I_local、DN_I_NO 三类细胞的直接超声响应数据。因此 `mainline.normal_v2_dn_tus_candidate` 未加入 registry。

最终状态总图和中文报告位于 `outputs/dn_tus_final_results_20260716/`。二维结果只证明真实解剖 k-Wave 链路可运行，不替代正式 3D DN 压力图。

## 1. 声场

参数化 phantom 只用于接口测试：

```bash
dnsca acoustic build \
  --anatomy-config models/acoustic/parameterized_phantom.yaml \
  --transducer-config models/acoustic/rodent_dn_transducer.yaml \
  --output outputs/dn_tus_proxy_field.h5
```

正式声场必须把 `models/acoustic/rodent_dn_anatomy.yaml` 和 `models/acoustic/rodent_dn_transducer.yaml` 补充为已验证配置，并引用真实 k-Wave 输出。analytic proxy 不得用于candidate或安全声明。

```bash
dnsca acoustic validate \
  --field assets/acoustic/dn_target_field.h5 \
  --scaffold assets/scaffolds/dentate_nucleus_normal_v2.hdf5
```

## 2. 三类DN响应

当前三张CSV是空数据模板，不是响应数据。blocked benchmark可用于检查证据边界：

```bash
dnsca benchmark dn-tus \
  --protocol bidirectional \
  --protocol-asset assets/protocols/dn_tus/enhancement_protocol.json \
  --response-dir assets/calibration/dn_tus \
  --output-dir outputs/dn_tus_blocked_benchmark
```

命令返回非零状态并生成机器可读blocked报告是预期行为。只有每类数据满足直接实验、完整声学参数、至少两个独立方向一致参数点和合法凸包要求后，才允许拟合正式adapter。

## 3. 网络接入

正式协议通过后，runner从协议文件解析并hash锁定：

- 外部HDF5声场。
- 三类响应面。
- 三类独立I_stim现象学adapter。
- pre/during/post窗口及增强或抑制方向。

运行时禁止直接覆盖 `I_stim`、`current_override` 或 `cell_type_gain`。PC只采样离焦压力，不注入直接DN-TUS电流。

## 4. 晋级审计

```bash
python scripts/evaluate_dn_tus_candidate_readiness.py \
  --output research/dn_tus_candidate_readiness_20260716.json
```

只有真实声场、三类直接响应、两个正式协议、三个正式adapter和真实网络n=1门全部通过后，脚本才允许创建registry条目。在此之前不得手工加入 `mainline.normal_v2_dn_tus_candidate`。
