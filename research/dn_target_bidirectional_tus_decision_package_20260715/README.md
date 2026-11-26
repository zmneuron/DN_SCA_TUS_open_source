# 深部齿状核靶向与超声双向调控决策包

本目录完成正常啮齿动物齿状核/外侧小脑核直接超声靶向的资料审查、开源代码筛选、最小复现和模型接口设计。本阶段未修改正常 V2、SCA、现有 TUS 参数或 registry。

## 主要结论

1. 深部小脑核是合理的候选直接靶点，但现有原始研究主要集中于外侧小脑核、深部小脑核或fastigial nucleus；正常齿状核三类细胞的超声传递函数仍不存在。
2. 双向调控具有参数依赖和细胞类型选择性证据，不能简化为“低占空比抑制、高占空比兴奋”，也不能把 PC lookup 电流改符号后复制给 DN。
3. DN_E、DN_I_local、DN_I_NO 必须共享同一物理声场，但使用独立、证据分级的响应面。
4. 现有 registry 椭球场在 V2 scaffold 坐标中使三类 DN 和 PC 全部处于高暴露区，不能证明深部 DN 选择性。
5. 几何筛选代理显示，只有把轴向 FWHM 压缩到 100 scaffold units 才能使约90%的DN细胞超过0.1 Pmax且PC为0%；该焦域没有经过真实颅骨全波验证，只能作为接口测试。
6. 下一候选模型必须以外部压力图为主、解析椭球为明确标记的回退，并加入 sham、偏离DN焦点、听觉和热效应控制。

## 交付清单

- `literature_inventory.csv`：50篇论文，其中41篇标记为原始实验。
- `bidirectional_mechanism_matrix.csv`：十类候选机制、证据和模型决策。
- `opensource_tus_model_inventory.csv`：10个官方仓库及精确commit、许可证和运行状态。
- `deep_dn_target_evidence.md`：深部靶向证据和直接结论。
- `acoustic_field_interface_spec.md`：外部压力图接口和fail-closed规则。
- `dn_cell_response_surface_spec.md`：三类DN独立响应面协议。
- `dn_tus_candidate_model_plan.md`：未来候选模型的实施顺序和晋级门。
- `evidence_gap_matrix.csv`：当前项目与候选模型之间的缺口。
- `reproduction/`：四条复现记录、Python脚本、source data和图件。

## 状态

当前结论是“支持建立深部DN靶向候选分支”，不是“已有参数足以运行可信DN超声模型”。在获得DN细胞响应数据和全波声场之前，`mainline.normal_v2_dn_tus_candidate`不得进入registry。
