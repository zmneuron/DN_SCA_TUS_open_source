# Full-network rebuild optimization log (2026-12-19)

## Scope

This log records only the isolated branch `codex/full-network-rebuild-20261219`. The legacy repository and its synchronization configuration were not modified.

## Change completed

The dynamic conductance backend now instantiates the same populations declared by `models/full_network/full_network_v1.json`.

- Added explicit reduced-network populations `Granule_L`, `Golgi_L`, `Basket_L`, and `Stellate_L`.
- Added seven fixed cortical-interface pathways linking the new cerebellar cortical populations to Purkinje cells and the existing mossy-fiber input.
- Kept the registered BSB core graph and all four condition runs on one scaffold.
- Corrected the population parameter arrays to include the leading population count required by the backend schema.
- Kept strict manifest/backend identity checking enabled.
- Added a fixed-scaffold four-state exchange (`DD`, `UD`, `DU`, `UU`) with
  separate pathway and intrinsic overrides. The interface reports input,
  intrinsic, total and interaction terms for engineering readouts.
- Mechanism exchange now exports total and population-level spike counts,
  firing rates, active-cell fractions, ISI-CV, CV2 and long-pause fractions.
  Undefined interval metrics are serialized as null rather than zero.
- Added a strict EPSC/IPSC CSV event importer and summary interface. It keeps
  animal/cell identity and measured receptor labels without assigning pathway
  origin. No real event file has been imported in this round.
- Added animal-level split enforcement for `train`, `calibration`, `held_out`
  and `final_confirmatory`, preventing cell/event-level leakage across splits.
- Added route-control runner and receipt for `sham`, `direct_lcn`,
  `sensory_auditory` and `off_focus` under one scaffold. In the current
  synthetic 20 ms run, direct_lcn changed total spikes by +2 while the two
  control routes changed total spikes by 0. These are route-plumbing outputs,
  not mechanism evidence.
- Numerical audit found and fixed partial-block overdelivery when the on-window
  is shorter than the 0.5 ms exchange block. TUS weights now scale by exact
  block/on-window overlap. The corrected audit is in
  `numerical_audit_receipt.json`, and pre-fix receipts are retained with the
  `_pre_overlap_fix_20261219` suffix.
- Five-seed numerical sensitivity audit is stored in
  `multiseed_audit_receipt.json`. It is explicitly marked as numerical
  replication and is not used as animal-level uncertainty.
- Added a measured body-trace CSV contract for future balance-beam and gait
  data. It summarizes trajectories without claiming a neural-to-body causal
  generator. Body traces also receive animal-level split enforcement.

## Engineering acceptance

- Dynamic backend inventory: 2,576 cells, 50 pathways, 70,876 generated edges.
- Manifest inventory: 2,576 cells, 50 pathways in the dynamic backend, and 46,540 registered core edges.
- Targeted test set: 39 passed, including the four-state exchange, route
  control, exposure validation and override
  validation tests.
- Four conditions `H_sham`, `D_sham`, `H_TUS`, `D_TUS` completed 20 ms smoke runs at `dt=0.1 ms` with strict mode enabled.
- Time-step smoke runs at `dt=0.1`, `0.05`, and `0.025 ms` were recorded in `smoke_receipts.json`.
- A synthetic four-state exchange receipt is recorded in
  `mechanism_exchange_receipt.json`.
- The four-condition runner is reproducible with
  `PYTHONPATH=src python3 scripts/research/run_full_network_rebuild_smoke.py
  --output <receipt.json>`.
- An explicit, synthetic `hypothesis` disease profile smoke receipt is recorded
  in `hypothesis_profile_receipts.json`. The default `SCA_unspecified` path is
  intentionally neutral until subtype- and age-matched measurements exist.
- Relative to the `0.025 ms` run, the delivered alpha-area changed by at most
  0.529% across the tested time steps after envelope correction. Spike counts differed by at most seven
  events over the 20 ms engineering window. This is a numerical smoke result,
  not a biological stability claim.
- Strict mode now checks cell count, pathway count, registered core edge count,
  and the ordered source/target/edge-count contract for the registered core.
- Re-ran the manifest/backend contract independently after the latest changes.
  Cell count, pathway count, registered edge count, ordered core contract and
  all source/target pairs passed. Receipt is
  `manifest_backend_consistency_receipt.json`.
- Inventoried the uploaded ultrasound workbook and raw files without changing
  them. The three workbook sheets contain labelled mV output tables and
  skull-attenuation measurements, but no Pa calibration, temperature record or
  cellular transfer function. Receipt is
  `ultrasound_parameter_inventory_receipt.json`.
- Clarified TUS envelope bookkeeping by adding `tus_active_time_fraction`, a
  true 0--1 fraction of elapsed simulation time. The legacy
  `tus_active_fraction` field is retained for compatibility and represents
  effective active integration blocks. Smoke and numerical receipts were
  regenerated, with pre-change copies retained under the
  `_pre_time_fraction_fix_20261219` suffix.
- Ran zero-input and extreme synthetic TUS fault injections. Zero gain exactly
  matched the sham spike count and all tested extreme cases completed with
  finite terminal doses and canonical scaffold identity. The extreme outputs
  are retained as robustness diagnostics only, not as dose or efficacy claims.
  Receipt is `numerical_fault_injection_receipt.json`.
- Ran a multi-animal adversarial split check for both synaptic events and body
  traces. Each animal remained in exactly one split and all three synthetic
  animals were retained. Receipt is `animal_split_adversarial_receipt.json`.
- Loaded the existing measured-field receipt through the executable prior
  loader and revalidated its frequency, mV ranges and skull attenuation factor.
  The prior loads successfully while pressure and cellular transfer claims stay
  blocked. Receipt is `ultrasound_prior_load_receipt.json`.
- Repaired the smoke diagnostic plotting path. The plotter now accepts the
  current object-form receipt, and the smoke runner records `dt_ms` and
  `exchange_ms` per row. Rebuilt the 0.1, 0.05 and 0.025 ms diagnostic figure
  in both PNG and SVG formats. The prior incompatible receipt is retained as
  `smoke_receipts_pre_figure_schema_fix_20261219.json`.
- Ran a strict JSON parse over all 26 current audit receipts. One historical
  mechanism multi-seed receipt contained non-standard `NaN` values, so it was
  rewritten with JSON `null` for undefined metrics. The full receipt directory
  now passes strict parsing with no non-standard constants.
- Generated `receipt_index.json` with SHA-256 hashes for the current audit
  materials and an explicit note that the raw ultrasound attachment directory
  remains untracked.
- TUS smoke injection now follows the supplied PRF and duty-cycle envelope and
  applies the exposure only to its declared target population. The 20 ms,
  1 kHz, 50% duty smoke run therefore reports 20 active blocks.
- The registered `IO_L -> IO_L` edge set is now represented explicitly with a
  zero functional conductance pending calibration. Strict mode reports and
  checks 46,540 registered core edges, 50 pathways and 70,876 generated edges.
- The static manifest was updated to match the executable 50-pathway scaffold,
  and scaffold-only cell counts and pathway registrations are labelled
  `engineering` rather than `literature`.

## Evidence boundary

These are engineering smoke tests. They do not validate mouse cell counts, SCA biology, ultrasound cellular mechanisms, or behavioral efficacy. The disease profile remains `SCA_unspecified`. The ultrasound smoke exposure uses an explicitly synthetic pressure and gain only to test route plumbing. The uploaded ultrasound receipt is a measured field prior and is not converted from mV to Pa.

The neutral default disease path produces the same numerical condition as the
healthy path by design. A separate hypothesis-labelled profile demonstrates
that pathway and intrinsic overrides can produce a disease-state run without
changing the scaffold. It must not be read as an SCA phenotype estimate.

Receipts now label neutral disease runs as `unparameterized_neutral` and
`engineering_unparameterized_disease`. This prevents a D condition with no
subtype data from being mistaken for a validated disease phenotype.

The behavior field remains an output contract. Without an external
`input_provider` and recorded behavior events, receipts correctly report an
incomplete behavior result. No muscle, body, contact or kinematic solver is
claimed by this branch.

The mechanism exchange uses synthetic pathway and intrinsic overrides to verify
the decomposition algebra. Its `delta_input`, `delta_intrinsic` and
`interaction` values are not estimates of biological contributions.

## Failed or unavailable checks

The full-network wildcard collection was rerun with `PYTHONPATH=.:src`. The
39 tests in the current rebuild acceptance set passed separately. Three legacy timing
tests were collected but could not run because their historical scaffold and
result assets are absent from this isolated branch:

- `results/open_data_dn_tus_hypothesis_v1/.../input_scaffold.hdf5`
- `results/full_network_timing_v1/full_network_timing_result.json`

These failures are retained as an unavailable historical-evidence gate. They
are not counted as failures of the new scaffold, and the historical tests were
not modified.

The repository-wide pytest invocation was not executable in the current Python
3.9 environment. Collection still fails in unrelated legacy modules that use
Python 3.10 union-type syntax, and some repository-wide evidence tests require
optional `pypdf` and `nibabel` packages. PyYAML was installed for this check.
The targeted full-network tests remain the valid acceptance set for this
change. No failed run was deleted.

## Next gate

Before biological claims or dose optimization, add subtype- and age-matched animal electrophysiology, pressure-calibrated acoustic field data, temperature records, direct/sensory/off-focus controls, an independently implemented numerical solver check, and animal-level held-out validation. Until then the branch remains an engineering reconstruction with hypothesis-labelled disease and TUS transfer functions.

## Latest execution cycle

At 2026-12-19 10:06 UTC, the current rebuild acceptance set is 39 passed tests.
The latest indexed branch commit is recorded in `receipt_index.json`. The only
untracked material is the preserved raw ultrasound attachment directory, which
has not been staged or modified. No original repository files, historical
results or synchronization settings were overwritten.

## 第二轮 G0 版本、旧数据与反例

- 2026-12-19 21:46 UTC，基线 2bbb5901。已复核 32 项旧哈希，并按原字节保存将更新的审查文件于 cycle_02/initial。判据见 cycle_02/protocol.md。后续操作限定在独立 worktree，不改动原仓库或同步设置。
- 使用本机项目环境 /root/.cache/dn-sca-tus-arm64/bin/python 3.10.12，PYTHONPATH=.:src，OPENBLAS_NUM_THREADS=1。执行 scripts/research/check_archived_network_timing.py --source-root /root/work/DN_SCA_TUS_open_source --output research/full_network_rebuild_20261219/cycle_02/checks/legacy_timing.json，并执行 python -m pytest -q tests/unit/test_full_network_timing*.py。12 份归档索引的哈希和文件大小核对后，复制到隔离树下的忽略目录。历史测试 4 通过，旧的 3 项失败记录保留。原符号判据仍失败。
- 独立从 inc 侧地址与原始十份模拟尖峰矩阵复算，共 954,502 个触发，4,500 个基线跨越左边界，5,689 个能在响应开始前满足阈值。检查结果与历史十次计数、效应、区间吻合。该结果不能用于校准新图。HDF5 探查第一次使用 in 键失败，查明应为 inc。
- 本轮反例用 python -m pytest -q tests/unit/test_full_network_contract.py --tb=short。10 项预期失败见 cycle_02/logs/contract_before.txt，缩小复现见 contract_minimal_before.txt。严格模式放过保持总数的改动，机制路径另建后端；修改 Lat_E_L 初值还改变了未指定的随机偏置。下一步核查 20 条 BSB 通路、30 条工程通路及配对初始化。

### 2026-12-20 01:21 UTC · 第 2 轮接续，固化修复前状态

- 分支 codex/full-network-rebuild-20261219，起点 01681125。独立工作树中的 v2 草稿、波形和动物登记接口仍未验收。3 个独立复核进程因平台用量中断，保留其代码和原始记录。使用 Python 3.10.12，PYTHONPATH=.:src，单线程数值库。
- 已读 cycle_02/protocol.md 和 solver、cohort、replay 的事前判据。执行 python -m pytest -q tests/unit/test_full_network_contract.py tests/unit/test_full_network_runner.py tests/unit/test_full_network_spec.py，5 失败、21 通过，见 cycle_02/logs/v2_draft_before_backend.txt。保留初始 10 失败版本。独立求解器旧版 A/B/C 通过，D 为 13 项失败。
- 执行 python scripts/research/audit_network_delivery.py --output research/full_network_rebuild_20261219/cycle_02/checks/delivery_before.json，种子 20261219，10 ms，步长 0.1 ms。六组中仅零增益通过，首个 50% 夹具在四种块长下单细胞累计峰值为 0.25、0.05、0.025、0.0125 nS，零压力仍入队。工程单位按 cycle_02/timing_contract.md。未更改原始物理测量。先修连接和随机数合同，再修投递。

### 2026-12-20 01:26 UTC · 图、时钟和投递

- 基于 d320ee12，在结构种子 20261219 固定配对，计算种子单独控制初始抽样和 IO。旧版本多种子会同时改变结构。v2 清单绑定 22 群实际方程、全通路地址与选择掩模。默认入口、兼容 strict=False 和交换均须验证。显式假设不能升级成实测资料。
- 原始 HDF5 两侧的独立复核脚本为 scripts/research/audit_network_graph.py，参数 --output research/full_network_rebuild_20261219/cycle_02/checks/bsb_addresses.json。20 组逐对一致。29 个原有自连接与 448 个零权重 IO 自群地址原样保留。Golgi 未接收网络输入。网络中的 MF→PC 简化通路和颗粒细胞中继可能重复计入相同驱动，待独立消融。
- 执行 python scripts/research/independent_network_solver.py --source WORKTREE --assays ABCD --output research/full_network_rebuild_20261219/solver/repaired_ABCD.json，独立 ODE 和离散求解、错误投递与不应期拒绝均通过。独立算法共享导出的图和初态。改动之后须按源码摘要区分验证对象。
- 按 timing_contract.md 将每步已完成开通时长乘以合成峰值系数，0.5 ms 仅用于兼容原默认累计量。python scripts/research/audit_network_delivery.py --output research/full_network_rebuild_20261219/cycle_02/checks/delivery_repaired.json 的六组 24 个条件通过，固定步长下逐次注入、尖峰、Lat→VL 终末读数均与块长无关。末刻事件只计排队。该读数不能解释为声学剂量。
- python -m pytest -q tests/unit/test_full_network_{spec,runner,mechanism,route_controls,contract,independent_solver}.py 为 38 项通过，另行执行 tests/unit/test_full_network_{contract,delivery}.py 为 44 项通过，两组有重叠。原日志保持在 cycle_02/logs。下一项是分群端点、短窗不可估计情况和真实输入接口。

### 2026-12-20 01:27 UTC · 第二版四条件复算

- 执行 python scripts/research/audit_network_smoke_v2.py --output research/full_network_rebuild_20261219/cycle_02/smoke_v2，版本 9e8261e6。主种子 20261219，补查种子 1–5 的固定图。逐尖峰 NPZ、读数和独立校验文件见该目录，刷新顶层 backend_inventory.json 与 smoke_receipts.json 之前确认旧版字节已由 cycle_02/initial 保存。
- 20 ms 条件对中 H 和 D 逐事件一致。0.1、0.05、0.025 ms 的无刺激计数为 1548、1539、1540，合成输入为 1550、1542、1543，差值随步长变化。无动物、无压力校准、无行为结果。小窗不能用于判定异常或回移。新增检查见 cycle_02/physiology_protocol.md。

### 2026-12-20 01:31 UTC · 细胞与分群统计

- 基于 19424011。新增回归测试首次出现 11 项失败，涉及短窗误报无暂停、分母缺失、静默接受异常事件、交换输入中内在参数被丢弃。修复后执行 python -m pytest -q tests/unit/test_full_network_{endpoints,mechanism,delivery}.py，共 24 通过，见 cycle_02/logs/endpoints_before.txt 和 endpoints_after.txt。新增两项共同分母和缺失传播用例待总回归。
- cell_endpoints 按全体 GID 在 (start,stop] 汇总。每个状态可估计子集、跨状态共同子集及 ID 摘要分别输出。长暂停指完整 ISI >100 ms，短窗给缺失。主诊断群为 Lat_E_L。多种子、步长、路径、空对照和分析窗已在 cycle_02/physiology_protocol.md 登记，先执行原始输出保存，再执行独立复算。

### 2026-12-20 01:35 UTC · 四状态和长启动窗

- efad7e18。python scripts/research/audit_network_population.py --output research/full_network_rebuild_20261219/cycle_02/population_v2 完成 21 组、84 次运行。python scripts/research/check_network_population.py --input research/full_network_rebuild_20261219/cycle_02/population_v2 --output research/full_network_rebuild_20261219/cycle_02/checks/population_independent.json 独立读取逐尖峰，2,740,864 个单元指标值中最大差 4.45e-16 以内，未见分母或缺失不一致。顶层 mechanism_exchange_receipt.json 指向相同字节的 500 ms 无声学 PC × 偏置夹具，旧复合夹具保留在 cycle_02/initial。对照结果见 population_v2/populations.csv 与 contrasts.csv。
- (100,500] ms 的中性 Lat_E_L 假刺激在五个种子中仅 0、5、1、8、6 个单元有可估计 CV，故登记事后诊断 cycle_02/lat_silence_protocol.md。python scripts/research/diagnose_network_silence.py --output research/full_network_rebuild_20261219/cycle_02/lat_v2 --reference research/full_network_rebuild_20261219/cycle_02/population_v2 完成 33 次观测，保留所有短窗，七个运行的头 500 ms 和前批次逐事件一致。
- (2000,5000] ms 假刺激五个种子的 Lat_E_L 频率为 35.25–44.14 Hz，CV 可用 224–225/225。首种子 (1000,2000] ms 的完整图为 38.37 Hz，单独移除 MF 慢通路为 0，移除 PC→Lat_E 为 76.48，全部外侧核兴奋性单元传入断开为 34.58。局部 IN 与 PC 并非同一来源。敏感性只属于该工程实现，回路反馈和统计窗口均有影响。下一步核对慢输入的实现与历史来源，隔离 F–I 及延迟起始输入。

### 2026-12-20 01:39 UTC · 第三轮，NEST、隔离 F–I 和电导观测器

- 版本 969dafe8 后按 cycle_03/protocol.md。python scripts/research/verify_network_release.py --output research/full_network_rebuild_20261219/cycle_03/nest_release ，19 条化学通路的历史读回字段无差异，两次固定刺激时间序列的真实 NEST 3.9.0 权重记录和独立资源递推最大差 3.56e-15 以内。IO 电连接由原历史 0.15 变为工程零权重，未进行电耦合等效。NEST 只核对突触，不核对全脑电生理。
- 加入可选电流及端口观测后，执行 python scripts/research/independent_network_solver.py --source WORKTREE --assays ABCD --output research/full_network_rebuild_20261219/cycle_03/checks/native_ABCD.json ，通过，独立求解器轨迹 NPZ 与第二轮完全同哈希。python scripts/research/audit_network_fi.py --output research/full_network_rebuild_20261219/cycle_03/fi ，11,010 个细胞条件与离散递推闭式解全部一致。连续 ODE 对 0.1、0.05、0.025 ms 的计数差异分别有 210、106、50 个单元条件，最多 1 个尖峰。没有动物测量。
- 原生端口观察器新增同格合并、跨窗尾迹和错误电流测试 3 项通过；第三轮 65 项核心回归通过。下一步按端口从第二轮逐尖峰独立恢复真实到达和电导，检查 EX 中的合成输入和慢分量。

### 2026-12-20 01:41 UTC · 端口重算和显式刺激起止

- 在 aa714f55 首次执行 scripts/research/audit_network_ports.py --output research/full_network_rebuild_20261219/cycle_03/ports，文件名 dt0.1_T500 的小数被 Path.with_suffix 误截。失败见 cycle_03/logs/ports.txt，保留目录。修复拼接后用 --output research/full_network_rebuild_20261219/cycle_03/ports_02 重跑。16 个状态全部逐尖峰、终末读数一致，实际消费的每格峰值计数、时间矩、电导面积与独立递推相符。第二轮存档的 5 s 主种子慢通路跨 5 个窗口的最大归一化差约 1.04e−13，见 ports_02/long_lat.csv。顶层机制收据同步到含端口端点的 PC × 偏置交换，前版保存在 cycle_02/population_v2。
- 首 100 ms 慢电导均值为 0，100–500 ms 为 0.429 nS，2–5 s 达 2.218 nS。该通路与启动时间的关联需要进一步用共同历史检查。EX 包含外源工程投递，等效钳制电荷只作单位检查，不能冒充实测 EPSC 或 IPSC。
- 先用八个新测试复现起止窗口接口的缺失，再加入 onset_ms 和 stop_ms 与分数边界，旧接口默认从零时刻覆盖全程。运行 python -m pytest -q tests/unit/test_full_network_{exposure_window,delivery,spec,route_controls}.py，30 项通过，失败和复测存于 cycle_03/logs/window_*。下一步运行延后开始的同历史比较。

### 2026-12-20 01:46 UTC · 显式历史与电流重放

- db73c2b6。python scripts/research/audit_network_history.py --output research/full_network_rebuild_20261219/cycle_03/history 共 7 个种子与步长组合，各 4 条件，另做零增益及三个不同块长。各次刺激前 2 秒与冻结轨迹逐事件一致，未刺激轨迹完整匹配。合成 EX 输入只在 [2,2.5) 秒开启。刺激期与刺激后读数见 history/contrasts.csv。主种子暂停比例变化在最小步长变号，停止后 0.5 s 的 CV 和 Hz 差在不同种子间变号。不能外推持续性效应。
- 电流 CSV 加载、合成事件触发及单细胞注入继承 replay/preregistration.md。失败 3 项见 cycle_03/logs/replay_before.txt。已补主登记表身份、整表先查权限、证据冲突、重复事件、时钟窗口及原始哈希。95% 置信区间和动物推断均未执行。python -m pytest -q tests/unit/test_full_network_{replay,synaptic,cohort,port_observer,mechanism}.py 首次通过 94 项，含模拟元数据拒绝试验。未导入实验动物记录。
- python scripts/research/audit_network_replay.py --output research/full_network_rebuild_20261219/replay/run_01，种子 20261219。24 个电荷与采样网格比较、12 个反例、峰值和波形叠加、等事件数置乱和有限窗等电荷、三个步长膜解、一个独立目标的电流×偏置交换均通过。电流和电导不共用输入通道，未声称细胞来源。后续需查实验文件授权、数据使用及不确定性。

### 2026-12-20 01:52 UTC · 第四轮，默认中性与亚型资料

- 登记 1577b93e。运行 python scripts/research/independent_network_solver.py --source WORKTREE --assays ABCD --output research/full_network_rebuild_20261219/cycle_04/checks/replay_ABCD.json，波形电荷记录后的 ABCD 均通过。轨迹与 cycle_03/checks/native_ABCD.npz 逐字节相同。
- python scripts/research/audit_network_disease.py --output research/full_network_rebuild_20261219/cycle_04/disease_before --only-probe 的 13 项中 11 项不达标，包括标签、字典漂移与零权重 IO 化学激活。保持权重原值与四条件不变，改为冻结命名假说、拒绝隐藏覆盖、隔离历史入口。去掉 --only-probe 并改输出为 cycle_04/disease_01 后，28 项均通过，含 20261219、dt=0.1、块 0.5、20 ms 对照。86 项既有回归通过。
- python scripts/research/audit_subtype_intake.py --output research/full_network_rebuild_20261219/cycle_04/intake_01 的 23 个合成错误样例均拒绝，python -m pytest -q tests/unit/test_full_network_disease.py 共 29 项通过。未导入动物，输入资料无自动生效入口。下一项为实测电压表与四路线辨识。格式校验仍无法证明登记内容真实，原始凭据与盲法需独立保管。

### 2026-12-20 01:57 UTC · 实测材料、四路线和逐事件反算

- 59e601ff → a70e5f58。载入器原来允许重写单位、频率和证据标签。11 项未通过保存在 cycle_04/logs/field_before.txt，改为按既有收据摘要绑定后 41 项声学和定时回归通过。时空摘要包含神经步长、EX 目标地址及逐时刻峰值。旧计时哈希保留。引用的是元数据，不生成声压。
- 审查脚本的 XLS 依赖为临时目录安装的 xlrd==2.0.2。python scripts/research/audit_network_field.py --archive <原始压缩包> --output research/full_network_rebuild_20261219/cycle_04/field_01 复核所有原件和工作表，图像信息与回读局限见 cycle_04/field_observations.md。两张截图的时序采用有条件算术核验，6 种时钟与起点的零增益测试均得到 300 个脉冲、150 ms 开通。实测电压和截图不作神经驱动力。
- python scripts/research/audit_network_routes.py --output research/full_network_rebuild_20261219/cycle_04/routes_01 执行 50 次连续 3 s 轨迹，5 种子、10 夹具、dt 0.1 ms、块 0.5 ms。python scripts/research/check_network_routes.py --input research/full_network_rebuild_20261219/cycle_04/routes_01 --output research/full_network_rebuild_20261219/cycle_04/routes_independent_01 独立重算 2,300 行分群摘要、10,350 行配对差，23,763 项连续量差值最大 2.85e−14 以内。无省略反例。下一项为分区、封存以及动物统计单位的对抗测试。

### 2026-12-20 02:03 UTC · 收据单位纠偏与独立审查

- 交叉核查发现历史字段 tus_active_fraction 载入的实际是 effective_blocks。8 项不同块长与零增益用例全部失败，见 cycle_04/logs/fraction_before.txt。新增 gate-and-scheduled-drive/2，tus_active_fraction 与 tus_active_time_fraction 使用开通毫秒除以总毫秒。旧数值由 tus_effective_blocks 保存，positive_drive_time_fraction 和 positive_drive_blocks 另计正增益非零驱动，末时间步待消费状态仍单独列示。单测保留对等效块数 1.0 的原断言，新增比例 0.5 的独立断言。
- python -m pytest -q tests/unit/test_full_network_{gate_units,field_prior,runner,spec,exposure_window,delivery,route_controls}.py 共 53 项通过。python scripts/research/audit_full_network_numerics.py --output research/full_network_rebuild_20261219/cycle_04/checks/gate_units_02.json，三步长主条件和四种门控均已重跑。旧路线快照和图表另行标明历史语义。
- 第五轮前已保存独立生统复核脚本和结果于 cycle_05/animal_peer。默认图外侧核至后足的有向可达数为零，主代理以稀疏图最短路另算。行为接口将分离可观测数据与网络预测。

### 2026-12-20 02:07 UTC · 原件与电流、事件逐项核对

- 39bca211。真实或公开样本新增 unit_id，突触记录另有 EPSC/IPSC component，同一鼠、同一模态、同一统计单元、同一输入类型不能重复登记。必须先汇总技术重复。拒绝将体模作为动物材料。既有动物标签夹具原来先从文件计算再自行登记摘要，严格入口下 1 项迁移失败，保留于 cycle_05/logs/provenance_migration.txt。已改为读前登记原件，旧路径加入拒绝断言。七列表例改标 synthetic，公开近邻首次加入有登记和无登记的正反测试。
- python -m pytest -q tests/unit/test_full_network_{origin,replay,synaptic,disease,cohort}.py 137 项通过，含双换数组与摘要、记录号、细胞、受体、原件改动、重复匿名标识、未分类导出及留出前置封锁。python scripts/research/audit_network_replay.py --output research/full_network_rebuild_20261219/cycle_05/replay_02 和 audit_subtype_intake.py --output research/full_network_rebuild_20261219/cycle_05/intake_02 重跑通过。合成重放与独立电荷计算最大差 7.11e−15 pA。受体列进一步与资料约束配对。下一步校验全队列冻结、存档与一次性揭盲。

### 2026-12-20 02:08 UTC · 路线独立反方检查

- 独立角色以 dbb41501 存档复算，材料与可重建差异保存在 cycle_04/route_peer。check_01 的 CV 矩公式错误未通过，按定义修正后 check_02、check_03 全字段通过，46 项专项测试记录见 tests_02.log。旧版初筛器放过了重建索引后多项标签冲突的样例。旧文件保留用于复现，后续以 verify_route_archive.py 及 check_03 为历史验收依据。主代理复核 23 个文件摘要。单细胞 EX 峰值之和相同不代表全群输入相同，后续匹配群体峰值和电导面积。

### 2026-12-20 02:11 UTC · 双分区封存和统计单位

- f6c20ed8。新增 13 项故障测试首次有 11 项不达标，已保存在 cycle_05/logs/holdout_before.txt。现按所登记的留出分区全集共同冻结，模型、终点、开发记录和预处理共用一个账本协议。每个分区在读取前独占核销。另设独立保管命名空间。单一目录不能抵御任意复制和删改，真实情况须依赖外部托管。python -m pytest -q tests/unit/test_full_network_{cohort,holdout_access}.py，含跨目录与并发共 70 项通过。
- python scripts/research/audit_network_cohort.py --output research/full_network_rebuild_20261219/cycle_05/ledger_01 只调用两个顺序正确的惰性读取器，其他拒绝均在之前。预设合成 5 鼠标识中合格 2，等权 MAE 1，细胞混池反例 8。四条件和两批次的 256 种组合与独立秩检验无差异，175 缺组、67 连通、14 在条件齐全时批次混杂。下一轮在同一账本上接入盲态特征和冻结测量窗。

### 2026-12-20 02:19 UTC · 封存的自发尖峰与同一批事件独立复算

- 4b1639cb → fe6dba08 → 70c6d5c8。恢复时 151 项测试中 1 项报告冲突，复核原件摘要重复与细胞独立单元重复均真实存在。修复前 66 项定向测试有 10 项不符合预期，其中 7 项涉及模板未携带必需元数据、2 项涉及报错先后、1 项混合制备没有硬拒绝。保留 cycle_05/logs/spike_compat.txt、spike_before.txt 和各版代码。现在分别报告冲突，冻前拒绝混合制备，自发放电文件绑定独立原始摘要、检测流程、完整时长、采样率和 ms 时间单位。版本 animal-freeze/3 不自动迁移旧冻结资料。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{measurements,cohort,holdout_access,origin,replay,synaptic,disease}.py --tb=short 共 203 项通过，见 spike_after.txt。
- 执行 python scripts/research/audit_network_cohort.py --output research/full_network_rebuild_20261219/cycle_05/ledger_02，两个惰性读取器仍按序调用，批次和条件 256 种模式与矩阵秩核验完全相符。python scripts/research/audit_network_measurements.py --output research/full_network_rebuild_20261219/cycle_05/spike_01 将 8 个时刻的 256 种子集在单次揭盲中与网络评分和独立整数公式核对。无随机种子。1280 个三方读数最大绝对差 4.45e−16 以内。只测已检测的合成时间，未验证原始检测质量。下一步限制条件输入，核对匿名输出和冻结版本。

### 2026-12-20 02:29 UTC · 条件特征、双盲码核对与全网回归

- 47b76a3e → 68fd14ad → 0671dc04 → 21091aa9。旧接口接受任意输入摘要和组间冻结期间的首份预测替换，见 cycle_05/logs/link_before.txt。逐分区独立锁定后联合封存。输入和结局错配路径两例均在报错前读取了错误文件，见 conditional_before.txt。改为事先登记路径、设备与文件标识，比对后只读打开，复检文件和内容。双分区及测量 181 项通过。只用合成，非外部托管。
- 独立交叉审查见 cycle_05/cohort_peer2。初次手动查摘要的目录有误，改在 baseline 执行。bash research/full_network_rebuild_20261219/cycle_05/cohort_peer2/rebuild_check.sh 从 68fd14ad 重建，8、33、4 组结果与独立审查存档完全一致。收包前对调映射、漏计细胞、样本时钟和无效事件 CV 等错误得到复现。路径测试通过 3 项，另有 15 项未达到新标准。发包时另存有随机盐的映射摘要，模态和独立单元、样本时钟、IEI 样本 CV 可行域、事件数均纳入检查。199 项通过。边界检查再有 2 项失败，改用十进制时间并传递算法未核验标志后 285 项通过。错误案例见 logs/roster_before.txt、decimal_before.txt。模板说明见 models/full_network/animal_data_templates/README.md。
- 从 21091aa9 实跑 python scripts/research/audit_network_cohort.py、audit_network_measurements.py、audit_network_conditional.py，各加 --output research/full_network_rebuild_20261219/cycle_05/ 下 ledger_03、spike_02、conditional_02 的对应路径。均通过。合成算术测试种子字段 20261219，合成评分 4 与 8，盲码与原件位置相关哈希随重跑变化，严禁视为动物预测结果。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network*.py --tb=short 共 452 项通过。已知本地控制不能证实实际执行、跨保管根重复、原始实验真实性与盲法。
- bash research/full_network_rebuild_20261219/cycle_04/drive_peer2/rebuild_check.sh 第一次漏导 protocol.md，保留 logs/drive_peer2_01.txt。补齐后 150 个条目校验通过，144 项主检查及单对双脉冲反例重算逐字节一致。未将工程倍率作为物理参数。下一项为时钟和后足结构。

### 2026-12-20 02:33 UTC · 实例参数和运动通路硬核验

- 55615311 → 0217e69f。原检查接受 19 项参数、储存、肌群等故障和 4 个种子的未声明覆盖。在 C 接口保留实际数组，核对原地址、形状和类型。独立向量法逐单元重建 13 列，核对 33,488 个值及四肢肌群。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{cell_contract,contract,disease,runner,mechanism}.py --tb=short 95 项通过，见 cycle_06/logs/cells_before.txt、cells_after.txt。python scripts/research/audit_network_graph.py --output research/full_network_rebuild_20261219/cycle_06/graph_01.json 复算原始 HDF5，20 条核心路径、46540 对地址均一致；29 自连接及 448 零权重地址保留。
- 0217e69f。python scripts/research/audit_network_motor_paths.py --output research/full_network_rebuild_20261219/cycle_06/motor_paths_01。稀疏最短路径与独立遍历相符，种子 5、20261219、20261220，各完整图与两处单独切断，偏置合成夹具 185、250 pA，500 ms，dt=0.1，块 0.5。18 次运行的 562 项程序判据通过。完整图左前 MN 有 529、516、515 个不匹配的时刻与 GID 组合，左右后足与右前各为 0。任一切断后全部 MN 差为 0。保留原图，限制行为解释。下一项为输入采样与运动端口逐块核对。

### 2026-12-20 02:38 UTC · 时间采样与运动事件交接

- b224fc32 → 84d0040a。首轮 12 项故障未拦住，第二轮单测对漏采负对照的 MN 额外非零要求和事前保留零记录相冲突，实际核查 20 ms 三条件为 30、30、0，按事后回归保留精确值及旧失败。文件见 cycle_06/logs/clock_{before,after,first_spike,after_02}.txt。修改运动计数按块核对，包括每个 GID，记录归一化指令神经步展开摘要，提供严格的整块交接与待发记录。71 项通过。
- python scripts/research/audit_network_motor_clock.py --output research/full_network_rebuild_20261219/cycle_06/clock_01。20261219，40 ms，dt 0.1、0.05、0.025 ms，交换 0.1、0.5、1、2 ms，各含逐步指令、左端持有、逐步及波形和合成分数刺激。36 次共 406 项通过。默认时钟曾漏采，见 logs/clock_default_before.txt，改成 neural_step 后 24 项专测通过。旧诊断脚本显式 exchange_hold，重复至 clock_02 和 motor_paths_02 共 55 个 NPZ 同哈希，见 logs/clock_repro.txt。0.1 ms 神经步下逐步指令 40 ms 总开通 12 ms、MN 97 个尖峰，旧 0.5 ms 保持漏采全部、MN 1 个。不同 dt 结果仍有差别。下一项是平衡木试次、缺失、登记和轨迹。

### 2026-12-20 02:43 UTC · 外部行为与仿真输出隔离

- 基于 db8fef56。独立审查发现同样的尖峰仅凭另附事件就从未完成改为完成。先加 16 个反例全部失败，改为主运行器拒绝外部事件。缺测保留 incomplete=true、valid_steps=0，其他未观察到的计数留空，匿名事件不作后足分母。开始于 10 s、完成于 14 s 的过梁时间修正为 4 s。
- python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{behavior,spec,runner}.py --tb=short。第一次复测 32 项通过，增加非法标签后 37 项通过。见 cycle_06/logs/behavior_{before,after,typed}.txt。下一项先核验神经步实际完结与掩码数据，再接入按分配试次登记的平衡木标注和轨迹。未引入动物、机体或肌肉参数。

### 2026-12-20 02:50 UTC · 切换后接续

- 核对分支 codex/full-network-rebuild-20261219、HEAD abeb18e7 和进程，未发现本任务在途的模拟或测试。切换时保留的 cycle_06/motor_peer 与 logs/motor_peer_01.txt 已完成。此前在固定的 84d0040a 上用 bash reproduce.sh 重建，通过 46 项旧测试及 7 组 JSON 比对，包含注入的失配。未重跑。两个原审查任务已按原标识唤回，沿用原缓存。未触碰实测原件。
- 独立程序定位到 C 端与 Python 声明可脱节，另有纯抑制高电导伪尖峰和非整数恒电流记账失败。先按已登记的第六轮方案检查原生核验，再检验数值方案。已见的注入结果仅供回归，不能指认默认运行实际发生过同样故障。

### 2026-12-20 02:54 UTC · 原生初态及全程实执行核验

- 973cfa82 → 03ef1616 → 63f06cf3。36 项新故障首先全部未达标准。复测指令 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{native,cell_contract,contract,motor_clock,runner,disease,delivery,port_observer}.py --tb=short，163 项通过。加测单源不可达与上游晚到，1 项通过。见 cycle_06/logs/native_{before,after_01,parent}.txt。已判断 C 实持的地址、派生表、初始状态和每个调用的输入、时钟及导出事件。逐神经步指令计数另检查单步时间，块计数的分辨率明确保留。
- python scripts/research/audit_network_motor_clock.py --output research/full_network_rebuild_20261219/cycle_06/clock_03，36 夹具、406 项通过。python scripts/research/audit_network_motor_paths.py --output research/full_network_rebuild_20261219/cycle_06/motor_paths_03，18 轨迹、589 项通过。沿用 protocol.md 的种子、时钟和偏置。55 份 NPZ 与各自 _02 同哈希，54 份主回执另核对实际 tick 和缺测，见 logs/native_archive_match.txt。新计时下界与独立脚本一致。下一项是纯抑制数值伪放电、分析窗和电流重放。

### 2026-12-20 03:00 UTC · 膜积分与观察窗

- 1c7ee01f → f272300f → a05ae7d3 → 838def60 → 5bdc005e。两份独立审查归档于 cycle_07/solver_peer、synaptic_peer。123 份旧缓存已压缩并逐份核对，见 solver_peer_cache.json 和同名 ZIP。三枚种子均为工程背景。14 项新增检查在原实现未达标，见 logs/solver_before.txt。受保护 Euler 保留参数、采样与合规步进，hG/C 大于 1 直接拒绝。指数中点为另一个显式可选方法。窗口读出单独累加，保留 α 尾部。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{integration,native,cell_contract,runner,mechanism,delivery,port_observer}.py --tb=short 共 94 项通过，另有 2 项边界脉冲测试通过。
- python scripts/research/independent_network_solver.py --source WORKTREE --assays ABCD --output research/full_network_rebuild_20261219/cycle_07/checks/guarded_ABCD.json，A–D 均通过，NPZ 与 cycle_03/checks/native_ABCD.npz 同摘要。python scripts/research/audit_network_integrators.py pressure --output research/full_network_rebuild_20261219/cycle_07/pressure_01 运行 8 个单细胞压力轨迹和 16 个网络对照后，汇总序列化失败，见 logs/pressure_01.txt。修复 NumPy 布尔类型并分例保存，增加独立导出测试。
- 使用 python scripts/research/check_network_pressure.py --source research/full_network_rebuild_20261219/cycle_07/pressure_01 --log research/full_network_rebuild_20261219/cycle_07/logs/pressure_01.txt --output research/full_network_rebuild_20261219/cycle_07/pressure_check_01 离线核对，未重复模拟。25 项通过，2 次预设中止。原失败批次缺失的两个中止状态的完整内部计数未补造。python scripts/research/audit_network_integrators.py exchange --output research/full_network_rebuild_20261219/cycle_07/exchange_01 已完成，40 条指数中点轨迹及 4 条 Euler 时间窗对照。下一项为逐事件重算、跨时钟共同细胞与方向性。

### 2026-12-20 03:04 UTC · 固定分母方向检查与图

- 9566c145 → 7ed61f25 → b08e9749。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_refinement.py --tb=short 共 14 项通过。python scripts/research/check_network_integrators.py --input research/full_network_rebuild_20261219/cycle_07/exchange_01 --output research/full_network_rebuild_20261219/cycle_07/integrators_check_01 从存档复算 40 份旧 Euler、40 份指数中点及 4 份受保护 Euler 对照。54096 个读数与差值最大缩放误差 4.45e−16 以内，84 条投射轨迹 9.05e−15 以内。跨步长同群同单元分别判定。三枚种子的全网交互在联合比较中均变号。
- python scripts/research/plot_network_integrators.py --output research/full_network_rebuild_20261219/cycle_07/figure_01，初版 SVG 中文字体回退未明确，留存并更正标签后改为 figure_02，已查看预览，PNG、SVG、PDF 均导出。下一项复核电流重放精度、逐步消费、有效事件与盲态输入。

### 2026-12-20 03:11 UTC · 逐拍电流和不应期分账

- 642bd580 → c1d840f9。沿用 cycle_07/protocol.md 事前判据。改前 20 项失败、1 项通过，既有原生电荷误差，也有新字段尚不存在的失败，见 logs/replay_charge_before.txt。修改后 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{delivery_audit,origin,replay,synaptic,conditional,motor_clock,native,mechanism}.py --tb=short，213 项通过，见 logs/replay_charge_after_01.txt。未放宽 1e−9 pA·ms 界。单元名使用登记值并保留原拼写，零幅事件、缺值、观测窗外推均拒绝。容许格式差以内的频率从整数计数重算。
- 初拟脚本与既有声场核验同名，防覆盖保护拒写，另取名。python scripts/research/audit_network_current_balance.py --output research/full_network_rebuild_20261219/cycle_07/delivery_01，种子 20261219，0.1 ms，8 组合成电流。再以同一脚本 --check research/full_network_rebuild_20261219/cycle_07/delivery_01 --output research/full_network_rebuild_20261219/cycle_07/delivery_check_01 直接读取导出数组，用独立十进制积分、尖峰栅格与原始参数核对 185 项，全部通过。按原夹具保留同图同种子的中性 D_sham，历史 H_sham 的算术误差另列。下一项针对四态配对和原始电流到盲包的证据链。

### 2026-12-20 03:14 UTC · 四态来源与配对

- b1fda537 → a163dec4 → 180e204a。cycle_07/exchange_protocol.md 在执行前区分通用对照、同记录复用与仅改变合成暴露。原版新增 27 项未通过，部分原因为尚无接口，见 logs/exchange_origin_before.txt。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{exchange_origin,mechanism,port_observer,integration,replay}.py --tb=short，修复后 81 项通过，见 logs/exchange_origin_after_01.txt。
- python scripts/research/audit_network_exchange_origin.py --output research/full_network_rebuild_20261219/cycle_07/exchange_origin_01。沿用审查夹具，18 项通过。跨分区双假刺激的 +1 输入项保留并拒绝配对标签，完全同源命令四态计数均为 1625。python scripts/research/audit_network_replay.py --output research/full_network_rebuild_20261219/cycle_07/replay_01，24 组有理分箱最大误差 7.11e−15 pA，三个膜电压时钟最大误差 2.14e−13 mV 以内，12 项故障均拒绝。下一项为保管端按冻结规则复核钳制原件。

### 2026-12-20 03:20 UTC · 保管端可见事件与匿名特征

- 8e4f2a1d → edf85cc3。按 cycle_07/clamp_protocol.md 增加电压钳连续样值核对，固定基线、钳制规则、采样、极性及检测源码。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{clamp,conditional,measurements,cohort}.py --tb=short，232 项通过。原摘要模式不代表原件重算。新增模式仅保管端访问，逐条检查后发布匿名逐鼠中位数，原件汇总和逐事件档案的绑定核到两个保留分区。
- python scripts/research/audit_network_clamp.py --output research/full_network_rebuild_20261219/cycle_07/clamp_01。20261219，合成原件 8 份，10 kHz、1 s，完成发包、提交和两次预定评分后，相对与绝对路径混用造成写总表失败。原件、失败日志和 55 个产物的摘要均保留，见 logs/clamp_01{.txt,_cache.json}。0893aaad → 2404c243，修正路径，仅对尚未开始的负对照使用 --output research/full_network_rebuild_20261219/cycle_07/clamp_controls_01 --controls-only，阈值不一致和 1000 倍单位错填均拒绝。257690ea → 785a817f，python scripts/research/check_network_clamp.py --data research/full_network_rebuild_20261219/cycle_07/clamp_01 --controls research/full_network_rebuild_20261219/cycle_07/clamp_controls_01 --cache research/full_network_rebuild_20261219/cycle_07/logs/clamp_01_cache.json --output research/full_network_rebuild_20261219/cycle_07/clamp_check_01，未重发或重新评分，316 项检查通过，含文件摘要。下一项检查阈值、重叠与基线偏差。

### 2026-12-20 03:22 UTC · 可见电荷、同步与基线反例

- 785a817f → 69100395 → 0339f967。按 cycle_07/detection_protocol.md 事前规则运行 python scripts/research/audit_network_detection.py --output research/full_network_rebuild_20261219/cycle_07/detection_01。60 格合成采样、时相与阈值核对一致，阴性漂移对照特异性失败，完整记录保留。两种参考端采样和比较端采样各自逐字节相等，潜在源事件变化分别为 +2 和 −4。没有按结果调参。python scripts/research/plot_network_detection.py --output research/full_network_rebuild_20261219/cycle_07/detection_figure_01，已查看 PNG，另存可编辑 SVG 和 PDF。数据模板加入样值及规则空表。下一项检查受体同格合并与外部门控，保留电流检测解释限制。

### 2026-12-20 03:31 UTC · 门控排程、内源接触、合并受体与代理

- ec2f8811 → a240f22f → ae9b21fb → 335d9aec。cycle_08/protocol.md 先登记，既有 9 个门控读数已知。初始 17 个测试未通过，8 个为所需字段不存在，9 个原生调用故障未被拒绝。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{injection_audit,delivery,route_archive,runner,native,exchange_origin}.py --tb=short 共 140 项通过。再注入名单截短和正值下溢，早期名单检查有效，后期截短与下溢未被拒绝，修复后 21 项通过。见 cycle_08/logs/queue_*.txt。原生逐次确认序号、目标、时刻、受体及权重，连续门控重心和实际提交重心分别记录。
- 58e34c62 → 7179317b。16 项来源检查最初缺少接口，底层 6 项通过后接入运行器。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{source_ports,port_observer,mechanism,integration,exchange_origin,injection_audit,runner,motor_clock}.py --tb=short 共 115 项通过。见 logs/source_{before,after_01}.txt 与 shadow_native_01.txt。新增独立影子队列只记录，分来源保留窗前历史，合并动力学不变。
- python scripts/research/audit_network_sources.py --output research/full_network_rebuild_20261219/cycle_08/sources_01，种子 20261219，时长 100 ms，20–100 ms 观察，dt 0.1/0.05/0.025 ms，原登记 9 组门控和 6 组固定时刻。c4096460 后 python scripts/research/check_network_sources.py --source research/full_network_rebuild_20261219/cycle_08/sources_01 --output research/full_network_rebuild_20261219/cycle_08/source_check_01 的 275 项独立离线核对通过。旧版 9 组事件与合并端口逐元素相同。已发出针对新检测和新队列的两项独立复审，未重复派发上轮工作。下一项接续此前已登记的平衡木试次、轨迹与身体方案。

### 2026-12-20 03:37 UTC · 采样边界与保管复核归档

- d38b3559 → ab4c8c1e → a8c63a64。cycle_08/decimal_protocol.md 记录了已知与新增判据。旧算法边界回归 5 项未过，修正后相关组 146 项通过，另测 JSON 精度 80 项通过，日志 decimal_before、decimal_after_01 和 decimal_literals。python scripts/research/check_network_clamp_decimal.py --output research/full_network_rebuild_20261219/cycle_08/decimal_01 使用有理数对照 1206 项。旧二进制相减漏判 16、误接纳 170，声明十进制判边后差异 0。仅离线重验旧 60 格，漂移误检 1 保留。未再开旧盲包。
- 独立审查固定 c4096460，cycle_08/clamp_peer 原始记录与核对命令已归档。原件、逐项摘要和两份汇总已核验，未重做已完成的计算。后续先在隔离合成例中阻断不可评分后继续开启、初次对调文件、改名重复与核验等级混用。旧 solver_review_07 和 synaptic_review_07 已完成并归并，第七轮存档不变。

### 2026-12-20 03:42 UTC · 可评分性先于最终读取

- 3052cc19 → c9ff7064 → 9399ffd5。独立复核原文和 15 份存档复算及失败记录在 cycle_08/port_peer，归档前逐项核对 SHA256SUMS。先按 cycle_08/custody_protocol.md 执行新的留出门控试验。旧版 17 项失败、2 项通过，含接口缺失。修复后 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{progression,cohort,holdout_access,clamp,conditional,measurements}.py --tb=short 共 269 项通过。正对照修改为首批至少一个可测 0，保留独立的首批全缺测反例。
- python scripts/research/audit_network_progression.py --output research/full_network_rebuild_20261219/cycle_08/progression_01。7 个合成名单，独立 Python 打开事件监视覆盖冻结到两次访问尝试。56/56 通过，首批全空、仅静默且要求 CV、两尖峰而 CV 为空等 4 个场景未开最终文件。误差 0 和 1000000 Hz 的人为极端对照都按可估性继续。夹具生成及审查后归档摘要在监视窗外。无拟合，无网络随机数。下一项为高优先级计时反例，之后接续初次交接清单与电流去重。

### 2026-12-20 03:48 UTC · 固定时钟、逐块投递与初始速率

- dc492e99 → 4f21b73c → b86fc857。先读 cycle_08/port_peer 原件，登记 clock_protocol.md。运行 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_run_clock.py --tb=short，修正前 65 项失败、5 项通过。新字段空缺与可触发反例均保留。原生记录种子、整段是否切换模式及观察重置，配置冻结，按两种时钟精确核对宣称时间，逐块保证唯一和完整。声明格重新求和、亚浮点边界和无法表示的 α 形状或面积拒绝。执行 test_full_network_{run_clock,injection_audit,delivery,route_archive,runner,native,motor_clock,source_ports,exchange_origin,mechanism}.py，257 通过，1 失败。失败例试图在整块推进时向第 2 步插入临时模式，实际未触发。改为逐步命令并核对模式序列。test_full_network_{run_clock,gate_units}.py 共 78 项通过。日志 cycle_08/logs/clock_{before,after_01,after_02}.txt，保留最初失败。
- python scripts/research/audit_network_run_clock.py --output research/full_network_rebuild_20261219/cycle_08/clock_01，种子 321082，9 个 1.5 ms 短例，观察 1–1.5 ms，合成门控 0–1 ms。再次使用该脚本 --source research/full_network_rebuild_20261219/cycle_08/clock_01 --output research/full_network_rebuild_20261219/cycle_08/clock_check_01，只读缓存做解析卷积，162 项通过，最大相对误差 2.19e−15 以内。首次额外检查 M0 在 3 ms 延迟前的既存速率。后续初始文件交接、盲包核验等级与同形原件冲突。

### 2026-12-20 03:54 UTC · 首次交接、原件冲突和核验等级

- a722895b → 18c3c813 → fa5242a9。按 cycle_08/custody_protocol.md。test_full_network_handoff.py 改前 19 失败，含新增清单函数未实现。修正后 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{handoff,measurements,conditional,clamp,progression,holdout_access,cohort}.py --tb=short 共 288 通过。test_full_network_feature_scope.py 改前 11 失败、1 通过。加入前一组后 300 通过。见 logs/{handoff,scope}_{before,after_01}.txt。首次 git diff --cached --check 遇原始 pytest 失败空白行尾空格，保留原日志并在代码与测试范围单独查验。未清洗失败记录。
- python scripts/research/audit_network_handoff.py --output research/full_network_rebuild_20261219/cycle_08/handoff_01，种子字段 20261219，11 个合成设计。2 个正常流程、9 个受控拒绝。实验前的交接清单只检查事先登记的摘要与元数据。只监测合成记录从清单开始至预定评分结束的 Python 打开事件。另用 python scripts/research/check_network_handoff.py --source research/full_network_rebuild_20261219/cycle_08/handoff_01 --output research/full_network_rebuild_20261219/cycle_08/handoff_check_01，从归档以分数核对阈值、驱动力、分区及冲突。542 项通过，含 414 项文件核对。只核对可见事件、交接和示例算术。未重启旧版账本。维护 models/full_network/animal_data_templates/README.md。以下转入已登记的试次、接触轨迹与身体模型方案。

### 2026-12-20 04:07 UTC · 轨迹、外部行为与离线复算

- a8e8fb16 → 0bd9e422 → 6f2d12b7 → 733bec2c。沿用 cycle_06/behavior_protocol.md，新增 cycle_09/protocol.md。轨迹初次 36 项失败含接口未实现，修正后 test_full_network_{body,cohort,trajectory,behavior}.py 113 通过。增加登记试次和逐鼠汇总，python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{beam,trajectory,behavior,cohort,handoff,feature_scope,body}.py --tb=short 共 237 通过，未验真标注一致性。详见 cycle_09/logs。
- python scripts/research/audit_network_beam.py --output research/full_network_rebuild_20261219/cycle_09/beam_01。三个确定性合成版本 baseline、shift、no_fore，每个 6 个虚构 ID、24 个试次，无随机种子，未执行网络。413a4bd9 的独立复核保存在 cycle_09/beam_peer，SHA256SUMS 核对通过。56 项中 47 满足预期，3 条同类接触冲突，5 项边界，1 项数值溢出。未复制工作副本、未重跑已完成批次。
- ae206ce7 → 71f0bd72 → 1051274d → a24af795。另行按 cycle_09/crosscheck_protocol.md 执行 python scripts/research/check_network_beam.py --source research/full_network_rebuild_20261219/cycle_09/beam_01 --sha256 8b78743fe9e7182091b1095ce4240a9145f6508b88721e22fda2a2b74044f3bd --output research/full_network_rebuild_20261219/cycle_09/beam_check_01。独立脚本首次将候选、可判分母次序颠倒，17,587 项中 253 个差异，含派生字段，原日志和 CSV 全保留。更正按字段名读取、独立核可判和遮挡步构成，输出改为 beam_check_02。17,637 项核对一致，含 91 份文件，最大绝对差 6.67e−17 以内。事后联合检查每个版本同样 7 条支撑矛盾，独立样本数不累加。下一项是先固定接触、时间边界与缺测规则，再用新材料修复和复核。

### 2026-12-20 04:31 UTC · 重新核对已完成任务、行为合同、图形证据

- 两项原审查已在第七轮恢复并完成。本次复核 solver_peer 的 16 项、synaptic_peer 的 9 项和原缓存 ZIP 的 SHA256 一致，无需重新唤回。收取会话 93064 的图像结果，退出码 0。没有重复启动旧计算。以下命令以 G=research/full_network_rebuild_20261219/cycle_09、PYTHONPATH=.:src 为前提。无新增实验个体或随机数背景。
- d8de7572 → 84dc3683 → fe4b7dc4。先登记 agreement_protocol.md，新增故障前测 29 未达到要求、4 通过；改用 beam-plan/2、beam-trial/2 和 external-beam/2。原失败及 270 项通过记录在 logs/agreement_{before,after_01}.txt。python scripts/research/audit_network_beam.py --output "$G/beam_02"。python scripts/research/check_network_beam.py --source "$G/beam_02" --sha256 f842d5bdb16c0c30080c6f543f4263781fa3752af65e23f580866e3df02dee92 --output "$G/beam_check_03"。17,883 项通过，改变帧的时间原点后全部无可比较同足帧，不能宣布一致。
- f1eb0f32 → 2acc1f99。先登记 joint_grid.md。python scripts/research/audit_network_beam_agreement.py --output "$G/joint_01"。再以相同脚本 --source "$G/joint_01" --sha256 b27cb535dd4d1f8fc533527b2c7c57ca963ffd40020f0480b337582ca8be6a70 --output "$G/joint_check_01"。对照 0 和 1000 秒原点，每套 51 例中 11 冲突被拒、11 可比一致、29 无可比。616 项离线分数核算一致。
- 8ab8ba59 → 55cc2a2b → b97244e0 → 6174e0d1。参考 observer_protocol.md，python scripts/research/audit_network_observer.py --output "$G/observer_01"。未闭合的首次 here-document 未启动采集。实际运行 42/54，12 份生成预期未更新观察员代码，证据 logs/observer_failure_diff_01.txt。修正生成器顺序而保留原失败。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{beam_intake,beam_agreement,beam,handoff}.py --tb=short 有 190 项通过。python scripts/research/check_network_observer.py --source "$G/observer_01" --sha256 1a119339408c49ab03cdd8b8dc4defef0c80a65ffc3edfd8868e80e48eb2fec1 --output "$G/observer_check_01"。原包 179 份文件的 311 项核对一致，未再次打开留出样本。保管端和观察端模板见 models/full_network/animal_data_templates/BEAM.md。身体设计参见 cycle_09/body_design.md，仍未实现身体生成或反馈闭环。
- 39acbeef → aad4c391。第九轮图形校验采用既有数据和冻结口径。生成命令、原始行号所在表、五幅采用版本、失败和逐页检查见 cycle_09/figure_index.md。五个 PDF 逐页重绘后 1,153 个汉字框无空白，对齐、字号及碰撞通过。新图不构成独立证据。下一项对照第二轮档案恢复记录核实历史时序测试，更新已过期的摘要入口，并从原始尖峰追踪四态共同分母。

### 2026-12-20 04:35 UTC · 旧收据归档及四态缺测追踪

- aad4c391，Python 3.10.12、pytest 8.3.5，python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_*.py --tb=short 共 1081 项通过，耗时 128.66 秒，见 cycle_09/logs/full_network_01.txt。核对 cycle_02/checks/legacy_timing.json 的 12 份只读材料，字节长度和 SHA256 一致。历史符号门槛仍失败。40798c6b 先归档五个顶层入口及原摘要，见 cycle_10/history。
- 按 cycle_10/archive_protocol.md 在 cdd4fff6 独立读取整数尖峰。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_support_audit.py --tb=short 新增 9 项通过，独立于上次 1081 项。python scripts/research/check_network_support.py --output research/full_network_rebuild_20261219/cycle_10/support_01。原 84 份中 4 份为完全相同的受保护 Euler 锚点，不重复累计。20261219 至 20261221 共三种子，步长沿用第七轮。1,840 行、14,720 个共同 CV/CV2 读数和差值核对，最大缩放误差 3.34e−16 以内。[分母与第三峰](cycle_10/support_01/counts.csv)和[16 种交集](cycle_10/support_01/patterns.csv)完整输出。Lat_E_L 在 80 份各自的 (100,500] ms 中均没有任何 3 峰细胞。未调整门槛。下一项先冻结同一轨迹的原窗、后期等长和长窗判别，不能用默认 0.8 nS 的旧批次顶替。

### 2026-12-20 04:42 UTC · 同一轨迹、等长时段和延长窗

- ffae11ee 预先登记 cycle_10/late_protocol.md。896efb69 执行 python scripts/research/audit_network_late.py --output research/full_network_rebuild_20261219/cycle_10/late_01 --workers 6。固定图，MP，计算种子 202612271，两个求解器、0.1/0.05/0.025 ms，0.5 ms 交换，5000 ms。六个四态组全完成，24 条事件序列及端口与压缩回执归档。两侧均假刺激。PC→Lat_E_L 峰值 1.1/0.9 nS 与 Lat_E_L 偏置 185/190 pA 均属工程扰动。未改疾病默认值。
- f1bcbc22 运行 python scripts/research/check_network_late.py --source "$Z/late_01" --sha256 8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3 --output "$Z/late_check_01"。六组各 3522 项后，跨组 fixed 函数多余形参使汇总中止，保留 logs/late_check_01.txt。独立手算及窗口回归见 logs/rescore_tests_01 至 03，共 4 通过 → 2 失败 4 通过 → 6 通过。f9db78dc 删除未用形参，仅对同一缓存离线重算到 late_check_02，44 文件核对，21,132 项读数和分解最大缩放误差 1.43e−14 以内。由 768 条连接按几何级数重建峰和面积，最大缩放误差 2.19e−14 以内。没有重跑网络。实际窗前贡献非零。
- 原窗、两个后期等长窗、后期 3000 ms 窗的全部配置 Lat_E_L 共同 CV 分母依次 0、93、39、196。后期长窗最低 3、11、31 峰时的交互分别为全负、全正、全正。详见 late_check_02/lat_sensitivity.csv。下一步依 selection_protocol.md 分解不同名单，另由独立统计审查以 f1bcbc22 的原始事件重算。保留同一计算背景的界限。

### 2026-12-20 04:49 UTC · 选择反例和收据纠偏

- c89611c0 → a52c6cdf。按 selection_protocol.md 事后定位。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_selection.py --tb=short 3 项通过。python scripts/research/check_network_selection.py --output research/full_network_rebuild_20261219/cycle_10/selection_01。原 24 条序列，1,104 个嵌套和加权复核，最大缩放误差 7.86e−15。47 个最小 3–10 峰的单元决定了纳入这一层前后的交互反号。逐单元剔除无法改变三种阈值的各自平均交互方向。固定 196 个 GID 只保留开头或结尾两个间隔时，12/12 个事后对照和完整间隔的 CV 交互方向相反。不能把这 12 次当作实验重复。
- 独立复核读取 f1bcbc22 的冻结原件。cycle_10/support_peer 下 21 份逐一验 SHA256，32,208 个尖峰相关项一致，详见 REPORT_zh.md 及 logs/peer_verify.txt。共享原始输入，不叠加证据数量。单格四态共同与跨格共同可给出反号。0.025 ms Euler 的额外六个 GID 是 1585、1612、1626、1661、1667、1678。
- e4f50926 → 6a6b56d4 → c2389a34。先登记 support_interface.md，新接口测试 27 未通过。初次补丁上下文不符未写入，按文件现状修正。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{interval_support,endpoints,mechanism,exchange_origin,source_ports,refinement}.py --tb=short 共 102 项通过，含 500 ms 的右端点实例。全网默认顶层改为 common，显式 readout_sample="all" 兼容旧结果，readout_population 可指定 Lat_E_L。原始数据、神经步进和所有历史收据未改。
- ffed8316 → 7c4827d3。python scripts/research/check_network_support_interface.py --output research/full_network_rebuild_20261219/cycle_10/interface_01 首次比较缺测表示失败。首格 32 个 NaN 对 null，见 logs/interface_diagnosis_01.txt。仅转换未定义值并拒绝无穷与数字混用，29 项定向通过。改用新目录 interface_02 离线复测，108 条独立表记录、原压缩文件与共同 GID 对照共 5568 项通过，最大缩放误差 5.97e−16。保留 logs/interface_01.txt。下一步核对旧短程数据与新非整格门控。

### 2026-12-20 04:59 UTC · 入口与证据版次

- 19ad2e45 → 12d716b3。Z=research/full_network_rebuild_20261219/cycle_10。按 smoke_protocol.md 用 python scripts/research/audit_network_entry.py --output "$Z/entry_01" 运行 18 条 20 ms、0.5 ms 分块，MP、Euler、种子 20261219，步长 0.1/0.05/0.025 ms，含新部分格门。旧方案摘要 ce0704e36faee4cf1ea4a40c83af3fbb304224f371a37c19f74b563689be38be。短程 MN 均无峰，事后补充检查另记 smoke_protocol_with_motor.md，复用第六轮有指令的 18 条运动记录。
- 446bf706 → 111a6255。python scripts/research/check_network_entry.py --output "$Z/entry_check_01"。5 项小例通过。新运行的 12 条旧输入与第二轮逐事件完全匹配，同输入 9 对 H/D 全数组一致，门控、端口、运动、逐群读数最大缩放误差 1.19e−14 以内。新 320 Hz、0.37 占空、0.0875 ms 起始门，三格末步均每个目标一个待发，全部合成且未标定。图上 50 条通路中有 23 条在短窗有非零接触。
- adf87d9b。按 timing_resolution.md 事后运行 python scripts/research/check_network_temporal_pairs.py --output "$Z/timing_pairs_01"。两种开门下逐 GID 计数全相等，逐时刻事件不同的 GID 有 45、87、128 个。逐 GID 最优配对与贪心一致，0.1 ms 容差均可配对。无事件早于必要延迟下界。
- c81dcc65 → 9761d259。python scripts/research/record_network_regression.py --output "$Z/regression_01"。50 个测试文件共 1133 项通过，耗时 114.06 秒。12 份旧时序材料核验一致，历史抑制符号判据仍未通过。logs/index_checks_01.txt 记录 c81dcc65 的 3588 文件正向复核和摘要、长度、路径、模式、Git blob、漏项 6 类预期拒绝。python scripts/research/assemble_network_receipts.py --regression "$Z/regression_01" --sha256 626681a956794c98bd326eeba574d7a7685d170fae8b2ffb8eb6f271e8e6e885 --output "$Z/current_01"。确认五个旧入口按 SHA256SUMS 归档后，四个新入口与 current_01 逐字节相同。登记版次后用 python scripts/research/index_network_evidence.py --output <新目录>/receipt_index.json 建索引，--verify 核对，单独登记索引，再用 --verify research/full_network_rebuild_20261219/receipt_index.json 核对。随后从已有九格的 VL 数据分开检验速率时钟与面积积分。

### 2026-12-20 05:04 UTC · 到达前面积的连续极限

- d6967f83 → dc2de275。索引 3600 个已跟踪文件，277576934 字节，登记前后均核对通过。初始状态记录见 cycle_11/rate_protocol.md。第七轮原任务已归档，无活动的同名审查或待接管旧计算。旧的 1133 项是 c81dcc65 版本，后续新增测试另计。
- 1dff5c83 → a5de3c23。Q=research/full_network_rebuild_20261219/cycle_11。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_rate_limit.py --tb=short，10 项通过。python scripts/research/check_network_rate_limit.py --output "$Q/rate_01"。复用第八轮九条轨迹，种子 321082，线性读出网格从 0.1 ms 逐次减半至 0.0015625 ms，未跑神经仿真。323 项共 6842 个数值均在原容限，最大缩放差 2.04e−15 以内。1–1.5 ms 的 M0、MR 离散与连续参照相差 9.717% 与 9.611%（0.1 ms）。合成输入仅差 0.151%，但两项相反。不能用总误差证明各项准确。
- 补核第八轮 MR 原件时，直接 sha256sum -c 访问归档未另存的 tree 有 67 个路径缺失，所需三项原件均匹配。改为按归档 commit 从 Git 取回所有 67 项，连同 56 项本地记录 SHA256 全通过，见 logs/origin_restore_01.txt。新方案 arrival_protocol.md 在计算前按实际字节复核输入。后续处理含事件到达的历史窗。另独立审查旧 MF→PC 工程代理与新增颗粒中继的来源。

### 2026-12-20 05:07 UTC · 真实图上模拟尖峰的离线投射

- 831583f8 → 46ea509e。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_rate_arrivals.py --tb=short，14 项通过。python scripts/research/check_network_rate_arrivals.py --output "$Q/arrival_01"。43 条已有轨迹，86 个实录窗口，共 774 个原或虚拟读出，无新网络运行。原始种子 321082、20261219 和 202612271，原条件按 arrival_protocol.md。独立矩阵、原读数与滤波质量守恒最大缩放差分别为 6.70e−16、2.21e−14、3.36e−13 以内。8 ms MR 案例窗内初始来源占 99.784%。MP 有 24 条 5 秒轨迹，原和精确面积的交互均有跨格反号。下一项检查故障时原收据能否拒绝、加独立来源诊断，不据此改神经步进。

### 2026-12-20 05:12 UTC · 投射复算与旧回路来源

- f4e14015 → b3686a38。按 cycle_11/terminal_protocol.md，python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_terminal.py --tb=short 的 37 项未满足新要求，包括 21 项注入后未拒绝、4 项非有限已被 JSON 最后一步拒绝而未通过指定诊断、12 项缺新增字段。见 logs/terminal_before.txt。模拟故障与历史材料分开评估。
- 9e364eda。仅在 runner 加入终端读数复核，原 C、所有步进、门控与地址均未修改。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_{terminal,integration,source_ports,run_clock,disease}.py --tb=short 共 168 项通过。补充 80 位十进制及边界测试，单独使用 -k "alpha_analytic or pending_edge" 38 项通过。先前输出在 logs/terminal_after_01.txt、logs/terminal_precision_01.txt。之后将新增字段移到数据类末尾以免改变既有位置参数，修正一处 M0 测试断言的可读性和覆盖。后续全量回归须以新版本为准。
- 615640ff。python scripts/research/check_network_projection_export.py --output "$Q/export_01"。第八轮和第十轮的 52 条原序列，104 个时段，1362 项数值核对通过，最大缩放差 3.10e−14 以内。未重复神经计算。冻结 9e364eda 后另由独立角色从原代码审查可触发的错误。第十轮的入口记录保留在原版，未将新字段倒填到历史收据。
- a5de3c23 独立回路溯源见 cycle_11/mf_peer。校验清单的 4 个文件全通过。亲查两版 docs/neural.md 第 9 行、当前 manifest 和参数。原 MF→PC 为工程颗粒层等效输入，另有新增显式中继。发现第二轮已有关闭直接通路和联合关闭三路到 PC 的二乘二，只复用历史文件。下一步分离颗粒层内生偏置、来自 MF 的更新及抑制中继，并核对图上每条通路的有效传递。

### 2026-12-20 05:19 UTC · 通路实投、独立复审及数值边界修复

- f04da9bf → 9c5100d2 → 54f0ffad。W=research/full_network_rebuild_20261219/cycle_12。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_path_activity.py --tb=short 首次 4 失败 9 通过，小图出度数组与固定 2576 布尔掩码长度不等。按实际发出地址表长度计数后 13 通过。python scripts/research/check_network_path_activity.py --output "$W/path_01" --workers 6，从 95 条既有轨迹读 84 个不同的事件摘要、200 个窗口和 10000 个通路窗口，未新增仿真。1518699 项比较通过，最大缩放误差 3.16e−13 以内。另核与独立角色的 360 个 PC 对照，4936 个共享端点。44 号 Golgi→Granule 只有未发放源，19 号 IO→IO 零权重。
- 1211044e。第十一轮独立终末复审固定 9e364eda，8 个短例、308 个数值比较通过。校验 cycle_11/projection_peer 的 8 份文件和 base 下 41 份冻结副本。原件 src/dn_sca_tus/__init__.py 第 14 行在 git diff --check 标作末尾空行，保留冻结原字节。0edbd471 → eb80ebfc，按 boundary_protocol.md，python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_numeric_entry.py --tb=short，改前 30 未满足，2 通过。改后 tests/unit/test_full_network_{numeric_entry,terminal,disease,run_clock,injection_audit,native,independent_solver}.py 同命令 271 项通过。见 cycle_11/logs/numeric_{before,after_01}.txt。仅增加输入边界保护，未放宽原有要求。后续全量复测。以下按 cycle_12/mf_protocol.md 复用原 8 个单元，只采集 24 个缺失的设计单元。

### 2026-12-20 05:30 UTC · MF 并联来源及失败定位

- 47f532ff → ab521887 → 14ef9626。W=research/full_network_rebuild_20261219/cycle_12。按 mf_protocol.md 使用 python scripts/research/audit_network_mf_switches.py --output "$W/mf_01" --workers 6。保留第二轮 8 份原件，新增 24 份。结构与动力学种子 20261219，MP、Euler、0.1 ms、0.5 ms 块、2000 ms，两外部背景。24 份均已运行，未验收端口。原运行日志末尾空格按字节保存。
- bb4b4381 → ead4a56c。独立复核提出 C=D=1 的潜在版本混杂，按 bridge_protocol.md 增加 4 个旧档无逐靶端口的开启条件。python scripts/research/audit_network_mf_bridge.py --output "$W/bridge_01"。1,019,409 个尖峰时刻与 GID 逐项相同，保留原主结果。四个定向测试通过。python scripts/research/check_network_mf_switches.py --source "$W/mf_01" --sha256 86c0db6a8f1f7509c1e47191b84b92030ab09d2aa9ff4d5cc5afdb890c0d25e5 --output "$W/mf_check_01" 首个条件失败，原日志、部分产物与事后诊断原样保留。
- 24236e33 → 77baf939 → 2d9d5ed9。按 tail_protocol.md 分离尖峰与分源面积检查。独立复核 mf_cross_peer 原 11 份校验通过，python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_mf_switches.py --tb=short 共 5 项通过。复算命令仅改为新输出 mf_check_02，32 条轨迹、27 个一致性对照通过，28 个有端口的档案仅 22 通过，保留非零退出和 30 处失败。被动解析在 16 份 B=0 输入上各解释 1000 个 Granule 共 101792 峰。尚待全表与同源独立脚本核对。
- 3ab569c0。python scripts/research/check_network_alpha_tails.py --output "$W/tail_01"。70 份逐端口档案中有 6 份在同五个 PC 的 EX 上各有一个次正规面积，所有失败均来自同一 IO 2048 的第二峰，距观察窗 794.36–801.55 个时间常数。以 88 位十进制求和得到 3.29549e−344 至 4.44874e−341 nS·ms，均应舍入为零。三种双精度逐步运算均停在 5 个最小正数，窗内每步增加一个最小正数，累计 10000 个。未变更任何历史结果或神经模拟。下一项分别核实原生递推、解析观察器与速率状态的双向错误。

### 2026-12-20 05:49 UTC · 低幅读数双向纠偏与交叉验收

- 1db57826 → e82d01ab → 6f4c5920。按 tail_repair.md 使用 python scripts/research/audit_network_late_gate.py --output "$W/gate_01"，D_TUS、20261219、MP、Euler，h=0.1 ms，门到达 tick=1，目标 225 个 Lat_E_L 单元，窗口分别为 [900,910)、[960,970) ms。修正前两例都报分源不一致。单接收端 71 项中 58 不通过。旧版独立双单元复核原件及 15 份文件校验见 tail_peer 和 logs/tail_peer_01.txt。例中存在两端同时错误归零。以下每次 pytest 均执行 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_<列出的模块>.py --tb=short。
- 518b7757。按实际时刻和步长计算有限区间解析面积，避免两个接近的后缀相减，保留权重乘法的指数范围。alpha_tail、terminal 加 -k 'analytic or tail_sum or terminal_delays' 55 项通过。ae33adfb 以精确 2^256 尺度保留极弱状态，窗口独立清面积，保留历史，alpha_tail 71 项通过。原设计仅同格、首尾窗和无外推的单源算例。
- ca70ea9d → d9ba3c9b。rate_guard.md，rate_tail 初次 13 项失败 6 项通过。修复原生速率与快照保留后 -k 'not analytic' 的 13 项通过。更新解析来源分解，rate_tail、alpha_tail、rate_limit、rate_arrivals、terminal、integration、source_ports、native、run_clock 共 328 项通过。极小值范围内，分源正峰数与峰和按各格可表示的投递峰，末梢聚合投影在内部先累加后舍入。
- d9ba3c9b → 14423066。tail_linearity 的 4 例原来将已经舍入的分量相加而误判。原生导出额外的低幅累加信息，比对舍入前的合并线性与逐项舍入后结果。9 项通过，增补篡改保护后 14 项通过。原门控命令改为 gate_02，两窗的 225、0 个正面积均符合 88 位解析，均无窗内新脉冲。12b27d4a → 2881feb3，python scripts/research/check_network_tail_repair.py --output "$W/tail_repair_01"，rest_0000 和 driven_1111 共 500873 个尖峰及全部接触数相同，除 5 个已知面积同时出现在合并与分源表之外，其余端口亦逐位一致。三种原接收史单独重放覆盖 30 条异常。未改历史。
- 4ef4b449。python scripts/research/check_network_mf_peer.py --output "$W/mf_peer_check_01"。复核两份独立代码使用的共享数据、命令、颗粒细胞解析、共同 GID、三窗 2112 项、2948 个条件差及第三方按输出推算的逐 PC 接触。共 53205 项一致，最大缩放差 4.19e−16 以内。由图地址与原峰计数核实全部 2160 个接触数。尚未独立验证对 IO 地址的相容集合。端口旧失败仍保留。
- 61c186ee → 80ccab44。联合极值原方案见 tail_joint_inputs.md，tail_products 27 项原有 12 项失败。改为考虑第一步实际取样的指数及乘上增益后的联合范围，27 项全部通过。b74ecf4e 归档 14423066 独立重测的 29 个文件，包括原两次汇总失败。固定 39 个小例、229 个读数均通过；另测得四类边界问题。快衰减及弱 MR 上述修改已覆盖。细步长及舍入边界单列如下。
- bcdfd852。fine_decay.md，decay_precision 原有 4 失败 12 通过，改为在细步长或远尾直接用 expm1 计算每步损耗，16 项通过。补充 4 类初始状态篡改测试，decay_precision、tail_products、rate_tail、alpha_tail、tail_linearity、numeric_entry、cell_contract、terminal 共 281 项通过。极细网格改变了普通范围的舍入运算顺序，因此按预登记检查实际轨迹。
- 7475d1af → abf63e00。python scripts/research/check_network_fine_repair.py --output "$W/fine_long_01"。MP、第十轮种子 202612271 的 Euler 0.025 ms DD、指数中点 0.05 ms UU 各 5 s，共 999868 个有序事件保持不变，接触数均相同。每份 stats 的 54096 个值中各有 337 个末位差异，最大相对差分别为 2.97e−13、1.25e−13 以内。只用于两个版本对照。python scripts/research/audit_network_entry.py --output "$W/entry_01" 新内核 18 个短程，采用第十轮 3 个网格、4 条件和部分格门。python scripts/research/check_network_entry.py --source "$W/entry_01" --sha256 00b0edf7cf7f814f2c7e22e249f24849402cd3d468a86be1fe00f420e844e786 --output "$W/entry_check_01"。12 个旧输入逐事件一致、9 对同输入 H/D 全数组相同，最大缩放差 1.19e−14 以内。下一步比较两版本全部入口数组并记录结构与实际活跃的区别，之后全量回归。

### 2026-12-20 05:53 UTC · 修正后定向复审与全量工程回归

- 独立复审 bcdfd852 的 12 个边界例与 1 个普通对照，63 个读数通过，最大相对差 8.24e−14 以内。cycle_12/tail_final_peer/SHA256SUMS 的 11 项经 sha256sum -c 核实，见 logs/tail_final_peer_01.txt。它们只覆盖双单元夹具，未宣称旧 39 例在此版再次运行。
- 37172f73。W=research/full_network_rebuild_20261219/cycle_12。python scripts/research/record_network_regression.py --output "$W/regression_01"。61 个 test_full_network_*.py 文件共 1433 项通过，140.52 秒，执行前后来源、测试及 12 项历史资料一致。historical_signed_inhibitory_gate_passed=false，未将旧结果变更为通过。按 inventory_protocol.md 继续对齐入口版本及通路占用。

### 2026-12-20 05:55 UTC · 入口逐项比对与第十轮封存

- e5e0affa → 7cea3ea3。python -m pytest -p no:cacheprovider -q tests/unit/test_research_network_inventory.py --tb=short 的 18 项独立证据读数测试通过，另计于 1433 项内核和接口回归之外。python scripts/research/check_network_inventory.py --output "$W/inventory_01"。19ad2e45 与 7475d1af 两个入口的 311 个数组、5712874 个元素、12000 个共有收据末端字段复核。共 27794 条尖峰时刻与 GID 相同；浮点末位差在 12 条的分源及合并表共 2328 个位置，最大缩放差 7.28e−15 以内。36 处收据差异均为对应档案和数组摘要。共同缺测 185472 个。新增八项字段列在 receipt.json，不倒填早期运行。
- 对 1800 个新旧路径时窗核实接触数、峰和及 Lat→VL 投影，最大缩放差 4.25e−16 以内。另列七条历史 5 s 静息档案，覆盖不平衡的 5 个种子及 3 个网格。其余背景另列，详见 inventory_01/windows.csv。
- 以 git show HEAD:<路径> 在 cycle_12/history 中封存四个旧入口和旧索引，逐字节核对当前入口及 cycle_10/current_01，SHA256SUMS 含 7cea3ea3 基准。python scripts/research/index_network_evidence.py --verify "$W/history/receipt_index.json" --snapshot-only 核准 d6967f83 的 3600 文件、277576934 字节。五项维护别名暂未更新。

### 2026-12-20 05:58 UTC · 四个本地维护入口及独立验收

- 70f5e82a → 9bcdd28f。python scripts/research/assemble_network_cycle12.py --output "$W/current_01"。20 组档案校验，首次 python scripts/research/verify_network_cycle12.py 读到字符串细胞数，未通过合计。保留首版、日志和脚本版本。未以字符串形式载入布尔标记。
- 2dbb4de7。修复时从原数组导出原生类型并对照原 CSV，不在读取端自动转换。生成参数改为 --output "$W/current_02"。验收脚本锁定新索引，分别用 python scripts/research/verify_network_cycle12.py 和添加 --aliases 复核。五个旧入口均先与 HEAD 及 cycle_12/history 核对。更新四个本地维护入口后逐字节一致，66 项引用涉及 59 份文件，13 项篡改均拒绝。尚未更新的索引按独立提交程序处理，验收使用 python scripts/research/index_network_evidence.py --output <临时目录>/receipt_index.json 和 --verify <临时目录>/receipt_index.json，替换已归档且与 HEAD 及历史副本相同的旧入口后单独提交，再执行 --verify "$R/receipt_index.json"。下一项在新目录复核 IO→PC 在给定观察下的相容集合。

### 2026-12-20 05:59 UTC · 第十二轮索引与下一轮的范围

- 8540cb59 → 333d746b。按前述命令在 /tmp/receipt_cycle12.jiBgCfe7 构建并验收 4055 个文件共 323158926 字节。四个入口逐字节核对通过，旧索引对照历史与 HEAD 后单独更新并提交，再与 Git 及工作树核对通过。索引 SHA256 为 44ccd2da90eefed70500d6b075881f7b314e480a92d9bdd6e525a82bdd8e7f1a。后续加入新材料时用 --snapshot-only 核验这一版次。原始声场区未加入。U=research/full_network_rebuild_20261219/cycle_13。io_protocol.md 记录受控的工程逆推，复用 52 份历史档案，不重复仿真。

### 2026-12-20 06:06 UTC · IO 地址反推及更换背景

- e08f52e9 → b37a9e2e。python -m pytest -q -p no:cacheprovider tests/unit/test_research_io_sources.py --tb=short 的 20 项通过。python scripts/research/infer_network_io_sources.py --stage switch --output "$U/io_switch_01"，在候选函数中不传入 IO 对 PC 的地址，先计算 24 份 mf_01 的布尔集合。2d1ac473 锁定原掩码。已知先前审查的汇总数和图，此处只称重算。
- 5252060d → 17c64e0e。python scripts/research/score_network_io_sources.py --output "$U/io_score_01"。按 BSB 登记对照，独立 48 位算术从源峰复核。360 个靶点均包含实际源。与同行 720 个候选数量匹配，对方未提交全掩码。接触数单独辨识 22 个，加峰和辨识 148 个。窗首重置使 130 个丢失真实源。A=C=0 的 6 格与全量给定非 IO 来源的联合掩码相同。2 s 内全档至多一峰的 60 个源对应 181 个靶点，保持度数的 16022 种单次对调在全史没有正脉冲差。固定第一对 PC 1222、1224 与 IO 1967、2025，未改图。
- 使用同一候选脚本分别以 --stage bridge、other，输出 io_bridge_01、io_other_01。2ee8cd0c，python scripts/research/check_network_io_transfer.py --output "$U/io_transfer_01"。在追加汇总前已收到另一角色对指定见证的初步消息，判据和选择未改。4 个第二轮原条件的补档没有减少候选；另外动力学种子和时钟设置的 24 份历史 5 s 记录全数排除见证，第一处分离 226.3–229.525 ms。全部档案合并后唯一 315，仍有 45 个不唯一，760 对单次互换可保持计数与峰和容限。仅评估登记图内的可辨条件，不能解释动物来源。下一项优先核查预测材料和留出结局的角色混用。

### 2026-12-20 06:07–06:18 UTC · 算法材料与预测资料的角色隔离

U=research/full_network_rebuild_20261219/cycle_13。本节只处理合成登记、算术预报和历史源代码迁移，未接收动物资料，网络仿真数为零。更新前的四个维护入口及 receipt_index.json 属于第十二轮，核验旧索引时沿用 --snapshot-only。

- 5e389186 → eccb8f59。参见 role_protocol.md 与 roles_peer/REPORT_zh.md。独立角色固定 2d1ac473，998 件归档已逐项校验，51 个源码与 Git 比对。以 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_algorithm_roles.py --tb=short 先记录 67 项未达标，涉及 51 次未拒绝、4 次先读取后拒绝、8 次已被另一条预处理核验拦截、4 次未支持仅字节调用。后两类不等于已泄漏。
- 2d55effe。普通和条件预测在发包或读取前拒绝登记留出材料重用，预测响应只比对调用方传入的四种 bytes。67 项与当时联合 300 项通过。f1adf50f 保留嵌套采集滤波器的 2 失败、1 通过。ce811240 加入内层来源核验，202 项通过。原始命令涉及的集合以 logs/roles_*.txt 和对应提交内测试为准。后补测试使用相同合成来源，不称独立验证。
- 9de0a330。python scripts/research/audit_network_conditional.py --output "$U/conditional_01"，python scripts/research/audit_network_clamp.py --output "$U/clamp_01"，python scripts/research/check_network_clamp.py --data "$U/clamp_01" --output "$U/clamp_check_01"。条件算术例两区 MAE 4 与 8 Hz。电压钳合成样例的 16 个事件与 446 项核对通过，含阈值和单位反例。见 logs/positive_01.txt。
- 592f0a08 → c17aa170 → 4ce77861。python scripts/research/audit_network_joint_features.py --output "$U/joint_01"，python scripts/research/check_network_joint_features.py --output "$U/joint_check_01"。独立分数运算检查 262 个输入、16 条评分、8 个差值。其他行输入能改变联合算法的预测，不得把同一个输入批次当作两个完全隔离的确认过程。
- roles_recheck/REPORT_zh.md 在 ce811240 核对首批 6+1 例及 17 个非法应答均未触发读取。1182 件归档逐项核实。另发现非留出 D_TUS 可被当作算法材料，及预处理身份不符时误耗未开启许可。4ce77861 的 logs/roles_guard_before.txt 保留 10 项失败。1a310585 修复该两项。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{algorithm_roles,cohort,conditional,clamp,holdout_access,feature_scope,disease}.py --tb=short 在 logs/roles_group_03.txt 记录 313 项通过。
- 81e8b975 预登记 dossier_protocol.md。另在 roles_final 中封存 1a310585 两项独立复核。sha256sum -c SHA256SUMS、bash verify_sources.sh 及两轮 operations、negative_cases、results 三份 JSON 的 cmp 均通过，详见 logs/roles_final_01.txt。38 个现版、37 与 38 个旧版来源核实，726 份全档另对压缩包逐件复读，含 trial。8 次预检没有读取或核销，已用和真实读取失败的合成许可 17 次均不能重用，14 个 D_TUS 算法角色的冲突被拒，合法 D_sham 保留。未检测未登记的派生副本或真实执行。下一项处理五类本征指标的 CSV 入口。
- 81e8b975。python scripts/research/audit_network_dossier.py --output "$U/dossier_before_01" 及 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_dossier.py --tb=short。完整表因 spike_threshold 未登记被拒。36 项失败中 25 项由该阻断引起，4 项已有合法字段无法作为约束，7 项模糊身份经内存对象被误接收。21 项通过。保留失败与完整输入，不对真实资料做参数映射。

### 2026-12-20 06:19–06:23 UTC · 约束标签修复和 IO 互换逐对复算

- 1c56d487 → 95470755。measurements.py 统一正式登记和候选约束，由 conditional.py 复用被动量名与单位，disease.py 不再宽泛接受 intrinsic 和空的电流成分。只有明确成分的合成对照可用。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{dossier,disease,algorithm_roles,cohort,conditional,clamp,holdout_access,feature_scope,measurements}.py --tb=short，428 项通过。提交前对同一源码执行，记录见 logs/dossier_group_01.txt。
- 95470755。python scripts/research/audit_network_dossier.py --output "$U/dossier_01" 与 python scripts/research/audit_subtype_intake.py --output "$U/dossier_control_01"。7 项候选约束对应 5 个样本、2 个规范化单元和 1 个训练身份，另有 1 个留出身份。旧式对照明确补记 EPSC 后仍拒绝 23 例，所有原始记录保持历史版本。仅核对登记的元数据，未核实来源链或采集数值。
- a31d0b43 → 3d299643。独立复核按固定 2d1ac473 从 Git 取出旧档，见 io_degree_peer/report_zh.md 与 logs/io_degree_peer_01.txt。主审按 io_cross_protocol.md 实施 python scripts/research/check_network_io_pairs.py --output "$U/io_cross_01"。52 档原始事件、15865 个 IO 发放、5824 个源窗口、18720 个端口窗口、68 个在途正接触。24 档内 64620 对逐项分类一致；定向见证的 480 个靶与时刻组合全数核实。峰和最大缩放差小于 3.50e−15。六个故障被拒。记录中不同版本的内核和入口仍按各自摘要披露。未重新仿真，未核算面积，复用已存非 IO 汇总。随后优先核查新发现的训练与留出制备不一致。

### 2026-12-20 06:24–06:29 UTC · 跨制备与独立清单反例

- 95470755 的独立审查使用自制虚构资料，11 个正例、80 个明确负例、11 个证据边界，另 4 个 API 拒绝。dossier_peer/evidence.zip 保留初查、正式和重复，1715 件原件、439 件复算一致，40 个固定来源与 Git 逐件核实。logs/dossier_peer_01.txt 保留 sha256sum -c、verify_sources.sh 和 verify_payloads.py 执行摘要。
- 6aaf3e2c → 2088dfe2。domain_protocol.md 先冻结该轮检查；python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_domain.py --tb=short 首次 39 个未达标，其中 36 次未阻断跨制备，3 项缺少开发样本计数。8ac3ead9 同一命令 39 通过。冻结、发包、封存和揭盲复核声明的电生理开发用途，其他已登记但未参与该分析的记录继续保留。
- d811bc69。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{subtype_pair,domain,dossier,disease,algorithm_roles,cohort,conditional,clamp,holdout_access,feature_scope,measurements}.py --tb=short，493 项联合通过。python scripts/research/audit_network_subtype_pair.py --output "$U/pair_01" 首次实际写入，policy 反例与原始策略文件同名，独占写入拒绝。保留 23 个文件及日志，27b2d525。7df9f2d7 只为反例增设 fault_ 前缀，增加写出测试，27 项通过。改用 --output "$U/pair_02"，16 项反例均被阻断；13 项此前两道声明检查均通过。三方一致改号时计数仍由 2 变 3。未收到实验原件或测量值。
- 已核对旧档，git grep 中四个指定 mf_switches 标签只存在 cycle_12/mf_01 的 8 个驱动和静息记录，驱动 4 个直接复用。下一项按 mf_grid_protocol.md 对尚未运行的设置核对 MF 中继方向。

### 2026-12-20 06:29–06:40 UTC · 预测资料身份及 MF 中继

- 8c0a3ad7。domain_peer/REPORT_zh.md 独立核验 d811bc69，28 个新跨制备声明、8 个旧计划均被拒。元数据配对 46 项中 42 次预期拒绝。但 4 项直接跨制备算法重合仍评分，3 项手工合成制备未经核验。logs/domain_peer_01.txt 记录 2126 件归档校验。7c5caf23 锁定 algorithm_domain_protocol.md。b3e99878 在 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_domain.py --tb=short 首次 43 项不合格，40 次未拒绝和 3 项标志缺失。dc532fc1 扩至登记原件与导出、嵌套滤波器与检测器，去重并注明未核验状态。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{subtype_pair,domain,dossier,disease,algorithm_roles,cohort,conditional,clamp,holdout_access,feature_scope,measurements}.py --tb=short 在 logs/algo_domain_group_01.txt 通过 537 项。
- ac744af6 冻结 mf_grid_protocol.md；7a3ca9f3 运行 python -u scripts/research/audit_network_mf_grid.py --output "$U/mf_grid_01" --workers 6；f4469143 封存 28 个新格的 7863008 个峰。仅用 2 秒 MP 合成 D_sham 假设，固定图 20261219、0.5 ms 保持与 100 ms 周期。动力学 20261219 的 Euler 与指数中点均用 0.1、0.05、0.025 ms，复用 cycle_12/mf_01 的 Euler 0.1 ms 四条旧驱动。另加 20261220 和 20261221 的 Euler 0.1 ms。两种出口的开关与固定 A 见协议。未改默认疾病参数。
- ae8885fe。python scripts/research/check_network_mf_grid.py --output "$U/mf_grid_check_01"。32 档 8986891 峰、11520 个 PC 接收窗、5 路输入，最大缩放误差 1.012e−14 以内。没有新仿真、膜电位与电导面积复算。保留此前尾迹的面积失败。主窗 PC 的三个预设方向在全 8 和新增 7 组各自成立。指数中点 PC 的 E 随步长两次减半绝对变化 4 后为 9；不能作收敛结论。
- bdd3f20f。mf_grid_peer 固定 f4469143 的独立复读，17 件文件验收，另锁 mf_compare.md。f2623485 运行 python scripts/research/compare_network_mf_grid.py --output "$U/mf_grid_compare_01"，核对样本 CV、CV2、分母和事件。37440 个 PC 及 Lat_E 单元窗口、1408 个群窗口、704 个配对、240 个上游比较，81728 个数值及 256 个共同缺测，最大缩放误差小于 9.67e−15。Lat_E 的 I 在新版两种子分别为 −2 与 +26。未将旧档当作独立验证。
- e351d8fb 锁定 plot_protocol.md。系统旧 libstdc++ 不满足绘图子进程依赖，仅使用本地已有环境的库路径核对，见 logs/plot_environment_01.txt。恢复核对后没有遗留求解器或仿真任务。指定两项第七轮任务已归并，未重复启动。
- algo_domain_peer 独立复核 dc532fc1。sha256sum -c --quiet SHA256SUMS、bash verify_sources.sh 和四份新旧过程与汇总文件的跨两轮 cmp 均通过。14982 件压缩前后逐项核对见 logs/algo_domain_peer_01.txt。每轮 202 个违规拒绝、40 个评分，含 4 个未检验手工对照和 4 个换行符改变后仍能评分的边界例。未验证派生关系或执行。下一步复读五幅图的分母与反例，另建受控逐行的合成预报核对。

### 2026-12-20 06:41–06:44 及 08:06–08:13 UTC · 结果图和坐标复核

- ab52ae36 → 54edf23b。network_figure_tables.BUILD 在临时目录诊断 5 个入口。logs/plot_data_01.txt 保留 4 项通过和 1 项字符串比较失败。账号恢复时上次 30178 句柄已不存在，日志 plot_data_02.txt 含 5 项 PASS，进程和 Git 核对后没有重做已完成仿真。此日志不单独证明进程退出码。之后加入 180 项共同 GID 摘要复核，日志 plot_roster_01.txt 和下述实际出图均通过。
- 894016b5。python scripts/research/prepare_network_fonts.py --source /tmp/dn_network_fonts_J8Kr3ABj --output "$U/fonts_01" --script scripts/research/plot_network_evidence.py，433 个字形。f4c738f5 五图首版，468f674e 归档。d594782e 仅重画四张，36861863 归档。姓名、参数与种子均指历史合成记录，无新仿真。命令、来源与采用版本见 figure_index.md。首版 routes 几何碰撞失败保留。
- 518714eb 冻结 vector_protocol.md。04689244 执行 python scripts/research/check_network_evidence_figures.py --output "$U/vector_01"。269 个点和柱、五份源表集合、图件、Git 源、像素和六个故障均核对。下一项先处理合成重放截窗和零电荷误差。独立算术检查发现改标签可误用旧数组，另有相同输入时钟的等面积反例，均未做生物推断。

### 2026-12-20 08:14–08:19 UTC · 波形创建、截窗和事件身份

- 9bb171ca 固定两份 ab52ae36 独立复读。对 replay_scope_peer 的完整压缩包（SHA-256 529d4dbb610fa240ba1f2fd563e1991c46abe41f96d7aafcd80277a1567dabdf）和解包的 145 项清单运行 sha256sum -c --quiet SHA256SUMS 及 bash verify_sources.sh，94 个 Git 来源。目录只平铺常用部分，完整复算须在新临时目录解包。route_scope_peer 的 75 个条目、22 个 Git 来源、diff -qr run_01 run_02 及两个 CSV 的跨次 cmp 也通过。见 cycle_13/logs/scope_peers_01.txt。这两份均未推进网络。
- 同次冻结 replay_binding_protocol.md 与 replay_precision_protocol.md。48ddc0a6 的 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_replay_binding.py --tb=short 保留 64 项未按要求阻断、12 项通过。dbf13032 将合成与登记重放绑定到创建时元数据、窗口、时钟、数组摘要，并对事件拼写歧义和 NumPy 布尔极性加检查。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{replay_binding,replay,origin,synaptic,delivery_audit,exchange_origin}.py --tb=short 通过 179 项。见 logs/binding_before_01.txt 和 logs/binding_group_01.txt。固定合成数组，无新网络种子或任何真实样本。
- logs/charge_reference_01.txt 为已知例的事后诊断。Fraction.from_float(A) 按首样 −A、余下 n−1 样 +A 的有符号及绝对向内全窗、排除 6 拍及其差分别按 1/10 ms 核对。994 拍有一项旧原生绝对分组误差 1.118e−9 pA·ms，849 拍二进制例的各项均未越界但重组差越界。保留两个问题。下一步先复核新发现的外层登记和查询歧义，再按原界分别核计电荷与原生回读。

### 2026-12-20 08:19–08:22 UTC · 登记补核与正式名称

- 525be3fa 和 4feecbc1 冻结并扩展 replay_registration_protocol.md。独立 replay_binding_peer 固定 dbf13032，254 项回归符合预期，新 13 个触发例为四类问题。完整包 021eb2df640799d6e20d1abf94af0cc97576208be359527f839035ab3f5f7b52 经 SHA256SUMS、early.sha256、bash verify_sources.sh 与包内 103 文件逐件复核，45 个固定 Git 来源。见 logs/replay_binding_peer_01.txt，复现原独立结果须在新目录解压。
- python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_replay_registration.py --tb=short 旧版 42 失败、26 通过。1b3bd39b 统一交换前、计划和回读的登记核验，修正有理数极性、合法别名及可信分区入口。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{replay_registration,replay_binding,replay,origin,synaptic,delivery_audit,exchange_origin}.py --tb=short 共 247 项通过。见 logs/registration_before_01.txt 及 logs/registration_group_01.txt。
- 428d7fc6 执行 python scripts/research/check_network_replay_registration.py --rev 1b3bd39b --output "$U/registration_01"。不改独立脚本，仅重制其代码快照。254 个回归项零失败，之前的 13 个触发例全部消除。查询正式名、登记别名、全角单元与记录均为 [0.05,0.4] ms；同刻重复仍拒绝。registration_01/result/ 为主会话重跑，不能算另一份独立数据。均为无随机抽样的合成文件。下一步按前述范围做有理数校验。

### 2026-12-20 08:22–08:29 UTC · 逐拍、全窗和不应期的三个精度检查

- 934c1f0c 追加 charge_decision.md。f7c261db 原版 python -u scripts/research/audit_network_current_precision.py --output "$U/precision_before_01"，python -u scripts/research/audit_network_current_precision.py --native --output "$U/native_before_01"，见 logs/precision_before_01.txt、logs/native_before_01.txt。4027517f 保留全部 58 窗、10 个人工掩码和 8 次实际网络回读。旧版 17 个测试标志异常含 2 个未来样本判据误写。按原协议复读后是 6 个波形问题用例、9 个分账对照，勿按独立缺陷数计。旧网有 5 份完整收据、3 次中止，全部保留。步长 0.1 ms、MP、Euler、D_sham、局部 Lat_E_L 0、种子 20261219；算术组合另用 20261220。
- 725ca693 纠正测试器并冻结同命令动力学对照。f0e8316e 采用二进制整数系数乘整数皮秒跨度，在最后一步统一除法，原生观测器保持补偿分量到毫秒换算，动力学不变。python -u scripts/research/audit_network_current_precision.py --output "$U/precision_01" 对应工作树基于 725ca693，源文件摘要在收据，修订源码同 f0e8316e。python -u scripts/research/audit_network_current_precision.py --native --match-old --output "$U/native_01" 增加 3 个原样命令复读，共 11 次。10bd3195 留档。原生条件仍只有合成电流。
- 582617f1 再运行 python -u scripts/research/audit_network_current_balance.py --output "$U/delivery_01" ，python -u scripts/research/audit_network_current_balance.py --output "$U/delivery_check_01" --check "$U/delivery_01" ，python -u scripts/research/audit_network_replay.py --output "$U/replay_01"，见 logs/replay_native_01.txt。185 项通过，24 个波形与 12 个故障符合判据。python -u scripts/research/check_network_current_precision.py --output "$U/charge_check_01" 独立用有理数原函数、完整事件和不应期重建。8 对固定命令共 99648 个尖峰逐位相同，3 个命令改变后事件也未变化。11 次最大数值误差 9.31323e−10 pA·ms，旧公式仍有 2 项比较未过。568cbfd2、b3b08ac2 的 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{current_precision,replay_registration,replay_binding,replay,origin,synaptic,delivery_audit,exchange_origin}.py --tb=short 初次 265 通过、1 个负向中点测试取错相邻方向。保留该结果，再加入有理中点核验后 266 通过。见 logs/charge_group_{01,02}.txt。新独立复读指出长时钟舍入，会影响截窗边界；在推进其他依赖项前优先处理。

### 2026-12-20 08:29–08:33 UTC · 绝对时间平移与首窗泄漏

- e200a709 固定 clock_precision_protocol.md。7323c428 归档 python scripts/research/check_network_replay_clocks.py --output "$U/clocks_before_01" 及 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_replay_clocks.py --tb=short，旧版 297 项中 30 项失败，18 个组合受未来样本影响，44 项歧义测试中 32 项失败；单元组旧版 38 失败、45 通过。记录时间平移，无随机抽样。两点 9 ps 和普通 30 μs 步五点反例来自同一独立角色，不当作不同资料源。
- 9714ecbb 以整数商余数一次换算时钟，拒绝半皮秒及无法区分相邻格的时刻，CSV 行戳按十进制原文和原限值核对。python scripts/research/check_network_replay_clocks.py --output "$U/clocks_01" 对应工作树基于 7323c428，受测源码文件同 9714ecbb。297 项窗口和 44 项时钟均通过，复读前述原生 11 条旧命令全部逐字节相同，未重跑网络。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{replay_clocks,current_precision,replay_registration,replay_binding,replay,origin,synaptic,delivery_audit,exchange_origin}.py --tb=short 通过 352 项，包括 3 个时基各 65 种相位的独立分窗对照。logs/clock_unit_01.txt、logs/clocks_group_01.txt 及 clocks_01/windows.csv。
- dfca9d38 归档 charge_peer，独立程序固定 582617f1。SHA-256 cfb7e8202659918cd33e2597d2ab68f27c664abcc88cc20c71fe9573abc93eca，109 项、56 个 Git 来源，含自身清单的包内 110 项均核对，见 logs/charge_peer_01.txt。python scripts/research/check_network_replay_registration.py --clock --rev 9714ecbb --output "$U/clock_confirm_01"，重制源码快照后由主会话照原程序复查。两个时基均 65 对首窗和 65 份分窗/联合窗符合判据，650 个窗口无错位。接下来核查路线的有效边、真实原生投递、共同后缀与结构阴性对照。

### 2026-12-20 08:33–08:41 UTC · 目标地址、历史与延后读出

- bf0b1e83 先登记 cycle_13/route_native_protocol.md。4c30ede6 执行 python -u scripts/research/audit_network_route_history.py --output "$U/route_native_01"。062564c8 冻结 14 臂。MP、Euler、0.5 ms 交换、结构与动力学种子 20261219、零背景、无病理覆盖。10 臂 0.1 ms，另两对 IO 时序用 0.05、0.025 ms。所有调用、事件和收据见原档，日志为 logs/route_native_01.txt。de7d7b63 执行 python scripts/research/check_network_route_history.py --output "$U/route_check_01"。3126000 条投递、225762 条事件、828 行配对、9 臂不可达地址与 7 次故障按规则核对，logs/route_check_01.txt。30 个时序匹配命题有 9 个未匹配，详见 time_matches.csv，未删。交互用 CFA 高低差减 IO 高低差。
- 0a721181 登记 route_onset_protocol.md。短窗 14 臂尾段 Lat_E_L 均无峰。07afcc5a 将相同外加门和窗口整体移后 2 s，未重置神经状态。python -u scripts/research/audit_network_route_history.py --delayed --output "$U/route_delay_01"。ca8acbd4 保存 0.1 ms、9 臂、同种子 20261219，logs/route_delay_01.txt。f45b6816 执行 python -u scripts/research/check_network_route_onset.py --output "$U/route_onset_01"。e3251e8b 归档，文件摘要 2e76c52d085281eecf2f15dd83786f04b3a037c16355add414420a33f5407863，逐文件复查 7 项。23 臂计 2652378 个后缀图源正接触，峰权及末端归一误差最大分别为 1.325×10⁻¹⁵、4.398×10⁻¹⁵。414 行来源，1426 行配对，见 logs/route_onset_01.txt。paths.csv 的 source_spikes 对应完整输入历史，contacts、峰及到达时刻按窗。
- 进程及状态核对未见待收取的本项目仿真。原 solver_review_07 和 synaptic_review_07 结果已归并，避免再次派发。保留 route_controls_13 已在进行的独立复读。全程与后缀出现变化方向不一致，下一步固定原窗和整数事件逐一核查配对、名单、时间截断。

### 2026-12-20 08:41–08:47 UTC · 原生复读交叉检查与事后配对

- 9f663861 固定 route_pairing_protocol.md。567422d3 执行 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{window_pairs,support_audit}.py --tb=short，24 项通过，含短序列穷举。python -u scripts/research/check_network_route_pairing.py --output "$U/route_pair_01"。用原种子既有事件重建 1058 条单群读数、1426 条两窗配对、2139 条容差分解，未新启仿真。logs/route_pair_unit_01.txt、logs/route_pair_01.txt 及 route_pair_01/decomposition.csv。相同全窗计数的 GID 按同序号配对和按容差最大基数配对是两种定义，后者已另用动态规划核验。
- 91028049 归档 route_native_peer，固定 062564c8，原校验清单 128 份加清单自身共 129 个文件。独立包 SHA-256 a12214622d705be02eee0d3f325cbcf3dde2142b6e0289020d772bfacbc5a8d1，解包后方可在新副本运行 bash verify.sh。主会话逐项比对 61 个 Git 来源、独立结果和原复读输出。logs/route_native_peer_01.txt。第一次 python scripts/research/check_network_route_peer.py --output "$U/route_pair_peer_01" 比较覆盖不完整，原 18 组比两历史中的 17 组多 IO 标签互换。保留 logs/route_pair_peer_01.txt，未减少分母。ba9d8c92 补读原标签对照后执行 python scripts/research/check_network_route_peer.py --output "$U/route_pair_peer_02"。644 单臂、828 对、2484 项容差和 46 项交互均一致，138 行反转左右顺序，交互方向另取反。原切点三个时钟全部复核。等待独立角色只核首轮未涉及的延后投射。
- 复核旧 cycle_02/lat_v2 记录，0.1 ms Euler s20261219 的 2180 ms 截止事件与本轮 100_sham 相同。下一项用旧对照配合未运行的步长与求解器检查方向，按固定规则识别不可复用记录。

### 2026-12-20 08:47–08:51 UTC · 延后判据的跨设置复查

- d82cd5c2 固定 route_grid_protocol.md，f4274f4e 执行 python -u scripts/research/audit_network_route_grid.py --workers 4 --output "$U/route_grid_01"。2a09e078 归档。13 个新记录，复用本轮 3 臂与第二轮 2 条历史截断。参数为 MP、0.5 ms 交换、结构和动力学种子 20261219、相同甲门、零背景、无疾病覆盖、两种求解器各 0.1、0.05、0.025 ms。两条原对照的前 2020 ms 与相应新输入臂 206712、206635 个事件完全相符。日志 route_grid_01.txt 的末尾空格是进程原样输出，未改写。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{projection_windows,window_pairs,support_audit}.py --tb=short 经 37 项，见 logs/route_projection_unit_01.txt。
- 65a3ca97 执行 python -u scripts/research/check_network_route_grid.py --output "$U/route_grid_check_01"，重读 4034642 个事件和 5460000 个调用，16 份原生记录加两份无原生来源的历史事件。日志 route_grid_check_01.txt。方向检验有两项未通过，见 patterns.csv。交叉复核由独立角色只读固定 2a09e078 的源档。
- 延后投射的另一只读核验固定 ca8acbd4。route_delay_peer 内封装包 e0be590c904a329a807985ebe98f982842a8537c2594c43b5d762492c82a0e48，73 件及清单共 74 件、44 个 Git 来源独立比对，logs/route_delay_peer_01.txt。报告中 full 是 2180 ms，delayed 才对应主表 full 的 180 ms。下一项将出发、跨窗和待发接触的分账纳入运行收据，离线重放全部可用对照。

### 2026-12-20 08:52–08:56 UTC · 正式收据的发放与到达

- b324b3e4 冻结 projection_flow_protocol.md。773773f4 首测 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_contact_flow.py --tb=short。12 项因缺少新子记录失败，2 个既有事件顺序检查通过，见 logs/flow_before_01.txt。6a6670f6 在 terminal.Projection 中按正权来源、队列跨越、到达和 MP 面积增加 contact_flow。原有窗口、求解器与数值不变。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{contact_flow,terminal,rate_arrivals,rate_limit,rate_tail,projection_windows}.py --tb=short 运行时 145 项通过。增补三类总量或来源故障及空记录后再单测新增文件，18 项通过。见 logs/flow_after_{01,02}.txt。实际入口用 19 ms 三模式短例。MP 专属面积在 M0 和 MR 保持空值。
- 7ea4c244 执行 python -u scripts/research/check_network_contact_flow.py --output "$U/flow_check_01"。36 份归档投射按原生值和原始 GID 重读，72 个新子记录，原投射 JSON 全部原样一致。与九臂 45 个整群和 10125 个 GID 记录、步长复查中的 32 窗一致。2 条旧档无原生投射，4 个窗口不认证。面积最大相对差分别 9.43×10⁻¹⁵ 和 1.73×10⁻¹⁴。见 logs/flow_check_01.txt 及 flow_check_01 下 new_fields.json、independent.csv、reconstruction.csv。无新增同参数仿真。下一项固定逐行动物输入的算术对照并验证无联动，继续归并步长独立复核。

### 2026-12-20 08:57–08:58 UTC · 六格独立复算归并

- 固定 2a09e078，核对 route_grid_peer 中 59 个 Git 来源、74 个清单文件加清单自身。独立包 SHA-256 7866d26a8b3b81a55ed865f05822e2b04b1f3cbe3d7edc550d875a824e9634b3。见 logs/route_grid_peer_01.txt。569f1218 执行 python scripts/research/compare_network_route_grid.py --output "$U/route_grid_compare_01"。相同原始事件的 18 臂、792 条分群、36 次投射、72 个可估名单、144 个差值一致，最大绝对差 3.47×10⁻¹⁸，其他 78 条独立探索配对未当作预设共同项。见 logs/route_grid_compare_01.txt。未再仿真。接下来完成逐行输入规则。

### 2026-12-20 08:59 至 2026-12-26 01:59 UTC · 逐行算术核验与账号切换接续

- 本轮均在 codex/full-network-rebuild-20261219。接续时复查进程、日志和 git 状态。第七轮的 solver_review_07、synaptic_review_07 已完成并归并，未重复派发。replay_scope_13 补齐报告后归档。未见尚待收取的关联进程。
- f23defe2 按 cycle_13/scalar_protocol.md 实现仅合成制备可用的逐行对照。原 logs/scalar_unit_01.txt、scalar_group_01.txt 分别 31 项、487 项通过。58c91559 执行 python -u scripts/research/audit_network_scalar_control.py --output "$U/scalar_01"，种子 20261219 和单独变动的 20261220。十份独立合成登记按每身份中位输入除 20。f5d87adb 在复核 720 个旧文件后归并原件，未重开台账。
- 3d398b15 执行 python -u scripts/research/check_network_scalar_control.py --output "$U/scalar_check_01"。按原始 CSV、固定源码、受托凭据和观察日志复核 40 个预测、20 个分区 MAE。6 行随本行改动，30 个未改动的非参照行逐位相同。见 logs/scalar_check_01.txt 和 scalar_check_01/comparison.csv。Python 观察范围内未见封存前读取结局，不能证明外来程序、外部副本或真实样本的独立性。
- 独立电压钳审查对象 569f1218。clamp_clock_peer/clock_569f1218.tar.gz 内原清单 SHA-256 7a55dd2f9b88ddf5d13edc1bf2a9a3064b4ca93e1b8c400b5763a9f664000df6。逐项核对 219 份文件、清单本身、三份登记、12 个 Git 对象和归档回读。包摘要 3b71080d4b4d43409373416bbb343a908e86939ccc30fa5808e24d2f055ce860，见 logs/clamp_clock_peer_01.txt。probe.py 退出 1，原 37 例中 3 例错收。其余三项退出 0。原导出未单存退出码，预备复跑没有执行记录。本次未重做旧例。下一步先冻结增补时钟核验和短段间隔定义，再修复、用原独立判据回查新版本。

### 2026-12-26 02:00–02:05 UTC · 从采样窗到尖峰与电流判定

- bd38f19e 冻结 cycle_13/acquisition_clock_protocol.md，72276299 新增反例。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{acquisition_clock,measurements}.py --tb=short 在原实现未过 39 项、通过 116 项，包括新增版本及元数据要求，不代表 39 个彼此独立的故障。见 logs/acquisition_before_01.txt。53b953bb 将采样点、槽位、暂停与有效时长判断改用声明十进制的精确比值，连续 CV 和 CV2 用无量纲相对量输出。新模板按版本 4、4、2 区分自发观测、原始电压钳和仅摘要。原始间距判据不变，未调整通路参数。相同命令 155 项通过，见 logs/acquisition_after_01.txt。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{acquisition_clock,algorithm_roles,clamp,cohort,conditional,decimal_clamp,domain,feature_scope,handoff,holdout_access,measurements,progression,scalar_control,subtype_pair}.py --tb=short 合计 649 项通过，见 logs/acquisition_group_01.txt。日志中 pytest 生成的空格原样保留。
- fd275ded 执行 python -u scripts/research/check_network_acquisition_peer.py --output "$U/acquisition_peer_01"。首次隔离启动错用 -c 作为脚本名，三个子调用未完成，见 acquisition_peer_01 中各自的 .log。46288663 修正启动参数，同一命令改用 acquisition_peer_02。在 53b953bb 的独立 Git 导出上调用原审查程序，37 例中 3 个错收均改为在构造通道时拒绝，34 例准入不变，5 个有效波形仅汇总文件摘要随预处理版本变化。336 个正式点数判定对照差异从 49 个降至 0。10 个变体、68 个具名样例、24,480 次枚举结果与旧档逐字节相同，见 logs/acquisition_peer_{01,02}.txt。复用原角色判据，由主会话执行新版核验。
- 同一 46288663 执行 python -u scripts/research/audit_network_clamp.py --output "$U/acquisition_ledger_01"。全新合成输入，种子 20261219。双分区先封存，两个 MAE 均为 1.0 Hz。错误计数和单位变体各自阻断，见 logs/acquisition_ledger_01.txt。三个目录的原索引分别覆盖 19、118、125 个文件。下一项以独立整数时轴核查插值和连续统计，并离线审查新台账。

### 2026-12-26 02:05–02:09 UTC · 尖峰统计整数参照和两版台账

- 3d945b39 执行 python -u scripts/research/check_network_clamp.py --data "$U/acquisition_ledger_01" --output "$U/acquisition_wave_check_01"。8 条采样文件共 16 个可见事件，446 项核对通过，计数含原件和对照重复的文件核验。a0000f22 冻结 acquisition_readback_protocol.md。405764d7 执行 python -u scripts/research/check_network_clock_grid.py --output "$U/acquisition_grid_01"。整数时轴 504 种序列和采样设置，每种 9 个上下文。4536 次调用中接纳 3780、拒绝 756，同一时轴的输出逐位不变。缺值判定无差异，连续量最大绝对误差 2.22×10⁻¹⁶。
- 405764d7 执行 python -u scripts/research/audit_network_conditional.py --output "$U/acquisition_summary_01"，种子 20261219，仅摘要两分区合成 MAE 为 4 与 8 Hz。40d3c646 执行 python -u scripts/research/check_network_clock_ledgers.py --output "$U/acquisition_readback_01"。按冻结源码、波形重算、输入中位数、自发 CSV 及两套保管凭据重建 8 个合成分数、4 个分区和 2 个阻断，188 个索引文件一致。日志保存在 logs/ 下的同名 txt。CRLF 为原始导出格式，不改写。静态读档不认证外部访问次序。未重开台账。
- 两项补充角色审查固定于 3d945b39。长记录与短记录导入差别已由独立角色复现。下一步登记 CSV 长度与权限的反例，保留旧失败。另一项正在核对六格刺激命令，不重复仿真。

### 2026-12-26 02:09–02:14 UTC · 长尖峰序列与剂量时钟的独立复查

- 3f86593e 登记 long_train_protocol.md，c7c00f9e 追加数值等价说明。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{long_train,measurements}.py --tb=short 首次 22 项未过，其中两项由测试本身将整数与字符串直接相加引起。3d22334e 修正构造器，再单测 -k equivalent_numeric_metadata_only，2 个等值写法仍被误拒，8 个负对照维持。保留 logs/long_before_{01,02}.txt。修订末列读取和数值比较后，116 项通过。4cf5ab21 执行 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{long_train,acquisition_clock,algorithm_roles,clamp,cohort,conditional,decimal_clamp,domain,feature_scope,handoff,holdout_access,measurements,progression,scalar_control,subtype_pair}.py --tb=short 共 697 项通过，见 logs/long_after_01.txt、long_group_01.txt。没有改变 csv.field_size_limit、原始导出或一次性披露。
- d89128c7 归档两个独立角色的证据，均固定 3d945b39。long_train_peer 的 10 个 Git 来源和 2152 份记录、route_clock_peer 的 51 个 Git 来源及两套摘要均核验。第一次脚本不接受相对路径开头 ./，未复制文件，第二次只对比时剥离此前缀并重新逐项校验。见 logs/route_clock_and_long_peer_{01,02}.txt。原角色程序及失败均保留。
- f112cdb4 执行 python -u scripts/research/check_network_long_train.py --output "$U/long_train_01"。按预登记在新副本复用原角色脚本，差异见 adapter.diff。20 kHz 180 s 的同一 14400 峰分别以 120717、131072、131073、135116、163918 字符记录，五项读数一致。8、20、25 kHz 跨记录核对 810 项，最大绝对差 2.22×10⁻¹⁶。19 个成功分区及 13 个失败核对一致，13 组条件输入中仅等值混写改为通过。见 logs/long_train_01.txt 及 long_train_01/isolated.zip（722 件）。无网络仿真。下一项固定外加事件的物理时刻，保留原六格比较和失效方向。

### 2026-12-26 02:15–02:23 UTC · 固定绝对时刻的合成输入审查

- 55e56621 登记 [分箱控制](cycle_13/fixed_route_clock_protocol.md)，440cf924 按 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_event_clock.py --tb=short 执行，新入口未实现时 41 项未过。8335ed80 为 run 及 run_raw 增加可选 tus_event_step_ms，保留原有默认值与旧版记录。相同命令 41 项通过，见 logs/event_clock_{before,after}_01.txt。python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_{event_clock,run_clock,injection_audit,delivery,delivery_audit,gate_units,source_ports,exposure_window,route_archive,route_controls,mechanism}.py --tb=short 共 245 项通过，见 logs/event_clock_group_01.txt。明确二进制权重、物理时刻与原生调用的区别，见 [用法](cycle_13/event_clock_usage.md)。
- f788f4ee 执行 python -u scripts/research/audit_network_fixed_route_clock.py --workers 4 --output "$U/fixed_clock_01"。MP、seed 20261219、D_TUS 中性、零外部命令、交换 0.5 ms、预热 2000 ms、终点 2180 ms、配方 A、事件步 0.1 ms，补 Euler 和指数中点 50、25 μs 的 direct、mf 两臂，共 8 个新档。复用 6 个假刺激和 4 个粗步长激活档。运行期间版本和输入未动，见 logs/fixed_clock_01.txt。032f0bad 归档 34 个文件及其索引，未再计算旧情形。独立角色按相同快照另行读档。
- 96f38e7d 执行 python -u scripts/research/check_network_fixed_route_clock.py --output "$U/fixed_clock_check_01"，见 logs/fixed_clock_check_01.txt。12 个激活档共 234 万次调用，其中新增 156 万次。16 个新投射分账最大相对误差 2.32×10⁻¹⁶，尾窗和全程投射最大尺度误差 1.55×10⁻¹⁴。两个旧 Euler 细步假刺激只认证截取尖峰。b5739275 保存 6 格、828 条分群及两时钟对照。直接臂复合判据仍 2/6，MF 同格两窗 6/6，跨格及两时钟共同 43 个地址均为 4/6。只有第二项达到六格门槛。下一项逐格比对另一实现和补充图形核对。

### 2026-12-26 02:23–02:29 UTC · 固定事件的图表、第二实现和反例

- 02086519 登记 fixed_clock_figure_protocol.md。42e30f08 执行 python scripts/research/prepare_network_fonts.py --source /tmp/dn_network_fonts_J8Kr3ABj --output "$U/fixed_clock_fonts_01" --script scripts/research/plot_network_fixed_clock.py，沿用经核验的本地字库，保留许可原始字节。24938dd5 执行 python scripts/research/plot_network_fixed_clock.py --output "$U/fixed_clock_figure_01" --font-pin 7065aa1a9721a7beae615225ad30539d959cf9c3045bea33ac20d037383bd929。用 nature-figure 的 audit_pdf_text.py --min-pt 5 --json 与 audit_figure_collisions.py --strict 审查 PDF，另用 scripts/research/check_network_pdf.py --current 重开并核字。两版原日志保存在 logs/fixed_clock_{figure,qa}_{01,02}.txt。
- 63d5d92f 执行 python scripts/research/check_network_fixed_clock_figure.py --version 01 --figure-pin cae45223c46e77da39f7e80d090f7e33b801456b447bbf9ba4d47d63bc8671d4 --ink-pin 6eabad02843772ddf116a92b0401f7b0682d3753a9da6b8525aeea7c87f3c408 --output "$U/fixed_clock_vector_01"。初稿 PDF 文字合格，SVG 数据超界失败，右上面板缺 6 个可见点，另有 −0.229 pt 标记净空。见 logs/fixed_clock_{vector,clip}_01.txt。d6e47670 调整横轴及图形间距，保持数据、比较及文字不变，重绘输出改 02。[新图复现命令](cycle_13/figure_index.md)及 logs/fixed_clock_vector_02.txt 对应终稿。96 点逐项通过，净空至少 0.562 pt，241 个汉字无空框，8 个故障被识别，600 dpi 两种位图像素相同。人工复看两张 PDF 的重绘。OFL 文本和 SVG 导出器行尾空格原样保存。
- fca7baa2 归档 fixed_clock_peer，固定 032f0bad，73 个 Git 对象、26 个清单项与独立清单核对，见 logs/fixed_clock_peer_01.txt。清单摘要 f6a0a9c5a1a6430a35aa3c1dd247cf6bfe83a18f1bffd1ef0528e30e56a78dd8。独立角色重新生成图并按原始事件计算，未重跑网络。17689aa7 执行 python -u scripts/research/compare_network_fixed_clock.py --output "$U/fixed_clock_compare_01"，见 logs/fixed_clock_compare_01.txt。合计 26 份不同档案、16200 个单元行、72 个计数窗、120 份可估名单、48 条事后拆分、24 份逐一省略汇总，24874 项连续量最大绝对差 1.11×10⁻¹⁶。下一项在 fcce7b60 执行全套回归，同时冻结和复核旧入口。

### 2026-12-26 02:29–02:33 UTC · 旧入口封存与完整网络回归

- fcce7b60 执行 python scripts/research/record_network_regression.py --output "$U/regression_01"。76 个 test_full_network_*.py 文件共 2191 项通过，219.79 s。12 份旧资产一致。版本、源码、测试及旧资产未改，见 regression_01/full_network_test_receipt.json、pytest.txt 和 logs/regression_01.txt。旧抑制方向判据仍为 false。
- [维护要求](cycle_13/maintenance_protocol.md)登记新旧版本比较标准。python scripts/research/verify_network_cycle12.py --aliases 拒绝 13 个故障。python scripts/research/index_network_evidence.py --verify "$R/receipt_index.json" --snapshot-only 核验原 8540cb59 的 4055 份文件，共 323158926 字节。用 git show fcce7b60:<各顶层路径> 将 4 个入口、原索引和基准号存至 cycle_13/history，先核对当前副本、cycle_12/current_02 与旧摘要，再核验 6 份落盘材料。清单 85b06fac0c583de17893fb6890994951f328300a6fcbe21f7f4a4dd4e1655dd4。见 logs/history_01.txt。尚未替换顶层入口。下一步为默认条件的当前版本兼容性复核。

### 2026-12-26 02:33–02:40 UTC · 兼容性、交互算术审查和维护入口

- 8703d614 执行 python -u scripts/research/audit_network_entry.py --output "$U/entry_01"。按 maintenance_protocol.md 运行 MP 20 ms、种子 20261219、三步长、四条件与部分门控。d5fcd18d 执行 python -u scripts/research/check_network_entry.py --source "$U/entry_01" --sha256 7893823558ca63dd4664c7dcb22a6b1a2522a9be668cea835cfc74e50a92d146 --output "$U/entry_check_01"。12 个历史事件表一致，9 对同输入中性比较全数组一致，18 个运动交接正对照通过，最大缩放差 1.19×10⁻¹⁴。4a565e6f 执行 python -u scripts/research/compare_network_entry13.py --entry-pin 7893823558ca63dd4664c7dcb22a6b1a2522a9be668cea835cfc74e50a92d146 --check-pin b9e4d154a1699058ca4ed29be5056d08b5155dfd03c505b91d9f7b0b5ba7a608 --output "$U/entry_compare_01"。311 个数组、13260 个旧叶字段与 5 份离线表完全一致，18 份时钟和 36 份末端账均核验。6 份部分门有末端待发。见 logs/entry{,_check,_compare}_01.txt。
- fd3f19bd 执行 python -u scripts/research/assemble_network_cycle13.py --output "$U/current_01"。独立复核角色另报告一处零交互假反号。在替换前追加 interaction_review_protocol.md。56261e9b 执行 python -u scripts/research/check_network_contrast_arithmetic.py --output "$U/interaction_review_01"。原始 all 及 common 合计 24288 行、固定分母复算 966 行、联合门槛表 828 行，均没有符号或可估性不符。60 个图点的交互用逐单元有理数复核相符。2928 个可计算的旧表复制对照未出现假非零。另构造 100 μs 的两单元 400 ms 记录，首峰 10 ms，DD=UD 及 DU=UU。长列各 31 峰，间隔各为交替 10/15 与 5/15 ms，短列间隔为 5/5 与 5/30 ms。用数学求和得第一门槛旧式残差 +5.55×10⁻¹⁷。用 cell_endpoints 后转 interval_support 的版本在 3、11、31 峰时分别为 −8.33×10⁻¹⁷、+5.55×10⁻¹⁷、+5.55×10⁻¹⁷，精确均为 0。见 logs/interaction_{review,pair}_01.txt。两个分支的 CV2 逐间隔累加方式有差异。
- 8ab91779 执行 python -u scripts/research/assemble_network_cycle13.py --output "$U/current_02"，新增明确的零效应失败记录。0c08d7d0 用 python -u scripts/research/verify_network_cycle13.py、核对原件与历史副本后逐文件替换四个维护副本，再加 --aliases 核验。353 对源码路径和版本、397 个输入、122 项引用涉及 105 份文件，33 项反例均拒绝。见 logs/current{_check,_aliases}_01.txt。索引单独生成和核查，下一项为正式修复四态算术和暂停的可估性。

### 2026-12-26 02:42–02:47 UTC · 第十四轮接续与四态舍入

- 在 d587e3c9 收取会话 80038。python scripts/research/index_network_evidence.py --verify "$R/receipt_index.json" 已核对快照 47d385f4、HEAD 与落盘 7169 个跟踪文件，共 500480140 字节。清单 SHA256 为 a89d535b9c5252a686dc5a922261633a9c7c349db6fd6ec8d7ea6940ec780297。分支和进程已复查。第七轮两份子任务已在第八轮归并，未重新派发。历史 raw/ 目录未纳入。
- 75c6b544 归档 [首轮独立复核](cycle_14/readout_peer/brief_zh.md)，脚本、22 个校验项目、47 份固定 Git 对象及当前工作副本一致。见 cycle_14/logs/readout_peer_01.txt。36 条候选判据原先 14 过、22 未过，未调用网络。新例及分层判据见 [审查方案](cycle_14/readout_protocol.md)。
- 71554a99 执行 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_contrast_math.py --tb=short。旧版 31 未过、25 通过。首个工具编辑字符串转义错误，未应用。91824a2d 修订计算后，同命令 56 项通过。扩至 test_full_network_{contrast_math,endpoints,interval_support,refinement,mechanism,exchange_origin,port_observer,source_ports,rescore,support_audit}.py 共 177 项通过，47.17 秒。见 logs/contrast_{before,after,group}_01.txt。标量按给定数精确相减，群体对比直接按入选单元已表示值汇总后作差，最后各自舍入。上游测量及模拟量仍有不确定性。下一步核验离散暂停窗口和接入身份，再重读旧档及同行门槛。

### 2026-12-26 02:47–02:51 UTC · 离散窗口与两个独立复核包

- 6cd14ac6 冻结 [额外窗口用例](cycle_14/window_addendum.md)。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_window_geometry.py --tb=short，旧版 26 项未过，48 项通过。3 个评分入口 × 4 个步长 × 2 个起点在临界宽未按严格可观测性排空，另有两个 0.1 ms 单 tick 交换在首个 DD 端口被误拒。a4e5a071 改用最早可能的首个尖峰及整数 tick 算得的实际观察宽度，同命令 74 项通过。两组 0.3 ms 各含四个状态，假刺激和合成门分别作为两种输入，每次保留默认中性与行为缺测。见 cycle_14/logs/window_{before,after}_01.txt。
- d587e3c9 的 [端口审查](cycle_14/port_peer/REPORT.zh.md)和[行为审查](cycle_14/behavior_peer/INDEX.md)各有独立冻结判据及原始程序，核对各 22 和 18 个 Git 对象。见 logs/associated_peer_01.txt。端口审查另见长时钟矩精度和极小塑性峰的冲突。行为审查的主要三组追加例和首例均保留，试次等权、落步合并与前后配对影响方向，极限速度差可溢出。完成当前身份复核后分项检验。

### 2026-12-26 02:51–02:57 UTC · 神经输入、固定名单与状态身份

- bbc76c48 执行 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_readout_inputs.py --tb=short。新要求中 113 未过、53 已过。包括应报 ValueError 却报其他异常的负例，及同一 tick 两种合法表示被误判乱序的正例。df35c186 加入完整事件核查与共享分母检查，原命令 166 项通过。check_network_integrators.py 的旧档计算改以原始序列的整数长度单独提供计数，避免与 CV 共用浮点 dtype。扩至 test_full_network_{readout_inputs,contrast_math,window_geometry,endpoints,interval_support,refinement,mechanism,rescore,support_audit,run_clock}.py 共 441 项通过。见 cycle_14/logs/readout_{inputs_before,inputs_after,group}_01.txt。
- 089c0006 冻结 [状态身份检查](cycle_14/receipt_protocol.md)。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_exchange_identity.py --tb=short 旧版 54 未过、3 已过。45 项在故障首态后仍进入下一态，7 项直接完成错误交换，另有 2 项异常类型或新字段缺失。f1fd8859 加入逐态请求和原生元数据、固定 GID 与端口数组检查，同命令 57 项通过。扩至 test_full_network_{exchange_identity,window_geometry,mechanism,exchange_origin,endpoints,interval_support,refinement,port_observer,source_ports,contrast_math,readout_inputs}.py 共 459 项通过。见 cycle_14/logs/exchange_{identity_before,identity_after,group}_01.txt。同行初报同一快照 36/36，待收证据。检查在已有运行回执和返回对象之间验证一致性，不能认证外来数据的生物学来源。下一项按 [旧档复核要求](cycle_14/archive_protocol.md) 无仿真重读。

### 2026-12-26 02:57–03:03 UTC · 24 份旧档重新评分，固定判据未通过

- eb0f35ec 登记口径。ed9e14a3 执行 python -u scripts/research/check_network_cell_reductions.py --output "$X/cell_reductions_01"，首次读取把差值当成 readouts 子键，留下计划和失败日志。9a2f1168 只纠正字段路径，增加 tests/unit/test_full_network_readout_archive.py，先测字段和方向漂移，1 项通过。相同命令另写 02，退出 1。两个日志见 cycle_14/logs/cell_reductions_{01,02}.txt。
- [完整复核](cycle_14/cell_reductions_02/receipt.json)含 5440512 个逐单元位置，2602190 处按指标不可估。独立公式最大缩放差 1.251×10⁻¹⁵，间隔矩最大乘积 135492096327，未超出连续整数范围。原 736 项 CV 和 CV2 旗标未变，828 行联合表无符号和缺失变动。全分解 24288 行出现 8 项方向或精确零差异，固定名单 966 行另有 4 项。12 个位置涉及四个不同对比，均需从事件直接裁定。事后重切时 100.1 ms 可估数归空，100.2 ms 恢复 92 和 113 个，见 windows.csv。判据未变。下一项见 [整数方向审查](cycle_14/event_direction_protocol.md)。
