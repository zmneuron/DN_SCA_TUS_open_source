# 平衡木外部试次接入

本目录提供空白字段。所有采集尺寸、时间、试次数和识别阈值待独立先导研究确定。不要从合成例取默认值。试次文件须留在保管端。未接入动物数据，当前不生成运动。

## 谁看什么

| 文件 | 使用人 | 内容 |
|---|---|---|
| [animals.csv](animals.csv) 与 [beam_schedule.csv](beam_schedule.csv) | 保管方 | 全体动物、窝、批次、分组、分区及每一预排试次 |
| [beam.policy.template.json](beam.policy.template.json) | 方案负责人、保管方 | 试次数、几何、终止规则、同步、标定与标注手册摘要 |
| [beam.crosswalk.template.json](beam.crosswalk.template.json) | 独立保管方 | 计划、原件、脱敏片段、片段时钟原点与失败凭据的映射 |
| [beam.observer.template.json](beam.observer.template.json) | 盲标人员 | 随机片段码、脱敏片段指纹及局部时钟下的记录 |
| [beam.trial.template.json](beam.trial.template.json) | 保管方 | 合并后结构，含组别与身份，不给标注者 |
| [samples.csv](samples.csv) | 保管方 | 逐试次原件与合并文档摘要，和其他模态共用登记 |

模板中数组的空对象用于展示结构。填写时按实际记录替换。无该类记录就填空数组。不得复制空对象当成一次观察。保管端文件、完整名单、计划和交叉表也不能给前瞻预测端。真实 D_TUS 和所有留出结局不能在开发入口打开。如果选中分区包含受保护对象，整个分区暂停。不得删除个别对象以绕开。将实际待确认资料置于独立保管环境，当前外部行为开发入口没有开放最终揭盲。

## 冻结与保管

1. 在观察结局前完整登记动物及计划。全窝同一分区，不同别名映射同一只鼠。每只动物每阶段从 1 连续编号，phase 取 pre 或 post。sample_id 全局唯一，unit_id 在同一动物内跨阶段也不能复用。独立采集试次是登记单位，分析单位为鼠。多视角或重复标注不可登记为独立试次。
2. 冻结 pre_trials、post_trials。length_cm、width_cm、height_cm 记录实际梁几何。计时距离为 finish_line_cm 减 start_line_cm。refusal_s 从释放起算，timeout_s 从过起线起算。nominal_fps 是设备标称帧率，max_gap_s 决定最大可用相邻间隔。max_sync_error_s 限制共享时钟后的相对误差。calibration_sha256 和 annotation_manual_sha256 分别绑定坐标标定及操作手册。手册另行规定落步定义、足别、暂停和拖行判据、重试及救援规则，留存版本。
3. 保管人核验原始视频、时间戳、独立试次和假干预或干预时钟。登记完整 crosswalk，按计划逐条填 sample_id、original_sha256、identity_status。已观察试次须 confirmed。对每个独立脱敏片段生成随机 128 位小写十六进制 clip_code，例如在受控环境调用 secrets.token_hex(16)。核对片段内容后登记 clip_sha256。清除原文件名、叠字、元数据、实验时刻、分组和排序线索。必要时由另一人复核去身份和标尺。不要减裁掉试次失败或拒走的部分。
4. clip_origin_s 是片段局部 0 秒对应的主时钟，所有本地记录加它得到绝对秒。每只动物的 clock_id、intervention_start_s 和 intervention_stop_s 相同。sync_error_s 为本条测量的相对误差上界。变速、掉帧、时钟漂移不能简单靠常数平移修正。先独立核验。无法对齐的记录隔离。未采与技术失败对应 absent 为 not_collected 或 technical_failure，注明 status_reason，用原始失败凭据的摘要，所有片段、时钟和干预信息填 null，不派发空片段。其他试次 absent 与交叉表 status_reason 均为 null。
5. 冻结交叉表原始字节和独立摘要。按打乱的顺序提供盲标员所需片段、匿名码、片段摘要、标尺和手册。每份标注文件名为随机码加 .json，observer_id 为盲标人员代号。人工独立复标用于检验落步匹配、滑脱一致性和时差，在实验前冻结匹配容差和验收范围。当前程序只合并一套经裁决的主标注，原始双份标注和裁决理由单独保存。blinded 仅声明，输出 blinding_verified 保持 false。

## 标注和指标

- 所有时间用秒，长度用 cm。局部记录 release_s 为释放，start_s 为通过起线，可缺失，end_s 为观察终止。completed 须通过终线，progress_cm 等于计时距离。fall、timeout、incomplete、other_failure 保留已观察的候选步和可选进度，不能填完赛时间或速度。提前终止的后两种须注明原因。未起步持续达到拒走阈值标 refused，拒走无计时段进度、步和区间。已起步且恰达超时边界，明确完成或跌落优先，其他标 timeout。保留观察终止原因和所有分配位置。
- steps 的 step_id 从 1 连续，按 attempt_s 排序。limb 为 LF、RF、LH 或 RH。secure 为取得并维持支撑，slip 为支撑后滑脱，contact_s 与 off_s 分别为接触和离开，末次未脱离可截尾。滑脱时刻须严格在支撑建立后、离地或观察终止前。slip_times_s 保留同一步的所有不同时刻。miss 为踩空，unjudgeable 为不可判，两者无支撑或滑脱事件，后者注明 missing_reason。同足接续的先后必须能分辨。
- intervals 的 pause 不指定足别，drag 指定 limb。填写 start_s 和 stop_s。同足拖行不重叠，跨足并行分别报告肢体总时长和时长并集。帧 frame 为原始整数序号，time_s 来自设备，position_cm 与 velocity_cm_s 为标定轴向位置和有符号速度。可见时 contact 为整数 0 或 1，专指该足与梁支撑面的瞬时接触。遮挡时三个量均为空并写明原因。
- 相邻、连续、双端可见且间隔不超过上限的帧，按左端状态积分，按有效时长加权。单帧或无有效间隔不估接触占比。总覆盖按释放到终止计算。对明确稳定支撑和首次滑脱前的可比帧，距两边严格超过同步误差时应有接触。踩空尝试误差带内的同足接触也需隔离。冲突不会自动改判。comparable_frame_pairs 为 0 只表示没有可比证据。
- 每鼠每阶段先合并后足可判步。受影响步为踩空或支撑后滑脱，每步最多一次。前足、不可判步不进分母。全遮挡时保留可判步数 0，受影响数和比例为空。仅对已登记候选后足步计算全遮挡算未滑或全滑的上下界。未采试次不推定步数。完成和拒走用有观察试次作分母，跌落用已起步试次作分母。过梁时间包含停顿，净速率为计时距离除以该时间。
- 各指标先算同鼠 post 减 pre，再等鼠汇总。全体可测、配对子集、遮挡界支持集合和缺失原因分别列出。组差只描述，不能由此推断干预作用。记录训练顺序、疲劳、肌力、动机、疾病严重程度及窝和批次，检查缺失不平衡。未实现行为闭环。

## 受控环境的调用顺序

下列为分角色片段。路径、分区、来源和独立保存的摘要由保管程序提供。应在真实数据接入前用脱敏的先导副本演练。所有签发材料须在独立只读存储保管，不能用待验文件自身生成所谓独立摘要。

```python
from dn_sca_tus.full_network import beam, beam_intake, measurements
from dn_sca_tus.full_network.file_access import SourceHandoff, handoff_bytes

# 计划阶段，empty_samples_csv 为只含样本表头的文件。
cohort = measurements.load_registry(animals_csv, empty_samples_csv, evidence_label=origin).cohort
policy = beam_intake.read_policy(policy_path)
slots = beam.read_schedule(schedule_csv)
plan_digest = beam.freeze_beam_plan(plan_path, cohort, policy, slots, split=split, action=action)

# 采集端，form_files 以随机片段码为键，form_digests 由退回记录独立核实。
inventory = beam_intake.return_inventory(form_files, form_digests)
with returns_path.open("xb") as stream:
    stream.write(inventory)

# 保管端，所有 *_expected 为另存的预期摘要。
plan = beam_intake.read_plan(plan_path, plan_expected)
bundle = beam_intake.assemble_forms(
    cohort, plan=plan, plan_sha256=plan_expected,
    crosswalk=SourceHandoff(crosswalk_path.read_bytes(), crosswalk_expected),
    form_files=form_files, returns=SourceHandoff(returns_path.read_bytes(), returns_expected))
registry = cohort.register((*other_samples, *bundle.samples))
for sid, payload in bundle.documents.items():
    with assigned_paths[sid].open("xb") as stream:
        stream.write(payload)
```

将 bundle.audit、所有样本登记、文档和两份交接依据保存到受控位置。assigned_paths 由保管人分配，不拼接未经核实的文件名。后续在锁定快照签发 `handoff_bytes(registry, beam_files=assigned_paths)`，另存摘要。保管方调用 `beam.evaluate_beam(registry, plan=plan, plan_sha256=plan_expected, files=assigned_paths, handoff=SourceHandoff(inventory_bytes, inventory_expected))`。只有完整计分同时审查跨试次时间顺序。交叉表重建仅确认提交的字节和映射，不能核实视频独立性、漏标、实际标记身份或组别隔离。签发人、评分人、预测人应有独立的权限。

pilot、train、calibration、internal_validation 分别对应 pilot、fit 或 preprocess、calibrate、select。synthetic_audit 仅限明确登记的合成非留出分区。实测来源只接受 animal 或 public-neighbor。完整的合成复算入口为 `python scripts/research/audit_network_observer.py --output 新的空路径`。第一次运行需在独立工作树根目录配置 `PYTHONPATH=.:src`，输出目录本身应尚未创建。
