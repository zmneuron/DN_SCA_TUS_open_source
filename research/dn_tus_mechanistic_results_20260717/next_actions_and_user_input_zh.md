# 深部齿状核双向超声模型：下一步与人工输入边界

日期：2026-07-17

## 当前无需用户操作

软件侧已经完成以下工作：

- normal V2 参数、细胞数量、连接和 canonical 指针保持冻结。
- mechanistic DN-TUS 已接入真实 HDF5 placement 坐标。
- DN_E、DN_I_local、DN_I_NO 和 PC 从同一个三维场逐细胞采样压力。
- DN 三类细胞按局部压力分箱，并生成各自独立的机械电导波形。
- formal 模式在 `PC P95 / DN P50 > 0.25` 时立即拒绝运行。
- 研究级双向效应、配对 n=10 和机制消融已经完成。
- 全部软件测试通过：199 passed。

## 当前正式阻塞结果

当前 hypothesis 场对实际 scaffold 的采样结果为：

- DN pressure P50：234.245 kPa。
- PC pressure P95：260.461 kPa。
- `PC P95 / DN P50 = 1.112`，正式阈值为 `≤0.25`。
- 当前场为 `hypothesis_only` deterministic fixture，不是真实影像 k-Wave 场。

因此当前场不能用于正式 DN-focus、off-focus 或 candidate 晋级。

三类 DN 的 Tier-A 亚型直接超声数据仍均为 0：

- DN_E：0。
- DN_I_local：0。
- DN_I_NO：0。

研究级网络中 sensory-only DN_E 效应为 +6.724 Hz，direct-only 为 +4.699 Hz，说明感觉混杂目前大于直接效应，不能宣称已排除听觉/感觉通路。

## 唯一需要外部人员完成的内容

代码无法替代以下真实输入。只有正式晋级时才需要提供：

1. 许可证明确的大鼠头部 micro-CT/CT、MRI和DN/PC图谱，或已经配准好的 skull-aware k-Wave 输出。
2. DN_E、DN_I_local、DN_I_NO 三类细胞分别识别的超声前/中/后电生理数据。
3. 与直接刺激配对的 sham、听觉匹配、体感匹配和 off-focus 对照。
4. 至少包含压力、载频、PRF、占空比、脉宽、train 时长、温升和MI的完整剂量记录。
5. 原始 spike/trace、细胞身份方法、动物/细胞ID、数据许可证、DOI或数据地址。

项目已经准备好数据模板：

- `legacy_runtime/paper_results/53_dn_direct_tus_real_data_acquisition_protocol/minimum_viable_real_dataset_manifest.csv`
- `legacy_runtime/paper_results/53_dn_direct_tus_real_data_acquisition_protocol/dn53_acquisition_block_protocol.csv`
- `legacy_runtime/paper_results/58_dn_direct_tus_real_trajectory_pack_contract/real_trajectory_input_template.csv`

## 数据到达后的自动流程

真实数据放入模板后，代码侧将自动执行：

1. DN54 数据包合规检查。
2. DN55 导入和证据门。
3. DN56 真实生物物理网络重跑准备。
4. DN57 轨迹评分。
5. DN58 轨迹合同检查。
6. DN59 runner 输出适配。
7. 重新生成真实 k-Wave DN-focus 与两个 off-focus 场。
8. 重跑 direct-only、sensory-only、combined、sham、off-focus、机制消融和配对 n=10。
9. 仅全部通过后创建 `mainline.normal_v2_dn_tus_candidate`。

## 结论

用户现在不需要安装、运行或修改任何代码。当前剩余问题不是软件操作问题，而是正式三维解剖声场和三类DN亚型直接超声数据缺失。研究模型可以继续用于机制假设，但正式 candidate 必须保持 blocked。
