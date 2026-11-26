# DN51：真实输入数据包 ingest dryrun

Generated UTC: `2026-06-14T18:37:04Z`

## 1. 结论

DN51 验证 DN50 的 7 类模板能否被现有 gate 链消费。当前：

- empty_block_count: `0`
- real_block_pass_count: `0/7`
- software_block_pass_count: `7/7`
- all_real_dryrun_gates_pass: `False`
- all_software_path_gates_pass: `True`
- ready_for_real_biophysical_network_rerun: `False`
- mechanism-calibrated accepted count: `0`

因此，DN51 只证明数据包接口是否能接入，不产生真实机制结论。

## 2. Block dryrun

| block | rows | consumer | real pass | software pass | synthetic detected | rejection |
| --- | ---: | --- | --- | --- | --- | --- |
| acoustic_dose | 1 | DN45/DN46 | False | True | True | missing_real_acoustic_source |
| safety | 1 | DN45/DN46 | False | True | True | missing_real_safety_source |
| mechanosensitive_channel | 6 | DN47 | False | True | True | pass |
| cell_type_response | 36 | DN42/DN48 | False | True | True | missing_real_or_validated_provenance;missing_real_or_validated_provenance;missing_real_or_validated_provenance |
| subtype_ratio | 3 | DN43 | False | True | True | missing_real_provenance;invalid_validation_status;missing_real_provenance;invalid_validation_status;missing_real_provenance;invalid_validation_status |
| pc_dn_io_loop | 4 | DN43 | False | True | True | missing_real_provenance;missing_real_provenance;missing_real_provenance |
| confound_healthy_cost | 1 | DN40/DN49 | False | True | True | missing_real_or_validated_provenance |

## 3. Gate dryrun

| gate | blocks | real pass | software pass | rejection |
| --- | --- | --- | --- | --- |
| acoustic_safety_context | acoustic_dose;safety | False | True | acoustic_dose:missing_real_acoustic_source;safety:missing_real_safety_source |
| mechanosensitive_channel_current | mechanosensitive_channel | False | True | pass |
| cell_type_response_bridge | cell_type_response;mechanosensitive_channel | False | True | cell_type_response:missing_real_or_validated_provenance;missing_real_or_validated_provenance;missing_real_or_validated_provenance |
| subtype_loop_evidence | subtype_ratio;pc_dn_io_loop | False | True | subtype_ratio:missing_real_provenance;invalid_validation_status;missing_real_provenance;invalid_validation_status;missing_real_provenance;invalid_validation_status;pc_dn_io_loop:missing_real_provenance;missing_real_provenance;missing_real_provenance |
| confound_and_healthy_cost_controls | confound_healthy_cost | False | True | confound_healthy_cost:missing_real_or_validated_provenance |

## 4. 边界

空模板必须 blocked；synthetic rows 只能作为 software-path dryrun；即使 software-path 全部通过，也不能写成真实机制 pass。
