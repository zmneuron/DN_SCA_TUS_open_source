# 交付审查与可复算范围

**目标模式。** 本次采用用户指定建网规范的 standard 档，完成工程闭环。科学目标登记为 `test_prediction`。在给定装置和扰动条件下，三种神经读出对同一身体各自作出前向预测。独立小鼠检验的判断依据是同一批冻结参数同时预测匹配的跨区、肌电、受力和落足；目前尚无这样的验证队列。[任务范围](../model_spec.md) · [科学来源](sources.md)

| 检查层次 | 对象与已核实结果 | 记录 |
|---|---|---|
| 规范的实施与文件组织 | 目标版本 40b2f430。规范自带程序对 14 类、86 项处理方式及 6 个模块的输入、状态、参数、输出、时钟、源码和结果进行核对。六个事前登记 CSV 读数全部由原输出复算。 | [模块实施检查](implemented_element_check.json) · [六项模块定义](../../model/module_contracts.json) |
| 配置与模型实例 | 489 个有效配置字段或数组映射，含 50 个矩形配置向量内的非计算占位列；表中逐项标出用途，取值对照采用运行的 config_used.json。PC、外侧核兴奋、VL 和 MN 的逐细胞膜电容及漏反转电位和 60 s 时长由实际对象/记录复核。累计九类实例读数。 | [参数源表](parameter_mapping.csv) · [实例读回](runtime_instances.json) |
| 实际图 | 与探针相同种子的代表图有 18 群、1,454 个神经元/传入编码器、42 种路径及 51,948 条边。每种导入的化学投射都比较了全部源、目标和局部 ID。MF→Lat 两端口各有 1,125 条，其中 51 个细胞对重合。原 BSB 的 IO 间电连接不参与新求解。 | [工程复核与端点](engineering_check.json) · [每个源图的指纹](../../model/scaffold_provenance.json) |
| 输出及运行记录 | 上游 `check_project.py --phase delivery` 的 `structure_status=passed`，覆盖要素、参数、输出、运行记录和当前模型。上游数值工具按本版采用设置检查配置和九类实例。带 gzip 的已有逐边格式由项目独立程序检查。 | [上游综合原始返回](upstream_delivery_check.json) · [上游输出检查](../../analysis/output/checks/upstream_outputs.json) |
| 独立重放 | 两次均从初始条件计算 70 个完整运行，针对同一运行标识下两份输出及两份回执逐个计算 SHA256。总计 280 对原始文件字节一致，包含 spikes 联合记录、事件、终端剂量及模块读数。两批唯一源码改动为包元数据，科学参数与动力学配置相同。比较时逐个断言开始时刻递增。 | [70 项独立比对和 F09 原始复算](independent_reproduction.json) |
| 正式生物模型联合判定 | `review_project.py` 报告 `implementation=passed`、`empirical_agreement=not_assessed`、`final_model_ready=false`。初始工程快照保存了时标、哈希和验收规则；未使用上游完整生物研究的 capture_review 全字段。联合科研完成检查在该处返回“研究设计版本已改变，请按新一轮设计登记”。同步实测也尚待采集。保留了原工程快照、实际开发调整及其时间；将来正式生理评价应在读取新动物的响应前使用当时的模型、阈值及完整协议开始新轮。 | [科研联合复核原始返回](upstream_scientific_review.json) · [原始工程验收快照](requirements_start.json) |

**开发时对落足目标的调整。** 初始目标按当前杆加一打分，开发台架显示一步的合适杆距需重估。确定前肢节律时参考同类小鼠装置图中训练末期的汇总周期，并用开发试次检验。正式模型改为当前杆加二。原方案的 Git 版本 3eaa9d65 和采用版本 920b594a 的文档摘要分别为 333887475673b650bb3c1b46be4c3ebd8d6e542862819ced11a77d773a84a057 和 937a9439837c31ebba8881b9c974ab73b332b1a3758a34597f60b02e42fa68b6。后者在 2026-12-01 17:56:34 UTC 已保存，首次完整矩阵的最早运行在 17:59:05 UTC 后，两组最终计算种子的运行均可追溯该取舍。开发期杆距和节律调整使行为文献图成为定参来源；该图按开发比较解释。[开发台架](body_development_pilot.json) · [图件及实测用途](figure_plan.md)

**针对时序比较的复核。** 根据配对零点、保存的尖峰 ID 和实际出度，复取每个计算种子的 Lat 候选源。identity 覆盖扰后 (0,120] ms，逐源、逐时标和逐运动池均与原运行一致，三例运动输入不匹配块数均为零。其余三种比较的共同起点为 3.1–103.0 ms 的事件包，每源保留实发计数，按原连接重新路由；加 12 ms 的共同平移与每 20 ms 粗窗内的独立偏移有不同效应。三个种子分别送入 5,196、5,113、5,026 nS 的事件峰值总和（三条件各自相同）。粗窗内调整后恰在同一 0.1 ms 格子的细胞对数从 108→119、90→121、91→96。该次调整增加了这项符合计数，因此不足以证明减少同步会改善行为；整包平移仅检验该时段内的事件相对时间。101 号种子在三个等计数条件得 −3.671、−3.873、−3.874 mm；102 和 103 号各自的无承重结果保留在比较中。这些数据检验的是模型内传递，对动物中的贡献仍须独立观测。[模型内源事件](../../results/timing_replay.json)

工程自检可以在独立目录中复跑，下面前两个输出只依赖已交付的当前结果。若保有另一次完整目录，可加 `--first-results /path/to/first/results` 从原始文件重复全部 280 对字节校验。审查表和上游检查器使用同一版本的配置和原始文件。

```bash
python tools/check_construction.py --out /tmp/healthy_rung_construction.json
python tools/check_reproduction.py --out /tmp/healthy_rung_replay.json
python tools/index_parameters.py /tmp/healthy_rung_parameters.csv
```

重新执行上游公开规范程序时，固定到下列提交。综合科研检查会保留上述待评价状态，程序的退出状态与已经通过的工程结构检查分别解释。

```bash
git clone https://github.com/zmneuron/zm_neuron_network /tmp/healthy_rung_standard
git -C /tmp/healthy_rung_standard checkout 40b2f430c57292a9dbce764a5e106722b3f61bb9
python /tmp/healthy_rung_standard/scripts/check_elements.py --project . --phase implemented
python /tmp/healthy_rung_standard/scripts/check_project.py --project . --phase delivery
python /tmp/healthy_rung_standard/scripts/review_project.py --project . --checkpoint delivery
```
