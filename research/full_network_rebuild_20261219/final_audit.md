# 完整 SCA-LCN-TUS 重构分支审查结论

日期为 2026-12-19。审查对象是隔离分支 `codex/full-network-rebuild-20261219`，不是原仓库。

## 当前工程状态

- 固定 scaffold 为 2,576 个 reduced-network 单元、50 条通路、70,876 条生成边。
- 其中 46,540 条注册核心边与 manifest 的源、靶和边计数逐项一致。
- `H_sham`、`H_TUS`、`D_sham`、`D_TUS` 可以在同一 scaffold 上运行。
- `direct_lcn`、`sensory_auditory`、`off_focus` 和 `sham` 可通过 route override 执行。
- TUS 包络按 PRF 和占空比产生 block-level events，载频仍只作为暴露元数据，未在 0.1 ms 神经积分步长中直接解析 480 kHz 载波。
- 用户实测超声资料只作为频率、横截面场形状和颅骨衰减先验。mV 表没有被转换为 Pa。
- 四状态机制交换 `DD`、`UD`、`DU`、`UU` 已实现，当前可输出全网和分群 spike count、发放率、active fraction、ISI-CV、CV2 与长暂停比例的工程分解。
- EPSC/IPSC CSV 导入接口已建立，保留动物、细胞和受体标签，尚未导入真实事件数据。
- 四条超声路线已在同一 scaffold 上完成工程对照收据，当前差异仍不能解释为生物学路线特异性。
- 数值审计发现并修复了短于 exchange block 的 TUS on-window 被整块注入的问题，修正后按时间重叠比例缩放导纳。
- 已完成五个计算 seed 的数值敏感性审计，seed 没有被当作动物重复。
- 已建立动物级身体轨迹导入合同，但尚未实现神经输出驱动的身体动力学。

## 明确不能宣称的内容

1. 默认 `SCA_unspecified` 没有疾病参数，D 条件被标为 `unparameterized_neutral`。当前 D 与 H 的工程 spike count 可以相同，这不是 SCA 表型验证。
2. TUS 增益、压力和细胞 transfer function 没有动物或压力标定支持，不能解释为治疗剂量或治疗效果。
3. runner 的行为字段是行为数据接口。没有外部 `input_provider` 和行为事件时，`incomplete=true`、`valid_steps=0`。当前没有可由神经输出驱动的肌肉、身体、接触和运动学求解。
4. 单一计算 seed 和工程分群终点不能完成动物层级或机制因果验证。

## 模块建议

| 模块 | 建议 | 理由 |
|---|---|---|
| 固定网络 scaffold | 保留 | 结构、边计数和数值 smoke 已有可复核收据 |
| 小脑皮层显式群 | 保留并校准 | 目前是 reduced engineering counts |
| SCA 疾病模块 | 修改 | 需要确定亚型、年龄、病程和真实电生理约束 |
| 超声 transfer function | 修改 | 需要压力标定、温升、靶内/靶外暴露和细胞响应数据 |
| 四状态机制交换 | 保留并扩展 | 需要分群终点、多 seed 和独立动物留出 |
| 行为模块 | 重建 | 目前只有输入和结果接口，没有身体动力学 |
| 旧 BSB/NEST 模型 | 保留为回归参考 | 不作为新模型的生物验证 |

## 验收记录

- 定向测试：38 passed。
- 20 ms smoke receipts：见 `smoke_receipts.json`。
- 四状态交换：见 `mechanism_exchange_receipt.json`。
- 假设性疾病 profile：见 `hypothesis_profile_receipts.json`，仅用于验证接口，不是 SCA 数据。
- 数值步长比较：见 `smoke_receipts.json` 和 `smoke_diagnostics.svg`。
- 完整仓库测试仍受 Python 3.9 与历史模块依赖限制，不能标为全仓通过。

## 恢复生物学验证所需的最小条件

1. 明确 SCA 亚型和年龄匹配的动物电生理数据。
2. 以动物为统计单位的健康、SCA、SCA+TUS 记录和细胞身份确认。
3. 压力标定、温升记录、声场配准以及 direct/sensory/off-focus/sham 对照。
4. 同一只动物的神经读出与平衡木等行为数据。
5. 冻结模型后按动物划分的独立留出集。

在这些条件满足前，分支的正确状态是 `engineering scaffold; biological validation pending`。
