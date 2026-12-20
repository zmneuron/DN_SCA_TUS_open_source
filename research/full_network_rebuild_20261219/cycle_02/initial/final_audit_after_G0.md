# 完整 SCA-LCN-TUS 重构分支审查结论

日期为 2026-12-19。审查对象是隔离分支 `codex/full-network-rebuild-20261219`，不是原仓库。

## 当前工程状态

- 固定 scaffold 为 2,576 个 reduced-network 单元、50 条通路、70,876 条生成边。
- 其中 46,540 条注册核心边与 manifest 的源、靶和边计数逐项一致。
- `H_sham`、`H_TUS`、`D_sham`、`D_TUS` 可以在同一 scaffold 上运行。
- `direct_lcn`、`sensory_auditory`、`off_focus` 和 `sham` 可通过 route override 执行。
- TUS 包络按 PRF 和占空比产生 block-level events，载频仍只作为暴露元数据，未在 0.1 ms 神经积分步长中直接解析 480 kHz 载波。
- 用户实测超声资料只作为频率、横截面场形状和颅骨衰减先验。mV 表没有被转换为 Pa。
- 对上传超声资料做了只读清单审计。工作簿的三个 sheet 是带 mV 标签的声场输出和颅骨衰减表，
  没有压力标定曲线、温升记录或细胞类型 transfer function。可作为频率和场形状工程先验，
  不能作为压力剂量或细胞效应校准。收据见 `ultrasound_parameter_inventory_receipt.json`。
- 已通过模型的可执行 prior loader 重新加载并校验现有超声 receipt。频率、mV 范围和颅骨
  衰减因子均能被程序读取，压力和细胞 transfer function 仍明确缺失。收据见
  `ultrasound_prior_load_receipt.json`。
- 发现并修复了 smoke 诊断绘图脚本与当前收据格式不兼容的问题。现在图脚本可读取对象式
  receipt，运行器也记录每行的 `dt_ms` 和 `exchange_ms`。PNG/SVG 诊断图已按三个时间步重建，
  仍明确标注为工程 smoke 图。
- 对独立审查目录的 26 个 JSON 收据执行了严格解析。发现一份多 seed 机制收据含非标准
  `NaN`，已改为标准 JSON `null` 表示未定义指标。当前所有收据均可被严格 JSON 解析。
- 已生成审查材料的 SHA-256 文件索引 `receipt_index.json`，并明确列出未跟踪的超声原始资料目录。
- 四状态机制交换 `DD`、`UD`、`DU`、`UU` 已实现，当前可输出全网和分群 spike count、发放率、active fraction、ISI-CV、CV2 与长暂停比例的工程分解。
- EPSC/IPSC CSV 导入接口已建立，保留动物、细胞和受体标签，尚未导入真实事件数据。
- 四条超声路线已在同一 scaffold 上完成工程对照收据，当前差异仍不能解释为生物学路线特异性。
- 数值审计发现并修复了短于 exchange block 的 TUS on-window 被整块注入的问题，修正后按时间重叠比例缩放导纳。
- 发现并澄清了 TUS 活跃度字段的量纲。旧 `tus_active_fraction` 实际是有效积分块数，
  可能超过 1。新增 `tus_active_time_fraction` 表示真正的 0--1 时间占比，旧字段保留
  以兼容历史审计。相关 smoke 和数值收据已重跑，旧版本保留为
  `_pre_time_fraction_fix_20261219`。
- 已完成五个计算 seed 的数值敏感性审计，seed 没有被当作动物重复。
- 追加五个计算 seed 的路线敏感性审计。`direct_lcn` 的总 spike 差值在五个 seed
  中均为正，但 `sensory_auditory` 和 `off_focus` 的差值出现零、正、负混合，
  因而总 spike 不能作为路线可辨识证据。收据见
  `tus_route_controls_multiseed_audit.json`。
- 追加五个计算 seed 的四状态机制交换审计。输入贡献在一个 seed 为零，
  交互项跨 seed 改变符号，说明当前分解对数值种子敏感，不能给出稳定的机制
  归因。收据见 `mechanism_exchange_multiseed_receipt.json`。
- 检查了机制指标的可估计性。20 ms smoke 窗口下四个状态的总 ISI-CV 均为
  未定义，延长到 100 ms 后才出现有限数值。收据见
  `mechanism_metric_estimability_receipt.json`。正式 CV 分析必须由真实记录的
  放电持续时间和预注册窗口约束。
- 对超声输入执行了零增益和极端合成压力/增益故障注入。零增益与 sham 的
  spike count 完全一致，所有极端工程测试保持有限终端剂量和 canonical scaffold。
  这只能说明数值管线没有立即崩溃，不能支持任何剂量或疗效结论。收据见
  `numerical_fault_injection_receipt.json`。
- 对 EPSC/IPSC 与身体轨迹接口执行了多动物分割对抗测试。每只合成动物只进入
  一个 split，且所有动物均被保留。该测试只验证分割合同，不代表真实数据验证。
  收据见 `animal_split_adversarial_receipt.json`。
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

- 定向测试：39 passed。
- 当前重构定向测试集为 39 passed。`PYTHONPATH=.:src pytest -q tests/unit/test_full_network*.py`
  另外收集到 3 个历史 timing 测试，但因隔离分支缺少旧 scaffold 和旧 result 资产而无法运行。
  历史测试未被修改，缺失被保留为不可用证据门槛。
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

## 新增工程风险

路线多 seed 审计显示，除 direct 路线外，控制路线的 spike-count 响应不具备
符号稳定性。当前模型无法仅凭总 spike count 区分直接外侧核作用、感觉通路和
靶外暴露。四状态分解的输入和交互项也会随数值 seed 改变，必须在真实 EPSC/IPSC、
分群放电和独立动物留出数据进入后重新评估。

## 尚未执行或无法验证

- 尚未完成与独立数值求解器的逐点交叉验证。当前时间步审计只比较同一 C 后端在不同 `dt` 下的结果。
- 尚未把工作簿的二维坐标恢复为带物理原点和方向的三维声场。现有资料不足以验证外侧核实际暴露。
- 尚未获得真实 EPSC/IPSC、病鼠细胞身份、温升和动物行为记录，因此尚不能执行生物参数拟合或独立预测。

在这些条件满足前，分支的正确状态是 `engineering scaffold; biological validation pending`。

本轮独立重构分支的最新提交由 `receipt_index.json` 记录。原始仓库、历史结果和自动同步配置均未修改，
上传的超声原始文件仍仅保存在未跟踪的 raw 目录中。

## 第二轮 G0 修订，优先于此前可用性说明

项目自带 Python 3.10 环境及旧资产已定位。旧工作树只读，隔离工作树按归档哈希恢复 12 份本地副本。7 月模拟的 4 项测试均可运行，原定方向检验仍未通过。冻结分析以未来 10 ms 选取触发、再计 2–5 ms 响应，独立复算发现 948,813 / 954,502 个触发在响应开始前尚未达到阈值。它只描述条件关联。详见 cycle_02/checks/legacy_timing.json。10 月的重构核心另有独立图来源，二者不能互换。

本轮故障注入显示，旧的计数一致收据不能证明方程、符号、延迟、具体连接和配对初始背景正确。锁定反例见 cycle_02/logs，逐项处理并保留旧收据。
