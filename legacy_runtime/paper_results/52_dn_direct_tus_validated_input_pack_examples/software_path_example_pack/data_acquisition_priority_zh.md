# DN50 真实输入数据包采集优先级

Generated UTC: `2026-06-14T18:26:08Z`

## 1. 总结

DN50 不运行网络、不生成 synthetic evidence、不宣称机制通过。它只把 DN49 的 blocked gates 转换成可填写的真实输入数据包模板。

- template_count: `7`
- manifest_block_count: `7`
- intentionally_empty_templates: `7`
- ready_for_real_biophysical_network_rerun: `False`
- mechanism-calibrated accepted count: `0`

当前结论：真实机制缺口已经从“模型怎么调”转为“哪些真实/高保真数据必须进入”。

## 2. 采集优先级

| priority | block | gate | current DN49 status | allowed real sources |
| ---: | --- | --- | --- | --- |
| 1 | acoustic_dose | acoustic_safety_context | blocked | skull_aware_simulation;atlas_skull_aware_simulation;experimentally_measured_field |
| 1 | confound_healthy_cost | confound_and_healthy_cost_controls | blocked | experimental_fit;validated_high_fidelity_model |
| 1 | safety | acoustic_safety_context | blocked | thermal_simulation;experimentally_measured_temperature;validated_safety_model |
| 2 | cell_type_response | cell_type_response_bridge | blocked | experimental_fit;validated_high_fidelity_model |
| 2 | mechanosensitive_channel | mechanosensitive_channel_current | blocked | experimental_fit;validated_high_fidelity_model |
| 3 | pc_dn_io_loop | subtype_loop_evidence | blocked | literature_curated;experimental_tracing;anatomical_dataset;validated_high_fidelity_model |
| 3 | subtype_ratio | subtype_loop_evidence | blocked | literature_curated;experimental_tracing;anatomical_dataset;validated_atlas_model |

优先级解释：

- Priority 1：没有这些数据，任何 pressure-dependent 或 specificity 结论都不能写。
- Priority 2：决定超声如何进入 DN_E/DN_I_local/DN_I_NO 的核心机制层。
- Priority 3：约束网络结构和分型解释，防止 DN_I_local / DN_I_NO 再次混写。

## 3. 文献证据边界

| anchor | layer | supports | does not support |
| --- | --- | --- | --- |
| Yu_2021_NatCommun | cell-type/PRF selectivity | PRF can bias functional responses across excitatory/inhibitory populations. | DN_E/DN_I_local/DN_I_NO parameters or treatment efficacy. |
| Yoo_2022_NatCommun | mechanosensitive Ca/channel amplification | Mechanical Ca influx and ion-channel amplification can support ultrasound excitation mechanisms. | DN-specific TRPC6/Piezo density or fitted pressure-current curves. |
| Matsushita_2024_PNAS_TRPC6 | TRPC6 mechanosensitive candidate | TRPC6 is a plausible mammalian-brain ultrasound neuromodulation channel. | DN-specific cell-type channel calibration. |
| Zhu_2023_Piezo1 | Piezo1 mechanosensitive candidate | Piezo1 supports an ultrasound-sensitive mechanotransduction hypothesis. | DN-specific Piezo1 pressure-to-current parameters. |
| BabelBrain_kWave_OpenLIFU | skull-aware acoustic planning | Acoustic and thermal simulation route for local DN dose. | A completed project-specific skull/DN field map. |
| Braun_2024_auditory_confound | auditory/somatosensory control | Auditory and indirect sensory confounds must be controlled. | DN-specific direct neural mechanism. |
| Kosnoff_2026_NatCommun | human subthreshold specificity | Human tFUS may act as spatially specific subthreshold modulation and needs careful controls. | Therapeutic efficacy or direct activation without controls. |
| DN_DBS_target_anchor | DN intervention plausibility | DN can be a rational network intervention target. | TUS efficacy or ultrasound mechanism. |

## 4. 下一步

下一轮应优先填充真实或 validated high-fidelity rows，然后按顺序重跑 DN45/DN46、DN47、DN42/DN48、DN43、DN49。只有 DN49 变为 pass 后，才允许更新 DN44 并考虑真实机制网络重跑。
