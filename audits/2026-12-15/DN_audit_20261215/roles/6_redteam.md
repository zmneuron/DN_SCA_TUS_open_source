# 角色 6　反方独立审查

**首轮结论**　这套仿真能展示已指定目标、轮面实扰、神经放电和再承重之间的相互作用。现有结果不足以认定健康鼠靠扰动新引发的左外侧核→右运动丘脑（VL）→右前肢运动皮层（CFA）信号纠正首步落杆。最能区分机制的一次换杆，在停止核丘和皮层至颈髓两处新发送后仍然存在。另一方面，另一次实扰在停止核丘投射的后续发送后回踩原杆。两项观察容许同一个解释，既有通路驱动维持某些状态下的动作能力，扰动改变首杆的具体指令可来自其他路径。该解释仍待独立检验。

审查范围为 `healthy_mouse_closed_loop_precise`，以下简称 H。A 指 H 下的 `physiology_v2/adoption_round`，S 指 A 下的 [rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length)。S 的 [冻结版](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/frozen.json) 哈希以 `128c7ed54691` 开头。以下没有合并旧版试次。`nominal_target` 是未通过筛选的候选。[验收记录](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/tables/validation_summary.json) 第 39–87 行及[按实假扰分层的结果](/root/work/DN_audit_20261215/tests/redteam/result/summary.csv)给出原版 12/12 再承重、7/12 命中（5/8 实扰、2/4 假扰）、全程时钟联合 0/6、独立同任务 0 鼠 0 步。开发动作项通过、健康生理总验收未通过，`enter_SCA=false`。

## 一、最强反例能保留什么

**反例一，真正出现实假换杆的试次。** 细化钟 18042，+1.5 mm 时首承 36 号目标，假扰为 35 号。分派后同时撤去外侧核至 VL 和 CFA 至颈髓的新发送，仍是 36／35。实减假的有符号落点差从 +13.795 变为 +14.365 mm，确认时间差从 +141.125 变为 +134.000 ms。[原始配对表](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/positive_pathway/record/matched_sham.csv) 第 35、40 行。这个反例直接推翻“此次换杆必需两处新增发送”的强主张。它保留了扰前形成的状态和在途事件，也未阻断所有小脑输出。因此不能据此排除准备期、其他小脑通路或不同任务的作用。

**反例二，总命中数完全相同，逐试次行为却已改变。** 在共同的四个物理条件中，交换外加左前肢步相供体前后均为 3/4 命中。细化 18042 的实扰由 36 变 35，假扰由 35 变 36，两个相反的变化在总数中抵消。细化 18041 两个条件均保留 36，但实扰确认推迟 211.625 ms，假扰提前 229.500 ms。四对联合保留为 0/4。同样四个物理条件，交换核丘投射的自然尖峰供体后为 4/4。详见 [步相逐次表](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/target_phase/record/trials.csv)、[核丘逐次表](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/paired_projection/record/trials.csv) 和 [复核表](/root/work/DN_audit_20261215/tests/redteam/result/pairs.csv) 第 34–41 行。两种交换涉及的输入通道、波形幅度和受体范围不同，不能把差值折算成两条路径贡献的百分比。

**反例三，相近的毫米误差可以掩盖整段动作变化。** 细化 18041 正位移与假扰均命中 36，分别于分派后 314.750 与 524.125 ms 确认。比较两个各自的确认时刻，掌心世界横坐标相差 +16.775 mm，目标杆轴相差 +16.666 mm，二者相减只剩 +0.109 mm。约一杆间距的两项运动在相对坐标中抵消。[逐项复算](/root/work/DN_audit_20261215/tests/redteam/result/pairs.csv) 第 7 行。该算式比较两个事件时刻，不能解释成同一时刻的主动追踪增益。另在细化 18042 条件回放中，只换肘屈伸和只换前后摆均首承 35，距轮面实际首动分别 106.000 与 218.875 ms，原版 243.375 ms 首承 36。[运动池矩阵](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/nominal_replay/split_record/matrix.csv) 第 2、4、14 行。落在哪根杆不能唯一确定掌心提前下降还是前移不足。

## 二、对最简单解释也作否定检验

将每段扰前历史的假扰首杆、毫米误差和确认间隔原封不动用于该历史的正、负两种实扰，不用扰动方向和扰后活动。它是依赖已知配对假扰的描述性基准，假扰自身包含完整模型计算，无法作为新动物的前向预测器。以起始承重确认（TD0）至下次承重确认（TD1）为时间指标。联合保留要求首杆相同、有符号误差之差绝对值 ≤1 mm、时间差绝对值 ≤10 ms。阈值沿用归档开发对照，尚无动物等效界值。

| 对照与原版逐对比较 | 物理条件 | 原版和对照命中数 | 同首杆 | 误差在限 | 时间在限 | 三项均在限 |
|---|---|---:|---:|---:|---:|---:|
| 复制同历史假扰结果 | ±1.5 mm 实扰 8 对 | 5 与 4 | 7/8 | 6/8 | 2/8 | 2/8 |
| 保留实扰轮面，固定假扰四肢终板输入 | 同上 | 5 与 4 | 7/8 | 5/8 | 4/8 | 3/8 |
| 用名义轮速估计任务进度 | 同上 | 5 与 4 | 7/8 | 6/8 | 3/8 | 3/8 |
| 用名义轮速估计任务进度 | 假扰 4 对 | 2 与 2 | 4/4 | 4/4 | 4/4 | 4/4 |
| 交换核丘自然放电 | +1.5 mm 4 对及假扰 4 对 | 5 与 5 | 8/8 | 8/8 | 8/8 | 8/8 |
| 交换核丘自然放电，仅细化钟 | +1.5 mm 2 对及假扰 2 对 | 3 与 3 | 4/4 | 4/4 | 4/4 | 4/4 |
| 交换左前肢外加步相，仅细化钟 | 同上 | 3 与 3 | 2/4 | 2/4 | 0/4 | 0/4 |

[分层汇总](/root/work/DN_audit_20261215/tests/redteam/result/summary.csv) · [所有配对和未通过项](/root/work/DN_audit_20261215/tests/redteam/result/pairs.csv)。表中各行复用相同历史，核丘细化钟为上一行子集。四段历史只有两个开发种子和两档数值时钟。核丘交换仅四个实扰，缺负向位移。复制假扰的七对同杆中三对共同错杆，细化钟四次实扰没有一次三项同过。故“假扰常数足以复原全部动作”和“轮面单独足以解释全部动作”都被否定。名义进度仍有真实卸载及感觉反馈，也无法全部复原。核丘交换保留既有驱动，8/8 的结论仅限上述开发条件和三个粗终点，未证明该投射在任意时窗均无信息。

## 三、替代机制为何可行，何处会失败

1. **步相可直接募集肌肉相关神经元。** [S/run.py](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/run.py) 第 131–168 行调用 [walking_unload/run.py](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/run.py) 第 89–118 行的端口替换。[目标进度](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/target_access/forward.py) 第 55–81 行使用延迟 6 ms 的编码器轮位和双杆行程，[相位连续性](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/phase_continuity/run.py) 第 20–33 行加入提示可用时的起始相位，[卸载控制](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/control.py) 第 30–42 行在特定时窗覆盖步相。该入口使用已发生的状态，未发现读取后续落点。生理问题在于真实鼠是否有同精度、同时延的轮位信息。
2. **长通路与短通路有共同输入。** [适应电流的装载](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/lat_adaptation/run.py) 第 41–54 行及 [编译入口](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/lat_adaptation/cell.py) 第 19–35 行指向带补丁的 [mechanism_kernel.c](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/scale_study/native_review/source_snapshot/scale_study/mechanism_kernel.c) 第 152–172、213 行。同一节律项经不同增益注入苔藓纤维、脊髓中继、运动神经元。[四份运行图的左前肢单元](/root/work/DN_audit_20261215/tests/redteam/result/gains.csv) 均为 100/100、16/16、32/32 非零，依次为 12、38、210 pA。增益是系数，实际电流取决于当刻步相及募集状态。步相交换也改动小脑输入，因此它本身不能单独证明直接运动支路足够。[图中投射](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/task/base/graphs/s18041_6d0c3d9cb8bd/pathways.csv) 第 21–42 行另有中间核至 VL、掌垫至皮层及脑干、颈髓通路。记录顺序及同步相关均可能受共同来源影响。
3. **早期和较晚的效应可以分离。** 细化 18041 的实际轮面首动后，掌垫至颈髓输入改用假扰供体，0–35 ms 屈伸肌联合原始差的均方根由 8.91×10⁻⁴ 降到 9.45×10⁻¹⁸，首杆仍为 36。细化 18042 三支短输入同换仍保留 36／35。[短路配对表](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/cervical_inputs/donor_record/paired.csv)。细化 18041 变化的核丘投射源最快返回肌肉的模型下界为 48.825 ms，[时序记录](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/results/batch/brain_emg.json) 第 1491–1517 行。单独交换核丘供体，VL、CFA 第五层、屈肌和伸肌首差依次在 48.200、58.900、71.125、137.625 ms，首杆仍为 36。[交换记录](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/paired_projection/record/trials.csv) 第 11 行。数值首差不等于动物可检测的神经或肌电起始。
4. **最强反对意见也必须保留。** 细化 18041 实扰中，撤去后续核丘发送让首杆 36 变 34，分派后 55.000 ms 即重新承重，[阻断表](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/positive_pathway/record/trials.csv) 第 46、54 行。仅换假扰核丘供体则在 311.375 ms 踩中 36。存在状态依赖性的通路作用，尚不能断言只靠轮面或短路即可。停止后续发送同时撤去了后续背景驱动，无法独自鉴定扰动特异信号。自然供体的差异可能很小，其他反馈也可能补偿。整周期同步比较 [0/8 可评价](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/cycle_timing/record/assessment.json)，同步作用大小仍未定。

## 四、哪些证据能推翻反方解释

| 待检验解释 | 能区分的新增证据 | 何时仍需保留反方解释 |
|---|---|---|
| 有既有通路驱动和外加步相即可解释首步，扰后外侧核信息可替代 | 在同一扰前状态，把核丘自然供体与进入颈髓、运动神经元的步相分别固定或互换，单独保留苔藓纤维端口作对照。新双向位移、预定步相中，固定直接指令后，仅改变及时到达的核丘信息即可重复改变实减假误差、时刻或杆号，恢复正确时序可逆转，截断下行后消失 | 只有全静默有效，或干预到达晚于初触，或作用只见于换钟即改变起杆的单一历史。若仅在同时撤去两条路径后失效，应考虑冗余或相互作用 |
| 运动相同只是事件对齐产生的假象 | 在同一硬件时钟同时报告首动后固定时刻的掌与目标杆世界坐标、掌高、肩肘轨迹、逐杆力、首触及持续承重，连同错杆与未承重。保留目标预先指定及其被动物学会的证据 | 只展示首杆、只对齐各自落地瞬间，或将自然跨两杆等同于受提示追踪 |
| 模型方向可直接外推至健康鼠 | 独立新鼠和留出位移，以鼠为单位，随机实扰与假扰，记录原始屈伸及前后摆相关肌电、投射身份明确的核丘与皮层活动。带假操作的选择性干预保留扰前负荷和基础步态，检验干预与位移的交互并检查迟发对照窗。预先按测量精度确定生物效应界值 | 只有同步记录、无有效干预暴露，或同等改变假扰步态。仅有观察性证据时仍不能确定通路必需性 |
| 共济失调或超声效应可归于同一核丘纠偏机制 | SCA 需指明亚型、阶段和病理读出，用同任务独立病鼠及匹配对照区分通路变化与肌力、姿势、速度改变。超声需将实测靶区暴露、局部神经反应及同一步动作对应，设置盲法假刺激、听觉与体感对照和离靶比较，并检验疾病与刺激的交互 | 若速度或整体唤醒足以解释改善、离靶可复制效应、缺乏靶区反应或未在病鼠重现，则保留非特异解释。健康仿真换供体不能提供超声剂量、疗效或安全性依据 |

当前全程跨钟 0/6 中，18041 三对起杆和目标已不同，18042 两对首杆不同，余下一对同杆仍相差 23.5 ms。[原始时钟表](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/results/batch/clock.csv) 与 [时钟分解](/root/work/DN_SCA_TUS_open_source/healthy_mouse_closed_loop_precise/physiology_v2/adoption_round/rigid_surface/release_swing/walking_unload/elapsed_release/spindle_length/tables/validation_summary.json)。从同一分派状态做局部回放可测条件敏感性，无法解决全程跨钟失败。以上均为判别条件，本轮没有启动新仿真或打开留出集。

## 五、复核边界与文件

本轮与其他评审隔离。已见项目自述与开发集部分结果后，先完成 [事后检查登记](/root/work/DN_audit_20261215/tests/redteam/registration.md)，再在独立副本中核对 5 张归档表的输出哈希、12 份试次收据、图细胞清单、对角对照及事件坐标恒等式。未复算全部原始尖峰、力学轨迹或动物数据。第一次表头预览路径书写错误有[记录](/root/work/DN_audit_20261215/tests/redteam/preview_err.txt)，未触及评分。首次计分成功，所有未达标配对均在表内。结果属于现有仿真数据再分析，不能增加生物样本量。

[登记哈希](/root/work/DN_audit_20261215/tests/redteam/registration.sha256) · [输入清单](/root/work/DN_audit_20261215/tests/redteam/inputs.sha256) · [复核脚本](/root/work/DN_audit_20261215/tests/redteam/check.py) · [首轮日志](/root/work/DN_audit_20261215/tests/redteam/attempt1.log) · [结果校验](/root/work/DN_audit_20261215/tests/redteam/results.sha256)。可在该隔离目录以标准库独立复算至新的输出目录。

```bash
cd /root/work/DN_audit_20261215/tests/redteam
sha256sum -c registration.sha256
sha256sum -c inputs.sha256
sha256sum -c results.sha256
python3 -I -B check.py reproduction
diff -r result reproduction
```
