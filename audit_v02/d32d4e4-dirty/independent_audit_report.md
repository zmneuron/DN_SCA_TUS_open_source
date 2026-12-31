# DN_SCA_TUS v0.2 独立代码审查与模型验证报告

审查对象是当前工作树 `v0.2-calibration`。实际版本为 `HEAD d32d4e4ac7253738201a795c4a4e548ff19c5318` 加 10 个未提交的 v0.2 修改文件和若干未跟踪文件。仓库中没有一个可以唯一标识的 v0.2 完成提交，因此本报告将对象标记为 `dirty_worktree`，不能把它当作已冻结发布版本。

本轮遵循独立审查提示词。生产代码、生产配置、校准数据、随机种子和既有结果没有被本轮修改。所有运行输出位于独立副本 `/tmp/dn_sca_tus_audit_v02_20261230_1547/`，可复核收据位于本目录。

路径约定：本报告中的 JSON、CSV、TXT 和脚本收据相对于 `audit_v02/d32d4e4-dirty/`。仓库文件引用使用 `DN_SCA_TUS/` 前缀，避免与审查目录混淆。

## 结论

整体判定为 `ENGINEERING_FAIL_BIOLOGICAL_BLOCKED`。

- 工程层面有实质进展。运行时已经读取 HDF5 稀疏边，形成 17,590 条启用边，固定物理时间输入在三个步长下复用同一个输入哈希，alpha=0 时 PC→DN 电导电荷为零，TUS 两条通道已经使用不同的门控时间常数。
- 工程验收仍未通过。完整 pytest 为 8 通过、1 失败。原有 `validation/run_acceptance.py` 返回 0，但它在 50 ms 的窗口中检查 200–260 ms 的 TUS，导致 P4 在没有实际刺激的情况下被判为通过。
- 参数溯源覆盖率不能计算为合格。`parameters.csv` 没有 `runtime_config_path` 字段，无法把运行时叶节点一一映射到证据行。运行配置中的突触、输入、声学、门控和拓扑字段大量没有台账行，旧值仍保留在证据表中。
- 冻结清单失效。四个配置文件的实际 SHA256 均与 `freeze_manifest.json` 不同，当前入口没有检测这个差异。
- 投射证据表与实际配置不一致。证据表启用 `local_dn_i`，实际运行没有这一条边。实际运行将 PC→DN 拆成三个 projection id，而证据表仍使用聚合的 `pc_dn`。
- 生物学验证保持 `BLOCKED`。`real_samples=0`、`animal_count=0`、`biological_validation=false`。没有目标齿状核细胞的独立被动膜、F-I、反弹、TUS 电压钳、剂量响应或动物级留出数据。

## 实际执行记录

| 命令 | 结果 |
|---|---|
| `dn_sca_tus audit --root .` | 退出 0，报告 `pass_engineering_blocked_biology` |
| `dn_sca_tus run --config configs/experiments.yaml --output ...` | 退出 0，四组条件运行完成 |
| `pytest -q` | 退出 1，8 passed，1 failed |
| `validation/run_acceptance.py` | 退出 0，但 P4 检查未覆盖真实刺激窗口 |
| `git diff --check` | 退出 0 |

运行环境是 Python 3.10.12、NumPy 1.26.4、PyYAML 6.0.3、h5py 3.16.0。完整命令、标准输出、标准错误、退出码和配置哈希见 `command_manifest.txt`、`environment.txt`、`exit_codes.txt` 与 `sha256sums.txt`。

## P0 工程架构审查

状态是 `FAIL`。

当前代码已不再使用旧的群体尖峰均匀分配函数。`Topology.from_hdf5` 读取了实际 HDF5 的源 GID、靶 GID、位置和分区。一次运行的拓扑收据显示四条启用通路及其边数如下。

| 通路 | 边数 | 平均入度 |
|---|---:|---:|
| `pc_dn_e` | 11,250 | 50 |
| `pc_dn_i_local` | 1,295 | 35 |
| `pc_dn_i_no` | 3,920 | 35 |
| `mf_dn_e` | 1,125 | 5 |

失败原因是版本边界未冻结，冻结哈希全部失配，证据和运行投射标识不一致，且负向检查没有被正式入口完整拒绝。完整拓扑收据见 `runtime_receipts.json`。

## P1 单神经元与参数审查

工程状态是 `PARTIAL`，生物学状态是 `BLOCKED`。

被动 RC 单位关系和 `alpha=1` 的确定性身份检查可以运行。正式模型仍是点 LIF 参考模型，配置中的 `Cm`、`Rin`、阈值、重置和不应期都属于 D 级工程假设。没有目标细胞的原始记录，不能判断 DN-E、DN-I-local 和 DN-I-NO 是否符合各自细胞身份，也不能声称自主起搏、适应或反弹放电已经校准。

运行参数台账只覆盖 24 行旧记录，且缺少运行路径字段。独立审查用的逐项台账见 `literature_traceability.csv`，其中未核对全文或目标细胞数据的条目均保持 `BLOCKED`。新的背景 DC、事件峰值、事件核时间常数、OU 噪声、各通路权重和延迟、STP 参数、所有声学窗口以及两类 TUS 门控参数没有逐项登记。`pc_dn_alpha` 仍被标为 A 级，实际只是疾病假说的探索参数，应为 D 级。

## P2 突触与网络审查

状态是 `FAIL`。

实际 HDF5 稀疏边和逐 GID 排程已经存在，这是本轮最重要的工程改进。固定输入收据显示三个步长共享同一个输入哈希，事件核离散电荷相对解析电荷误差在 0.00028 以内，满足预注册的 1% 工程目标。

但正式验收仍失败，原因包括以下几点。

1. `evidence/projections.csv` 的 `local_dn_i` 被标记为启用，运行拓扑没有对应的 DN-I-local→DN-E 边。
2. 运行时使用 `pc_dn_e`、`pc_dn_i_local`、`pc_dn_i_no`，证据表只登记了聚合 `pc_dn`，不能完成通路级追溯。
3. `SparseSynapseRuntime` 的结果虽包含逐单元轨迹，`experiments/runner.py` 只把群体均值和总计数写入结果文件，正式四条件输出没有逐 GID 尖峰、膜电位、TUS 电流、门控状态或拓扑收据。
4. `record_traces` 配置项存在，但当前运行入口没有把它传入 `ReferenceNetwork`，也没有使用该字段控制输出。

## P3 SCA 病理审查

工程状态是 `PARTIAL`，生物学状态是 `BLOCKED`。

alpha 只缩放 PC 投射权重，alpha=0 时三个 PC→DN projection 的电导电荷均为严格零，alpha=1 时与健康 sham 的逐单元尖峰、膜电位轨迹、输入哈希、拓扑哈希和投射电荷全部一致。这支持代码层面的单参数扰动定义。完整收据见 `alpha1_full_identity_check.json`。

这不能支持疾病严重程度或 SCA 亚型结论。当前 `alpha=0.5` 没有直接疾病实验测量，也没有指定物种、年龄和病程。没有动物疾病数据时，DN 放电率变化只能称为工程假说响应。

## P4 TUS 机制审查

工程状态是 `FAIL`，生物学状态是 `BLOCKED`。

有利证据包括以下内容。

- MS-cat 和 MS-K 采用独立的时间常数，已不再是完全相同的门控轨迹。
- 零声压和 sham 路径可以产生严格零机械电流。
- 门控状态被限制在 0 到 1，电流符号使用 `g(V-E_rev)`。
- 当前声学输入明确标为 `homogeneous_pressure_proxy`，没有把 q 解释为真实膜张力。

工程失败来自验收路径。`experiments.yaml` 把刺激窗口设为 200–260 ms，而 `validation/run_acceptance.py` 仍用 50 ms 运行。该脚本得到的 P4 TUS 电流全为 0，却返回 `pass`。同一套代码在 500 ms 正式窗口运行时，DN 三类的平均超声净电流分别约为 DN-E `-0.0965 pA`、DN-I-local `-0.0959 pA`、DN-I-NO `-0.0977 pA`。这说明验收脚本没有真正测试 TUS。

当前声学模型仍然是均匀压力平方代理。载频不会改变 q，空间模式没有使用逐细胞压力场。两类通道的最大电导和部分门控参数仍是 D 级占位值，没有目标 DN 的电压钳 I–V、剂量响应或膜张力标定。正确覆盖 500 ms 刺激窗口的四种通道消融收据保存在 `tus_ablation_500ms.json`。

## P5 耦合模型审查

状态是 `BLOCKED`。

四组条件可以运行，且输入哈希在条件间匹配。当前结果只是工程参考 replay。由于健康单细胞和突触动力学没有通过独立生理校准，不能把疾病状态依赖的 TUS 响应解释为生物学预测，也不能把任何方向当作预设验收目标。

## P6 独立科学验证

状态是 `BLOCKED`。

数据清单明确记录 `real_samples=0`、`animal_count=0` 和 `biological_validation=false`。本轮只通过 Crossref 核对了 6 个 DOI 的元数据，没有完成原始论文图表、补充材料和独立记录的定量逐项提取。文献条目因此不能升格为 A 级目标 DN 实测参数。DOI 收据见 `literature_receipt.json`。

## 负向注入结果

共执行 7 类检查，其中 3 类被拒绝，4 类没有被正式入口拒绝或阻塞。

| 检查 | 观察结果 | 判定 |
|---|---|---|
| 删除参数证据行 | 仍报告 engineering pass | FAIL |
| 篡改冻结配置哈希 | 仍报告 engineering pass | FAIL |
| 启用未登记通路 | 运行时异常退出 | PASS，明确拒绝 |
| alpha 超出 0–1 | 运行时异常退出 | PASS，明确拒绝 |
| PRF 为 0 | 运行时异常退出 | PASS，明确拒绝 |
| 加入不存在的 sample ID | 仍报告 engineering pass | FAIL |
| 输入事件率为 NaN | 被接受并静默生成空事件 | FAIL |

完整可复核结果见 `negative_checks.json`。按独立审查提示词要求，负向检查没有达到 100% 通过，因此 P0 工程门不能关闭。

## 与独立审查规范的逐项回看

- 版本和工作树已记录，当前仍是 dirty worktree，不能伪装成冻结提交。
- 三层验证已经分开记录。工程层是部分通过并有失败，文献约束层没有完成定量全文核验，独立生物学层明确阻塞。
- 参数证据覆盖率没有被虚构为 100%，实际台账缺少运行路径和大量新字段。
- HDF5 逐 GID 连接已经独立读取，并保留来源哈希。
- 固定事件输入、alpha=0、sham 零电流和门控边界已经独立复算。
- 负向注入没有全部拒绝，未将其写成通过。
- 没有把合成 replay、网络规模、pytest 通过或 DOI 元数据称为生物学验证。
- 没有把 TUS 参数拟合到 Healthy-sham，也没有声称治疗或行为恢复。

## 未运行或无法判定的项目

以下项目按规范记录为 `NOT_RUN` 或 `BLOCKED`，没有用工程回归结果替代。

- 没有运行正式 BSB/NEST 后端，因为当前可执行入口是纯 Python reference backend，不能把候选后端当作已验证路径。
- 没有进行无突触、无外源输入的被动阶跃、F-I、适应和抑制释放反弹实验，因为没有目标细胞记录及对应预注册曲线。
- 没有完成原始论文图表和补充材料的逐参数数字化，Crossref 元数据不作为定量实验依据。
- 没有完成动物或供体隔离的留出预测，当前数据清单没有真实样本。
- 没有给出禁用通路的全时序电流轨迹。当前禁用通路没有被加载进运行边集，形式上为零，但还没有独立的逐细胞零电流断言。
- 没有把 `record_traces` 配置项验证为实际输出控制，因为正式 runner 丢弃了逐单元轨迹。

## 第二轮模块级复核发现

独立小测试又发现以下未在初版报告中单列的缺陷。完整结果见 `deep_module_checks.json` 和 `synapse_oracle_checks.json`。

1. `AcousticField` 要求压力振幅严格大于零，无法构造规范要求的零声压条件。当前 sham 依赖布尔开关，不能替代零声压物理测试。
2. `ReferenceNetwork` 接受 50 ms 的 TUS 仿真，即使配置刺激从 200 ms 开始，也不报错，只返回零机械电流。
3. `Healthy_sham` 由调用者传入 `tus_enabled=True` 时会产生 TUS 电流，条件名称没有形成安全约束。
4. `record_traces=False` 仍然分配并返回完整逐细胞轨迹，配置项没有生效。
5. `NetworkResult` 没有导出 MS-cat 和 MS-K 门控状态、突触电流或逐细胞 q 轨迹。
6. Hill 门控接受 NaN q 并返回 NaN 门控。输入事件率和突触权重的 NaN 也能进入运行时。有限值检查没有覆盖全部数值配置。
7. `windows_ms`、`record_traces`、`event_mode`、`noise_mode` 和 `alpha_scan` 只保存在 YAML 或快照中，正式 runner 没有使用这些字段控制执行。`synthetic_opt_in` 也没有阻止 D 级参数在关闭时运行。
8. 延迟不是时间步整数倍时，事件在第一个不早于目标时间的网格步交付。该量化误差没有写入结果或验收收据。0.55 ms 延迟在 0.1 ms 步长下实际于 0.6 ms 交付。
9. 拓扑哈希只包含启用边，不包含位置、禁用投射声明和完整配置。禁用边或位置被改动时哈希可能保持不变。
10. 当前 `phase_closeout_20261230.md` 和 `README.md` 仍把 P0/P2/P4 描述为通过，而当前 pytest 和本轮复核已经证明工程门不能关闭。
11. `PopulationState` 的不应期在 0.1 ms 步长下多占用一个时间步。2.0 ms 配置得到 2.1 ms 的强制不应期，影响发放频率和时间步收敛。
12. `migration_manifest.csv` 和根目录 `LICENSE-PENDING.md` 表明 HDF5 scaffold 仍未获公开再分发许可。即使工程门修复，也不能直接作为公开 GitHub 发布资产。
13. `pyproject.toml`、`__init__.py` 和 runner 仍报告版本 `0.1.0`，而配置已经命名为 v0.2。结果无法仅凭软件版本号区分审查对象。
14. 同一个 `ReferenceNetwork` 实例连续调用 `run()` 不会重置细胞、突触或门控状态。相同配置和 seed 的第二次运行得到不同尖峰计数，复用接口不具备确定性。
15. 网络调用顺序导致源细胞本步产生的尖峰在下一步才被送入突触调度。0.5 ms 的边延迟在 0.1 ms 步长下实际变为 0.6 ms，额外延迟正好是一个 `dt`。这会污染突触时序和步长收敛。收据见 `source_spike_schedule_check.json` 和 `actual_network_order_check.json`。
16. `projection_event_charge_ns_ms` 记录的是释放幅度乘以时间常数，不是仿真窗口内实际积分的突触电导。一个 1 ms 的慢突触测试报告 7.4 nS·ms，而数值积分约为 0.217 nS·ms，不能作为实际突触电荷验收值。收据见 `synaptic_charge_semantics_check.json`。
17. 同一个 receptor bucket 如果边的反转电位不同，runtime 只检查 tau，不检查 reversal，第二条边会静默复用第一条边的反转电位。收据见 `receptor_bucket_check.json`。
18. `CellParameters` 对 Cm、Rin 和不应期缺少有限值检查，NaN 可以被构造并进入膜方程。收据见 `nan_cell_parameter_check.json`。
19. `healthy.yaml` 同时保留未使用的旧标量突触参数和新的 `projection_defaults`，形成两个可能分叉的参数源。`sigma_half_mN_m`、`alpha_scan` 等字段也没有进入正式执行或结果收据。
20. HDF5 中存在 20 个 connectivity group，而当前映射只覆盖 8 个，其他 MF→DN、DN 局部互连和 IO 相关通路没有在配置或证据表中逐条登记为关闭或排除。拓扑白名单不完整，不能仅凭当前 4 条启用通路声称已完成连接审查。收据见 `hdf5_projection_inventory.json`。
21. `H5_PROJECTIONS` 把 `dn_rim_excitatory_to_excitatory` 声明成 DN-E→IO，但原始 normal_v2 配置显示它是 DN-E→DN-E。虽然当前开关关闭，映射本身已经错误，未来启用会把靶细胞类型写错。收据见 `projection_mapping_audit.json`。
22. 运行参数 `seed` 没有真正控制输入 replay。由于 `healthy.yaml` 固定了 `event_seed` 和 `noise_seed`，seed=1、2、99 生成完全相同的输入哈希。结果中的 seed 字段不能作为实际随机输入的身份。收据见 `seed_provenance_check.json`。
23. runner 只记录 Git `HEAD`，不记录 dirty diff 或源代码哈希。当前未提交修改会被报告成 d32d4e4，结果无法唯一复现。`isolated_git_commit` 在嵌套项目路径下通常为 `unknown`。
24. runner 只对四个 YAML 做哈希，没有对运行源代码、HDF5、证据表和输入事件表做版本绑定。
25. `load_yaml` 没有配置 schema 或未知字段拒绝机制。拼写错误和旧字段会被静默接受，无法保证声明的参数真的进入运行。收据见 `unknown_config_key_check.json`。
26. 正式运行依赖的 `dentate_nucleus_normal_v2.hdf5` 只存在于工作树，未被 Git index 或 HEAD 跟踪。干净克隆无法创建 `ReferenceNetwork`，当前提交不是可复现的 runnable commit。收据见 `tracked_asset_check.json`。
27. `cell_identity.csv` 的第一行证据等级包含前导空格（`" B"`），证据等级枚举如果按严格字符串解析会失败，当前没有 CSV schema 检查。
28. `analysis/metrics.py` 和 runner 只计算平均发放率与四组差值，没有输出 ISI CV/CV2、同步性、暂停、簇发或刺激后恢复等验收指标，P5 的网络动力学输出不完整。
29. `matched_input_replay=false` 也不会改变运行路径，配置项只被写入结果快照。

这些缺陷使 P0、P2 和 P4 的工程状态需要继续保持 `FAIL`。

## 分阶段量化总表

| 阶段 | 工程状态 | 生物学状态 | 关键观察 | 证据文件 |
|---|---|---|---|---|
| P0 | FAIL | BLOCKED | dirty worktree、冻结哈希失配、负向检查 3/7 通过 | `traceability_and_topology.json`, `negative_checks.json` |
| P1 | PARTIAL | BLOCKED | RC 和身份回归可运行，目标细胞校准数据缺失 | `literature_traceability.csv` |
| P2 | FAIL | BLOCKED | HDF5 稀疏边已加载，投射台账不一致，runner 丢弃逐单元输出 | `runtime_receipts.json`, `traceability_and_topology.json` |
| P3 | PARTIAL | BLOCKED | alpha=0 电导为零，alpha=1 身份通过，疾病数值无独立依据 | `runtime_receipts.json` |
| P4 | FAIL | BLOCKED | 正确 TUS 窗口未进入 acceptance，通道参数为 D 级 | `tus_ablation_500ms.json`, `pytest_stdout.txt` |
| P5 | BLOCKED | BLOCKED | 四组 replay 可运行，无独立耦合数据 | `four_conditions_audit.json` |
| P6 | BLOCKED | BLOCKED | 无真实样本、动物和留出数据 | `environment.txt`, `literature_receipt.json` |

## 审查决定

当前版本不能冻结为可信 v0.2 模型，不能推进 P5/P6 的生物学结论。后续修复应先在新的提交中完成运行参数逐项登记、投射证据与配置统一、冻结哈希校验、真实 TUS 窗口验收、逐单元结果导出和所有负向测试。修复后应重新建立新的独立审查副本。目标 DN 实验数据缺失这一点不能通过增加参数、改变声学比例或延长优化来替代。

## 第三轮边界复核发现

在不改动生产代码的独立副本中又执行了 `second_pass_boundary_checks.py`。收据为 `second_pass_boundary_checks.json`。新增问题如下。

1. 仿真结束时仍有未交付的突触事件。50 ms 运行留下 160 个 pending event，500 ms 运行留下 51 个。正式结果没有报告这些事件，也没有说明末端截断规则，投射事件计数和电荷因而依赖窗口边界。
2. `duration_ms` 不是 `dt_ms` 整数倍时，网络使用 `ceil` 积分。1.05 ms 请求在 0.1 ms 步长下实际积分 1.10 ms，但发放率仍除以 1.05 s 对应的时间，导致时间尺度不一致。当前验收没有要求时长整除或记录实际积分时长。
3. TUS 脉冲包络按时间网格采样，没有对脉冲开启和关闭边界做区间积分。未对齐的步长会改变有效暴露量。对 1.0 ms 步长，60 ms、50% duty 的理论 q 面积为 30 ms，但网格采样得到 60 ms。当前默认步长恰好掩盖了这个问题。
4. `NetworkResult` 的 `total_tus_cat_charge_pa_ms` 和 `total_tus_k_charge_pa_ms` 实际返回每细胞平均电荷。runner 仍使用 `total_` 字段名，调用者若按总群体电荷解释会产生数量倍数的语义错误。
5. HDF5 是正式运行的必需依赖，但 `pyproject.toml` 与 `environment.yml` 都没有声明 `h5py`。干净环境安装后 `audit` 可以返回工程状态，真正实例化网络时才失败，依赖门没有在入口处关闭。
6. HDF5 解析器没有验证完整 schema、placement 总数、未识别 connectivity group 或被负索引跳过的行。当前文件的数量与已读取边集相容，但解析器本身不能保证换用另一个 scaffold 时不会静默丢边。
7. 机器摘要中的 `deep_module_checks.total` 原先写成 29，而 `deep_module_checks.json` 实际只有 10 个检查。现已修正为 10，29 保留为独立问题清单的数量。审查收据和汇总字段必须继续保持这种一一对应关系。

该轮收据仍不改变总判定。P0、P2、P4 继续为 `FAIL`，P1、P3 的生物学部分以及 P5、P6 继续为 `BLOCKED`。

## P1 外源驱动复核

当前 v0.2 配置的恒定背景电流本身低于由 `gL(Vth−EL)` 得到的被动阈值代理。独立收据 `p1_external_drive_check.json` 记录了六类细胞的差值。将所有事件率、事件峰值、OU 噪声和 HDF5 突触边在受控副本中关闭后，100 ms 运行六类细胞的尖峰数全部为零。默认 replay 则产生 PC 283 次和 MF 129 次尖峰，并带动 DN 少量尖峰，见 `p1_input_ablation_check.json`。

这说明当前网络的活动来自外部事件 replay 与背景输入的组合，不能称为已实现的自主起搏或经过校准的内在放电。该结果没有把外源输入判定为错误，问题在于正式输出没有把事件、噪声、DC 与突触贡献分层报告，也没有用目标细胞实验确定这些输入的生理角色。因此 P1 工程状态仍为 `PARTIAL`，生物学状态仍为 `BLOCKED`。

## 模块级最终判定

完整模块矩阵见 `module_review_matrix.json`。当前最需要修复的生产模块依次是 `validation/run_acceptance.py`、`circuit/network.py`、`synapses/runtime.py`、`circuit/topology.py`、`experiments/runner.py`、`acoustics/field.py` 和 `tus/gating.py`。`input_replay.py` 的固定 replay 可以用于匹配条件诊断，但还不能作为带 seed 身份和输入模式控制的正式实验入口。证据表、冻结清单、依赖声明和发布资产也必须在代码修复之后重新审查。

## 最终结论

当前工作树不是可冻结的 v0.2 完成版。工程状态为 `ENGINEERING_FAIL_BIOLOGICAL_BLOCKED`。它可以作为带明确限制的工程参考副本继续保存，但不能作为已校准的齿状核生物物理模型、论文主结果或公开可复现发布版本。未修复前不应推进 P5/P6 生物学解释，也不应上传未获再分发许可的 HDF5 scaffold 到 GitHub。

## 参数台账与运行值的直接比对

新增收据 `runtime_parameter_mismatch_check.json` 对照了当前运行配置与 `evidence/parameters.csv`。`syn_pc_dn_weight` 的运行值为 0.04 nS，而台账为 0.35 nS。`syn_mf_dn_e_weight` 的运行值为 0.03 nS，而台账为 0.12 nS。两项都标为 D 级模型假设，当前差异不能解释为实验误差，说明参数证据表仍然来自旧版本或未同步的配置。该问题单独阻止参数追溯覆盖率达到 100%。

## 终审状态

参数台账不一致进一步确认 P0 不能关闭。终审结论仍为 `ENGINEERING_FAIL_BIOLOGICAL_BLOCKED`，生产代码和配置在本轮没有修改。
