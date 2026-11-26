# 正式证据阻塞报告

**审计日期：2026-07-17**

## 判定

`mainline.normal_v2_dn_tus_candidate` 仍应保持阻塞。当前资料能够支持深部小脑核回路、通用超声机械敏感机制、听觉混杂和竞争性抑制假设，但不能建立三类齿状核细胞的正式超声响应面。

## 数量审计

- 去重文献：99 条。
- 原始实验、观察、建模或方法研究：53 条。
- 2024–2026 年研究：14 条。
- 所有未核实字段在 CSV 中留空，并记录于 `missing_fields` 或 `verification_status`。

## 硬阻塞项

1. `dn_excitatory_glutamatergic`：符合“细胞身份＋完整声学参数＋局部电生理＋pre/during/post”的直接参数点为 **0**。
2. `dn_inhibitory_local`：符合上述条件的直接参数点为 **0**。
3. `dn_inhibitory_nucleo_olivary`：符合上述条件的直接参数点为 **0**。
4. 尚无可核查开放数据同时提供三类 DN 亚型的压力、载频、PRF、占空比、刺激时程和亚型分辨电生理。
5. 现有单细胞/单核分类研究只能提供细胞身份或表达候选，不能转化为超声电导增益。
6. 跨脑区 TRPC、Piezo、钾电导、胶质细胞和环境 GABA 证据只能作为 Tier C 机制先验。
7. 当前 Ratlas-LH 研究输入的文件级许可和正式配准/声场门尚未全部解除，不能充当正式解剖证据。

## 允许用途

- `research.normal_v2_dn_tus_mechanistic` 可使用这些资料建立 `hypothesis_only` 竞争机制。
- 听觉/感觉分支必须作为显式混杂对照。
- 三类 DN 必须使用独立参数资产，但在获得 Tier A 数据前参数状态只能是 `hypothesis_only`。
- 正式模式必须拒绝任意等效电流、共享 gain、跨实验凸包外推和缺失 hash 的资产。

## 解除阻塞所需最小数据

每类 DN 至少需要两个独立、方向一致的参数点，其中至少一项为亚型识别电生理；每个参数点必须同时包含压力或可换算强度、载频、PRF、占空比、脉冲宽度、train 时长，以及 pre/during/post 的放电、锁相、适应、反跳和恢复信息。局部抑制、AHP、慢性 GABA 与听觉通路还需要相应的因果消融或药理控制。

## 可重复生成

```bash
python3 scripts/research/dn_tus_literature_audit.py --output-dir research/dn_tus_real_evidence_20260717
python3 scripts/research/dn_tus_literature_audit.py --output-dir research/dn_tus_real_evidence_20260717 --audit-only
```
