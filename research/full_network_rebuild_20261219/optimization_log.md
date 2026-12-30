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

- 版本 969dafe8 后按 cycle_03/protocol.md。python scripts/research/verify_network_release.py --output research/full_network_rebuild_20261219/cycle_03/nest_release ，20 条化学通路的历史读回字段无差异，两次固定刺激时间序列的真实 NEST 3.9.0 权重记录和独立资源递推最大差 3.56e-15 以内。IO 电连接由原历史 0.15 变为工程零权重，未进行电耦合等效。NEST 只核对突触，不核对全脑电生理。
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

- 19ad2e45 → 12d716b3。Z=research/full_network_rebuild_20261219/cycle_10。按 smoke_protocol.md 用 python scripts/research/audit_network_entry.py --output "$Z/entry_01" 运行 20 条 20 ms、0.5 ms 分块，MP、Euler、种子 20261219，步长 0.1/0.05/0.025 ms，含新部分格门。旧方案摘要 ce0704e36faee4cf1ea4a40c83af3fbb304224f371a37c19f74b563689be38be。短程 MN 均无峰，事后补充检查另记 smoke_protocol_with_motor.md，复用第六轮有指令的 20 条运动记录。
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
- 7475d1af → abf63e00。python scripts/research/check_network_fine_repair.py --output "$W/fine_long_01"。MP、第十轮种子 202612271 的 Euler 0.025 ms DD、指数中点 0.05 ms UU 各 5 s，共 999868 个有序事件保持不变，接触数均相同。每份 stats 的 54096 个值中各有 337 个末位差异，最大相对差分别为 2.97e−13、1.25e−13 以内。只用于两个版本对照。python scripts/research/audit_network_entry.py --output "$W/entry_01" 新内核 20 个短程，采用第十轮 3 个网格、4 条件和部分格门。python scripts/research/check_network_entry.py --source "$W/entry_01" --sha256 00b0edf7cf7f814f2c7e22e249f24849402cd3d468a86be1fe00f420e844e786 --output "$W/entry_check_01"。12 个旧输入逐事件一致、9 对同输入 H/D 全数组相同，最大缩放差 1.19e−14 以内。下一步比较两版本全部入口数组并记录结构与实际活跃的区别，之后全量回归。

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

- e200a709 固定 clock_precision_protocol.md。7323c428 归档 python scripts/research/check_network_replay_clocks.py --output "$U/clocks_before_01" 及 python -m pytest -q -p no:cacheprovider tests/unit/test_full_network_replay_clocks.py --tb=short，旧版 297 项中 30 项失败，20 个组合受未来样本影响，44 项歧义测试中 32 项失败；单元组旧版 38 失败、45 通过。记录时间平移，无随机抽样。两点 9 ps 和普通 30 μs 步五点反例来自同一独立角色，不当作不同资料源。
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
- f112cdb4 执行 python -u scripts/research/check_network_long_train.py --output "$U/long_train_01"。按预登记在新副本复用原角色脚本，差异见 adapter.diff。20 kHz 180 s 的同一 14400 峰分别以 120717、131072、131073、135116、163918 字符记录，五项读数一致。8、20、25 kHz 跨记录核对 810 项，最大绝对差 2.22×10⁻¹⁶。20 个成功分区及 13 个失败核对一致，13 组条件输入中仅等值混写改为通过。见 logs/long_train_01.txt 及 long_train_01/isolated.zip（722 件）。无网络仿真。下一项固定外加事件的物理时刻，保留原六格比较和失效方向。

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

- 8703d614 执行 python -u scripts/research/audit_network_entry.py --output "$U/entry_01"。按 maintenance_protocol.md 运行 MP 20 ms、种子 20261219、三步长、四条件与部分门控。d5fcd18d 执行 python -u scripts/research/check_network_entry.py --source "$U/entry_01" --sha256 7893823558ca63dd4664c7dcb22a6b1a2522a9be668cea835cfc74e50a92d146 --output "$U/entry_check_01"。12 个历史事件表一致，9 对同输入中性比较全数组一致，20 个运动交接正对照通过，最大缩放差 1.19×10⁻¹⁴。4a565e6f 执行 python -u scripts/research/compare_network_entry13.py --entry-pin 7893823558ca63dd4664c7dcb22a6b1a2522a9be668cea835cfc74e50a92d146 --check-pin b9e4d154a1699058ca4ed29be5056d08b5155dfd03c505b91d9f7b0b5ba7a608 --output "$U/entry_compare_01"。311 个数组、13260 个旧叶字段与 5 份离线表完全一致，18 份时钟和 36 份末端账均核验。6 份部分门有末端待发。见 logs/entry{,_check,_compare}_01.txt。
- fd3f19bd 执行 python -u scripts/research/assemble_network_cycle13.py --output "$U/current_01"。独立复核角色另报告一处零交互假反号。在替换前追加 interaction_review_protocol.md。56261e9b 执行 python -u scripts/research/check_network_contrast_arithmetic.py --output "$U/interaction_review_01"。原始 all 及 common 合计 24288 行、固定分母复算 966 行、联合门槛表 828 行，均没有符号或可估性不符。60 个图点的交互用逐单元有理数复核相符。2928 个可计算的旧表复制对照未出现假非零。另构造 100 μs 的两单元 400 ms 记录，首峰 10 ms，DD=UD 及 DU=UU。长列各 31 峰，间隔各为交替 10/15 与 5/15 ms，短列间隔为 5/5 与 5/30 ms。用数学求和得第一门槛旧式残差 +5.55×10⁻¹⁷。用 cell_endpoints 后转 interval_support 的版本在 3、11、31 峰时分别为 −8.33×10⁻¹⁷、+5.55×10⁻¹⁷、+5.55×10⁻¹⁷，精确均为 0。见 logs/interaction_{review,pair}_01.txt。两个分支的 CV2 逐间隔累加方式有差异。
- 8ab91779 执行 python -u scripts/research/assemble_network_cycle13.py --output "$U/current_02"，新增明确的零效应失败记录。0c08d7d0 用 python -u scripts/research/verify_network_cycle13.py、核对原件与历史副本后逐文件替换四个维护副本，再加 --aliases 核验。353 对源码路径和版本、397 个输入、122 项引用涉及 105 份文件，33 项反例均拒绝。见 logs/current{_check,_aliases}_01.txt。索引单独生成和核查，下一项为正式修复四态算术和暂停的可估性。

### 2026-12-26 02:42–02:47 UTC · 第十四轮接续与四态舍入

- 在 d587e3c9 收取会话 80038。python scripts/research/index_network_evidence.py --verify "$R/receipt_index.json" 已核对快照 47d385f4、HEAD 与落盘 7169 个跟踪文件，共 500480140 字节。清单 SHA256 为 a89d535b9c5252a686dc5a922261633a9c7c349db6fd6ec8d7ea6940ec780297。分支和进程已复查。第七轮两份子任务已在第八轮归并，未重新派发。历史 raw/ 目录未纳入。
- 75c6b544 归档 [首轮独立复核](cycle_14/readout_peer/brief_zh.md)，脚本、22 个校验项目、47 份固定 Git 对象及当前工作副本一致。见 cycle_14/logs/readout_peer_01.txt。36 条候选判据原先 14 过、22 未过，未调用网络。新例及分层判据见 [审查方案](cycle_14/readout_protocol.md)。
- 71554a99 执行 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_contrast_math.py --tb=short。旧版 31 未过、25 通过。首个工具编辑字符串转义错误，未应用。91824a2d 修订计算后，同命令 56 项通过。扩至 test_full_network_{contrast_math,endpoints,interval_support,refinement,mechanism,exchange_origin,port_observer,source_ports,rescore,support_audit}.py 共 177 项通过，47.17 秒。见 logs/contrast_{before,after,group}_01.txt。标量按给定数精确相减，群体对比直接按入选单元已表示值汇总后作差，最后各自舍入。上游测量及模拟量仍有不确定性。下一步核验离散暂停窗口和接入身份，再重读旧档及同行门槛。

### 2026-12-26 02:47–02:51 UTC · 离散窗口与两个独立复核包

- 6cd14ac6 冻结 [额外窗口用例](cycle_14/window_addendum.md)。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_window_geometry.py --tb=short，旧版 26 项未过，48 项通过。3 个评分入口 × 4 个步长 × 2 个起点在临界宽未按严格可观测性排空，另有两个 0.1 ms 单 tick 交换在首个 DD 端口被误拒。a4e5a071 改用最早可能的首个尖峰及整数 tick 算得的实际观察宽度，同命令 74 项通过。两组 0.3 ms 各含四个状态，假刺激和合成门分别作为两种输入，每次保留默认中性与行为缺测。见 cycle_14/logs/window_{before,after}_01.txt。
- d587e3c9 的 [端口审查](cycle_14/port_peer/REPORT.zh.md)和[行为审查](cycle_14/behavior_peer/INDEX.md)各有独立冻结判据及原始程序，核对各 22 和 20 个 Git 对象。见 logs/associated_peer_01.txt。端口审查另见长时钟矩精度和极小塑性峰的冲突。行为审查的主要三组追加例和首例均保留，试次等权、落步合并与前后配对影响方向，极限速度差可溢出。完成当前身份复核后分项检验。

### 2026-12-26 02:51–02:57 UTC · 神经输入、固定名单与状态身份

- bbc76c48 执行 python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_readout_inputs.py --tb=short。新要求中 113 未过、53 已过。包括应报 ValueError 却报其他异常的负例，及同一 tick 两种合法表示被误判乱序的正例。df35c186 加入完整事件核查与共享分母检查，原命令 166 项通过。check_network_integrators.py 的旧档计算改以原始序列的整数长度单独提供计数，避免与 CV 共用浮点 dtype。扩至 test_full_network_{readout_inputs,contrast_math,window_geometry,endpoints,interval_support,refinement,mechanism,rescore,support_audit,run_clock}.py 共 441 项通过。见 cycle_14/logs/readout_{inputs_before,inputs_after,group}_01.txt。
- 089c0006 冻结 [状态身份检查](cycle_14/receipt_protocol.md)。python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_exchange_identity.py --tb=short 旧版 54 未过、3 已过。45 项在故障首态后仍进入下一态，7 项直接完成错误交换，另有 2 项异常类型或新字段缺失。f1fd8859 加入逐态请求和原生元数据、固定 GID 与端口数组检查，同命令 57 项通过。扩至 test_full_network_{exchange_identity,window_geometry,mechanism,exchange_origin,endpoints,interval_support,refinement,port_observer,source_ports,contrast_math,readout_inputs}.py 共 459 项通过。见 cycle_14/logs/exchange_{identity_before,identity_after,group}_01.txt。同行初报同一快照 36/36，待收证据。检查在已有运行回执和返回对象之间验证一致性，不能认证外来数据的生物学来源。下一项按 [旧档复核要求](cycle_14/archive_protocol.md) 无仿真重读。

### 2026-12-26 02:57–03:03 UTC · 24 份旧档重新评分，固定判据未通过

- eb0f35ec 登记口径。ed9e14a3 执行 python -u scripts/research/check_network_cell_reductions.py --output "$X/cell_reductions_01"，首次读取把差值当成 readouts 子键，留下计划和失败日志。9a2f1168 只纠正字段路径，增加 tests/unit/test_full_network_readout_archive.py，先测字段和方向漂移，1 项通过。相同命令另写 02，退出 1。两个日志见 cycle_14/logs/cell_reductions_{01,02}.txt。
- [完整复核](cycle_14/cell_reductions_02/receipt.json)含 5440512 个逐单元位置，2602190 处按指标不可估。独立公式最大缩放差 1.251×10⁻¹⁵，间隔矩最大乘积 135492096327，未超出连续整数范围。原 736 项 CV 和 CV2 旗标未变，828 行联合表无符号和缺失变动。全分解 24288 行出现 8 项方向或精确零差异，固定名单 966 行另有 4 项。12 个位置涉及四个不同对比，均需从事件直接裁定。事后重切时 100.1 ms 可估数归空，100.2 ms 恢复 92 和 113 个，见 windows.csv。判据未变。下一项见 [整数方向审查](cycle_14/event_direction_protocol.md)。

### 2026-12-26 03:08–03:19 UTC · 整数事件方向复算与独立核对

- 首次 `event_directions_04` 保留为失败记录。其收据引用了修正前脚本，后窗计数混入全程事件，不能用于方向裁决。修正脚本改为严格按 `(2000,5000]` ms 的整数 tick 计数，未修改历史事件或模型。
- `PYTHONPATH=. python3 scripts/research/check_network_event_directions.py --output cycle_14/event_directions_05` 读取第十轮 `late_01` 的 24 份事件档，输出 276 条群体记录。与历史浮点表有 373 个数值表示差异，其中 371 个只是一轮舍入差异。按旧值与整数有理数的符号和精确零比较，仅 2 条改变，均由旧浮点残差变为整数事件的精确零：Euler 0.025 ms 的 `PC_L/firing_rate_hz/interaction`，指数中点 0.1 ms 的 `Lat_I_local_L/active_fraction/interaction`。不把它们作为非零方向。
- `summarize_event_directions.py` 以纯 Python `Counter` 每个状态只扫描一次，再按固定 GID 聚合。276/276 条独立记录与修正输出一致，0 条失败。结果见 `cycle_14/event_directions_05/independent_summary/summary.json`、`summary_zh.md` 和 `direction_differences.csv`。所有材料均标记 engineering、animal_count=0、biological_validation=false。该复算不能验证疾病、超声或行为效应，只修正离散事件读出的精确零边界。
- 追加边界测试覆盖 0.1、0.05、0.025 ms。左端 tick 排除、右端 tick 保留，非窗口 tick 排除，见 `cycle_14/event_directions_05/window_boundary_check.json`。未改变历史判据。
- 既有三组单元测试先因未设 `PYTHONPATH` 在收集阶段失败，随后按 `PYTHONPATH=src` 重试。当前系统仅有 Python 3.9.9，导入 `dataclasses.field(kw_only=...)` 时收集失败，0 项测试执行。历史收据所用 Python 3.10.12，未改代码或把本次环境失败计为模型回归。
- 使用历史兼容解释器 `/root/.cache/dn-sca-tus-arm64/bin/python3.10` 且设置 `PYTHONPATH=src` 重跑 `test_full_network_contrast_math.py`、`test_full_network_readout_inputs.py`、`test_full_network_window_geometry.py`，296 项通过（6.72 s）。前述系统 Python 3.9 收集失败仍保留为环境记录。
- 完整仓库 pytest（兼容 Python 3.10.12、`PYTHONPATH=src`）运行 19:06，结果 3054 passed、98 failed、14 errors。失败集中在本独立工作树不存在的 `research/open_data_v*/*/raw`、`results/*` 外部资料及跨项目权限模式断言，不能当作全网络模块回归。保留 `cycle_14/logs/full_regression_02.txt`，随后按既有口径只运行 `tests/unit/test_full_network_*.py`。
- 按分支专属范围运行 `PYTHONPATH=src /root/.cache/dn-sca-tus-arm64/bin/python3.10 -m pytest -p no:cacheprovider -q --tb=short tests/unit/test_full_network_*.py`，2545 项全部通过，耗时 226.37 s。日志见 `cycle_14/logs/full_network_regression_01.txt`。这是本轮可采纳的全网络工程回归结果。
- 唤回 `/root/neural_readout_14` 后核对其归档包 `cycle_14/neural_accept_peer/neural_accept14_f1fd8859.tar.gz`，SHA256=`eb8f3b0670bf888f736301c46f72bdd27c61e19e26c195822a65ee8cde9f3509`；在 `bundle/` 中执行 `sha256sum -c SHA256SUMS`，25 项全部通过。无主线文件变更。

### 2026-12-26 03:52–04:01 UTC · 当前 HEAD 同行 gate 迁移与裸接口最小修正

- 唤回 `/root/neural_readout_14` 后仅归并其已完成报告，未重复计算。同行包 `cycle_14/neural_accept_peer/neural_accept14_f1fd8859.tar.gz` SHA256 为 `eb8f3b0670bf888f736301c46f72bdd27c61e19e26c195822a65ee8cde9f3509`。其余风险为整数事件上游舍入导致的 CV/CV2 极小方向不确定性，以及裸离线接口的群体身份和单间隔暂停向量缺口。
- 首次 gate 迁移因隔离目录层级和系统 Python 3.9.9 失败，均保留原日志，未作为模型失败。使用 `/root/.cache/dn-sca-tus-arm64/bin/python3.10`、`PYTHONPATH=src`，将当前 HEAD `4221178e4f262f6058ecb988b82dda226c953d82` 的源码复制到 `cycle_14/current_gate_01/src`，并按 gate 的禁止原生启动约束移除隔离副本中的 `neural_kernel.c`。当前 gate 36/36 通过，`network_runs=0`、`real_samples=0`、`biological_validation=false`。收据见 `cycle_14/current_gate_01/current_gate_receipt.json`。
- 修正 `src/dn_sca_tus/full_network/readout_checks.py`。当外部回执声明冻结 `model_id` 时，`roster` 逐群体核对 manifest 注册 GID 块，拒绝保持总数却交换群体身份的输入。对 `spike_count==2` 的单间隔细胞，要求 `long_pause_fraction` 与 `long_pause_time_fraction` 相等，拒绝不可能的分数向量。无 `model_id` 的通用合成接口保持原有用法。
- 新增两项回归测试 `test_known_model_rejects_cross_population_gid_swap` 和 `test_single_gap_pause_fraction_and_time_fraction_must_match`。定向组 267/267 通过，当前全 `tests/unit/test_full_network_*.py` 为 2547/2547 通过，日志分别为 `cycle_14/logs/gid_pause_fix_01.txt`、`cycle_14/logs/full_network_regression_02.txt`。
- gate 脚本内部仍将历史审查提交写为 `fcce7b6`。本轮未篡改历史脚本，实际当前提交、解释器、gate 结果和源码摘要另存于 `current_gate_receipt.json`。本轮没有网络仿真、动物数据或生物学结论。
- 为核对最后一次源文件状态，再次运行 `PYTHONPATH=src /root/.cache/dn-sca-tus-arm64/bin/python3.10 -m pytest -p no:cacheprovider -q --tb=short tests/unit/test_full_network_*.py`，2547 项全部通过，耗时 245.80 s，最终日志见 `cycle_14/logs/full_network_regression_03.txt`。未启动模型仿真。
- 进一步修正 `exchange_checks.verify_state`，即使部分回执缺少原生字段，也拒绝 `biological_validation=true` 或 `animal_count!=0`。新增非原生部分回执回归，定向 `exchange_identity + readout_inputs` 共 226/226 通过。当前 HEAD gate 再次以更新源码快照复跑，36/36 通过，收据改为 `cycle_14/current_gate_01/gate_result_current2/gate.json`，当前总收据仍为 `current_gate_receipt.json`。
- 修正后的最终全网络回归为 2548/2548，耗时 183.70 s，日志 `cycle_14/logs/full_network_regression_04.txt`。没有网络仿真或真实样本。
- 检查裸入口的群体重叠后，仅对 `summarize_cells` 和 `decompose_cells` 加入命名群体精确分区要求。`matched_refinement` 保留可分析的合法子集语义，未强行要求分区。新增重叠分区反例，定向四组测试 284/284 通过。当前全网络回归 2550/2550 通过，日志为 `cycle_14/logs/full_network_regression_06.txt`。
- 使用更新源码快照再次运行当前 HEAD gate，36/36 通过，最新目录为 `cycle_14/current_gate_01/gate_result_current3/`，总收据已更新。
- 比较 `src/dn_sca_tus/full_network/manifest_v2.json` 与 `models/full_network/full_network_v2.json` 的解析后对象，22 群、2576 单元、50 通路、70876 动态边、46540 注册核心边及全部字段均相同。为区分历史清单和当前脏工作树，新增 `cycle_14/current_source_inventory.json`，登记当前 manifest 哈希、修改文件哈希、测试收据和 `SCA_unspecified`/`biological_validation=false` 边界。
- 针对 EPSC/IPSC 事件导入、重放登记、重放时钟、疾病资料和亚型配对，运行独立回归组 319/319 通过，日志 `cycle_14/logs/synaptic_subtype_regression_01.txt`。均为合成夹具和权限/来源合同测试，没有真实事件导入或网络仿真。
- 针对四路线控制、行为事件导入、身体轨迹和运动时钟，独立回归组 94/94 通过，日志 `cycle_14/logs/route_behavior_regression_01.txt`。短程路线测试属于工程 plumbing，行为接口没有生成身体动力学或真实足底接触数据。

### 2026-12-26 04:26 UTC 起 · 事件级 CV/CV2 精度反例

- 已唤回 `/root/neural_readout_14`，其独立见证包已归档到 `cycle_14/neural_readout_14_event_cv_addendum/`，包内 SHA256 自检通过。四事件单元反例在 `dt=0.1 ms` 下将 DD/UU 的整数间隔设为 `(1,1,14)` tick，将 UD/DU 设为倒序 `(14,1,1)`。精确整数事件的 CV² 为 `507/256`，CV 交互严格为 0；当前浮点单元读出产生 `+4.440892098500626e-16` 的表示残差，closure error 仍为 0。
- 该反例说明 CV 与 CV2 均可能受上游浮点事件顺序影响。该量级的方向不能用作机制方向或疗效方向，必须降级为四舍五入后的工程读出，或改用整数 tick / 区间认证的事件级判据。
- 主工作树未启动网络仿真，未修改疾病参数、超声参数或真实数据边界。离线 CV/CV2 归档复核已完成，仅读取 cycle-10 封存事件，输出目录为 `cycle_14/event_cv_precision_01/`。12 个设置、2760 行状态/交互复核完成，状态读出最大差 `3.28e-16`，交互最大差 `5.20e-16`，超过 `1e-12` 的差异为 0，符号变化和精确零状态变化均为 0。首次脚本在收据收尾时因 Python 3.9 的空列表排序参数错误退出，完整 CSV 已保留，修正后的后处理已生成 receipt、summary 和索引，失败记录见 `logs/event_cv_precision_01.txt`。

### 第十四轮接续 · 整数 tick 读出修正与回归

- `cell_endpoints` 的 ISI CV 改为逐细胞整数间隔矩计算后一次浮点转换，CV2 改为整数间隔的 `Fraction` 精确求和后一次转换。这样倒序但相同的整数间隔序列不再产生表示级交互残差。未改网络、疾病、超声或行为模块。
- 新增倒序 `(1,1,14)` / `(14,1,1)` tick 反例测试及四态零交互测试。定向 endpoints 测试 15/15 通过，相关机制、对比、窗口、输入、重放和支持审计组 289/289 通过，日志为 `cycle_14/logs/event_cv_endpoint_group_02.txt`。
- 兼容 Python 3.10.12 的分支专属全回归 2552/2552 通过，日志为 `cycle_14/logs/full_network_regression_event_cv_fix_02.txt`。以当前源码重建隔离 gate 快照并运行 `gate_result_current5`，36/36 通过，`network_runs=0`、`real_samples=0`、`biological_validation=false`。收据为 `cycle_14/current_gate_03/current_gate_receipt.json`。
- 当前源码清单已更新为 `cycle_14/current_source_inventory.json`。该修正只降低数值读出风险，仍不提供真实动物数据，也不改变 SCA 或 TUS 的生物学证据边界。
- 额外做了 128,800 个合成事件、2576 个单元的读出性能烟测，当前整数路径耗时约 0.48 s，所有 2576 个单元的 CV/CV2 均可估。该值是工程烟测，不代表真实网络性能或生理结果。

### 第十四轮接续 · 固定图架构独立审查

- 新增 `scripts/research/audit_network_architecture.py`，仅读取两份 manifest，不启动后端。独立审查结果位于 `cycle_14/architecture_audit_03/`。
- 两份 manifest 逐对象相同，当前图有 22 个群体、50 条声明通路和 70,876 条生成边。50 条通路的证据层级全部为 `engineering`，没有 `biological` 层级。
- `Golgi_L` 没有任何声明的上游通路，`MF_L→Golgi_L` 和 `Granule_L→Golgi_L` 两个常见小脑回路均缺失。由 Ia/Skin 出发只能到达 21/22 个群体，Golgi 是唯一不可达群体。全部群体在声明图上仍可找到到 MN 的有向路径，这只反映工程代理图的可达性。
- 未自动补边。补充 Golgi 上游需要直接文献证据、连接权重、细胞身份和独立电生理约束。当前“完整网络”应降级为固定 reduced scaffold，不能表述为生物学完整小脑网络。

### 2026-12-26 05:08–05:10 UTC · 账号切换后恢复核对与证据归档

- 通过 `followup_task` 联系原子任务 `/root/neural_readout_14`（`01a2b031-d323-7b42-9cd2-ca9046812ee2`）。该任务已完成暂停前工作，确认没有新计算、没有主线变更。原 36/36 gate 同行包 SHA256=`eb8f3b0670bf888f736301c46f72bdd27c61e19e26c195822a65ee8cde9f3509`，新增 CV 事件级反例包 SHA256SUMS=`ea59e7a3207afab10b42d6fb5d35a6948be0c5d3b020bf751c4b67266b8c2b83`。未决风险为外部浮点 CV/CV2 数组的极小表示方向和裸离线入口的身份/暂停向量边界。
- 核对分支 `codex/full-network-rebuild-20261219`、工作树状态和相关进程。未发现 `dn_sca_tus` 或 `full_network_rebuild` 运行中的项目计算。系统中其他项目的后台任务未触碰。
- 归档第十四轮去留矩阵 `cycle_14/decision_status_20261226.md` 和固定图审查 `cycle_14/architecture_audit_03/`。矩阵的当前判断是：科学问题 Keep，固定 reduced scaffold Revise，生物学完整网络主张 Rebuild，SCA profile Stop，超声模块 Revise，行为闭环 Rebuild，其余仅保留工程证据。
- 新增 `cycle_14/current_working_tree_manifest.json`，记录第十四轮 1,460 个证据文件、13,784,602 字节及逐文件 SHA256。该清单涵盖当前工作树证据，明确排除 `raw/` 和清单自身。顶层 `receipt_index.json` 仍保留先前已固定 Git 快照，不被当前未提交工作树冒充为新快照。
- 本次只做状态核对与证据归档，未启动网络仿真、未接入动物数据、未修改疾病或超声参数。
- 轻量收尾核对首次断言把 gate `failed` 误当列表，发现实际收据类型为整数 `0` 后立即修正并重跑。`git diff --check`、兼容 Python 3.10 的 `py_compile`、架构字段、36/36 gate、两份同行包 SHA256 均核对通过。该脚本口径错误保留在本日志中，不影响模型或收据。

### 2026-12-26 05:13–05:16 UTC · 公共 SCA1 资料与当前疾病边界独立核对

- 新增 `scripts/research/audit_public_sca1_constraints.py`，只读取已锁定的 GSE211678、GSE246183 及其动物级伪批量、元数据纠正和粗身份审查收据，并核对当前 manifest 仍为 `SCA_unspecified`。输出见 `cycle_14/public_sca1_constraint_audit_01/receipt.json` 和 `REPORT_zh.md`。
- 资料可保留为 public-neighbor disease-state prior。GSE211678 是 12 周全小脑转录组，GSE246183 是 5、12、18、24、30 周 DCN 细胞级转录数据，含作者纠正的两个批次。它们没有外侧核功能电生理或超声记录，30 周也不等同于计划中的八月龄外侧核脑片队列。
- 通过 `tests/unit/test_public_sca1_constraint_audit.py` 2/2。收据固定 `model_animal_count=0`、`network_runs=0`、`biological_validation=false`，并显式阻断转录表达到电导、投射亚型、超声响应和疗效的外推。
- 该审查没有激活 SCA1 profile，没有修改模型参数，也没有启动网络仿真。当前疾病模块继续保持 Stop，等待年龄匹配、细胞身份可靠且含功能测量的病鼠数据。
- 首次 `sha256sum -c cycle_14/public_sca1_constraint_audit_01/SHA256SUMS` 在项目根目录执行，因清单内使用相对文件名而出现路径失败。未把该失败当作证据失败，改在收据目录内重跑后 `receipt.json` 与 `REPORT_zh.md` 均为 OK，随后完成 `git diff --check`、`py_compile` 和机器可读收据复核。

### 2026-12-26 05:16–05:18 UTC · 超声路线多靶群覆盖审查

- 新增 `scripts/research/audit_tus_route_target_coverage.py`，读取当前 manifest 与 `route_controls.py`，核对每条路线的声明靶群和实际代表性注入靶群。结果见 `cycle_14/tus_route_target_coverage_01/`。
- `direct_lcn` 声明 `Lat_E_L`、`Lat_I_local_L`、`Lat_I_NO_L`，当前控制只注入 `Lat_E_L`。`sensory_auditory` 声明 `MF_L`、`IO_L`，当前只注入 `MF_L`。`off_focus` 声明 `PC_L`、`IO_L`、`CFA_L23E_R`，当前只注入 `PC_L`。
- 该差异不是自动修复项。当前 `AcousticExposure` 是单靶群工程接口，不能把代表性路线夹具写成多群体声场。新增测试 1/1 通过，收据固定 `representative_engineering_controls_only`、`network_runs=0`、`biological_validation=false`。
- 在获得群体特异 transfer function、独立声场配准和每个声明靶群的神经响应前，不扩展到多靶注入，也不以路线输出排序直接或感觉机制。
- 新增公共资料和路线覆盖相关测试与既有接口测试的组合回归为 33/33 通过（`test_public_sca1_constraint_audit.py`、`test_tus_route_target_coverage_audit.py`、路线、亚型和突触接口）。未启动网络仿真。
- 组合收尾命令再次从项目根目录调用两个子目录的 `sha256sum -c`，相对文件名导致两组文件暂时显示无法读取。随后分别进入各收据目录重跑，四个文件均为 OK。33 项组合测试仍为通过，未影响源码或证据。

### 2026-12-26 05:19–05:20 UTC · 要求逐项完成度核对

- 新增 `cycle_14/requirement_audit_20261226.md`，逐项核对当前目标中的十项工程优先级。结果显示连接合同、事件精度、接口、留出合同和收据已达到工程阶段，疾病 profile、超声机制、行为闭环和独立动物验证仍缺真实证据。
- 该核对没有把工程通过升级为科学结论，并明确顶层 `receipt_index.json` 仍是旧 Git 快照，当前未提交材料由 `current_working_tree_manifest.json` 单独记录。

### 2026-12-26 05:20–05:23 UTC · 实测声学先验来源链审查

- 新增 `scripts/research/audit_acoustic_provenance.py`，验证用户实测声场归档的原始 receipt、prior-load receipt 和当前 manifest 边界。结果见 `cycle_14/acoustic_provenance_audit_01/`。
- 先行版本把 full-network 的 prior-load receipt 误传给只接受原始声场 receipt 的 `load_measured_field_prior`，按设计被拒绝并保留该失败。修正后使用原始 `research/ultrasound_parameter_audit_20261219/receipt.json`，同时核对 prior-load receipt 的来源哈希，单元测试 1/1 通过。
- 当前可保留 0.48 MHz 中心频率、0.5 MHz 名义频率、XY/XZ mV 输出范围和颅骨表衰减比作为工程先验。manifest 仍不填写脑内 Pa、PRF 或 duty cycle，direct 路线仍是 `pending`/`cell_type_transfer_pending`。
- 该审查没有把 mV 转为 Pa，没有估计温升，没有拟合细胞 transfer function，也没有启动网络仿真。
- 声学先验审查已加入 `current_source_inventory.json` 和去留矩阵。当前模型仍不把实测 mV 输出转换为 Pa 或细胞电导。
- 声学来源、公有 SCA1、路线靶群覆盖与既有路线/亚型/突触接口组合回归为 34/34 通过，三个新增收据目录的六个报告文件逐目录 SHA256 核对均为 OK。

### 2026-12-26 05:24–05:26 UTC · TUS fraction 字段历史收据核对

- 新增 `scripts/research/audit_tus_fraction_consistency.py`。历史多种子收据中三个路线的 `tus_active_fraction=20.0` 与 `tus_active_time_fraction=0.5` 不一致，属于旧字段单位混用，不能直接作为当前读数。没有覆盖历史文件。
- 当前代码用 1 ms、种子 7 的 H_TUS direct 工程烟测复核，两个 fraction 都为 0.5，`tus_effective_blocks=1.0`，动态后端为 2576 单元、70,876 边。该烟测只验证收据字段，不支持声学剂量或生物学疗效。
- 新增测试 1/1 通过，收据和历史 SHA256 均保留。该问题已降级为历史收据解释风险，当前 runner 合同一致。
- 声学来源、公有 SCA1、路线靶群覆盖、fraction 历史收据与既有路线/亚型/突触接口组合回归为 35/35 通过，四个新增收据目录共八个报告文件逐目录 SHA256 核对均为 OK。
- 将公共资料、声学来源、路线靶群覆盖和 fraction 历史收据四项新增边界补入 `cycle_14/requirement_audit_20261226.md`，使十项优先级核对表覆盖本轮全部新增发现。
- 因 fraction 审查实际运行了一个 1 ms 工程烟测，已把 `current_source_inventory.json` 与 `current_working_tree_manifest.json` 的 `network_runs` 更新为 1，并注明该运行无真实样本且 `biological_validation=false`。此前的 0 计数未继续保留为当前状态。
- 运行烟测来源一致性脚本时先把 `current_source_inventory.json` 当作含顶层 `biological_validation`，触发字段缺失。核对后发现旧清单只在 `scaffold` 下登记该字段，已补充顶层 `biological_validation=false`，并用正确字段路径重跑通过。此脚本失败仅是清单字段读取错误，未影响模型或烟测收据。
- 公共 SCA1 审查收据新增 `sca1_public_trend_index.csv`，按 v28 预先定义的 `h5`、不排除低细胞数、`large_robust_trend=True` 规则导出 42 行年龄分层趋势。该索引只作表达趋势资料库，明确不作功能参数表或电导映射。
- 重新生成趋势索引后，`sha256sum -c` 的 receipt、报告和 CSV 三项均为 OK，公共资料测试 2/2 通过，未改变活动疾病 profile。
- 趋势索引进一步按预先定义的 42 行规则检查年龄方向，发现 Best1、Gabrb2、Gabrd、Hcn4、Kcnn1 和 Trpc6 在不同年龄方向反转。该结果支持保留年龄分层先验，反对用一个年龄无关的表达比例直接生成疾病电导。

### 2026-12-26 05:34–05:38 UTC · CV/CV2 事件级精度合同标签

- 账号切换后通过 `followup_task` 核对 `/root/neural_readout_14`，该原子任务已完成且没有运行中的计算。未重复启动仿真或审查分支。
- 根据其保留的四事件倒序反例，只增加读出证据标签，没有改变模型图、疾病参数、超声参数或已有数值。`contrast_math.py` 新增 `precision_contract`，`mechanism.describe_readout` 和 `interval_support` 现在明确登记 `event_time_basis=integer_neural_ticks`、CV/CV2 的转换路径和 `event_level_direction_certified=false`。
- `direction_rule` 明确规定，CV/CV2 的方向只能按已表示的 binary64 单元值使用；相同整数间隔序列在事件级真值上必须给出零交互。该标签不能替代事件级有理数或误差区间数据，也不能支持疾病、超声疗效、机制因果或行为结论。
- 兼容 Python 3.10.12 的定向测试 `test_full_network_contrast_math.py` 与 `test_full_network_interval_support.py` 为 85/85 通过。首次使用系统 Python 3.9.9 的收集失败保留在 `cycle_14/logs/event_precision_contract_01.txt`，不是模型回归。随后兼容解释器的失败修正和最终结果见 `event_precision_contract_03.txt`、`event_precision_contract_04.txt`。
- 新证据目录为 `cycle_14/event_precision_contract_01/`，receipt、中文报告和 SHA256 自检均通过。`current_source_inventory.json` 与 `current_working_tree_manifest.json` 已更新，当前清单 1482 个 cycle_14 文件、13,827,881 字节；`network_runs=1`、`real_samples=0`、`biological_validation=false` 保持不变。
- 因本轮修改了机器可读读出标签，建立新的隔离 gate 快照 `cycle_14/current_gate_04/`，复制当前工作树源码并移除 `neural_kernel.c`，没有启动原生后端。当前 gate 36/36 通过，`network_runs=0`、`real_samples=0`、`biological_validation=false`。收据、日志和 SHA256SUMS 已保存，`current_source_inventory.json` 已将最新 gate 路径更新为 `current_gate_04/current_gate_receipt.json`。
- 复查发现未知的端口或外部指标不应自动继承整数事件时基。已将 `precision_contract` 的未知指标标为 `not_declared_for_metric`，保留上一版 `event_precision_contract_01/` 作为历史证据，当前修正版 receipt 和报告位于 `cycle_14/event_precision_contract_02/`。定向测试仍为 85/85，基于当前源码的隔离 gate `current_gate_05` 为 36/36。该改动只是标签边界修正，没有启动网络仿真或引入真实数据。
- 为未知指标时基边界增加了单元测试 `test_unknown_metric_does_not_inherit_event_clock_claim`。当前精度合同定向测试为 86/86，修正版证据归档到 `cycle_14/event_precision_contract_03/`。`current_source_inventory.json` 和工作树清单已更新，旧版 01/02 收据保持不变以便追溯。
- 为核对 schema/精度标签没有影响裸输入和交换身份边界，运行 `test_full_network_readout_inputs.py` 与 `test_full_network_exchange_identity.py`，228/228 通过（3.13 s），日志见 `cycle_14/logs/precision_contract_identity_regression_01.txt`。该回归仍只使用合成夹具，没有网络或动物数据。
### 2026-12-26 05:58–05:59 UTC · 文档主张边界审查

- 审查 `MODEL_VARIANTS.md`、`MODEL_CARD.md`、README 和当前重构规范。旧文件保留 `validated`、`validated surrogate` 等历史标签，但模型卡把 `validated` 限定为软件和当前抽象层工程验证，当前架构文档明确 SCA-like 不是已验证亚型。
- 当前第十四轮去留矩阵继续标记固定 reduced scaffold、`SCA_unspecified`、`biological_validation=false`、行为闭环未完成。没有发现活动代码把历史标签升级成疾病、超声疗效或行为结论。文档风险和来源哈希记录在 `cycle_14/document_claim_audit_01/`。
### 2026-12-26 10:28–10:30 UTC · 动物级分割与独立留出接口复核

- 用户要求继续后，优先复核动物级数据分割和留出接口，没有重复全网络仿真。`test_full_network_cohort.py` 与 `test_full_network_holdout_access.py` 在兼容 Python 3.10.12 上共 72/72 通过，日志见 `cycle_14/logs/animal_holdout_recheck_01.txt`。
- 复核确认窝别不能跨 split，D_TUS 在前瞻开发阶段被阻断，留出 payload 复用、模型/预处理替换、跨 split 访问和未完成冻结均拒绝；实测证据仍需外部 custody。
- `animal_split_adversarial_receipt.json` 继续明确为 synthetic split-contract test。新 receipt 和报告在 `cycle_14/animal_holdout_recheck_01/`，不产生真实动物或生物学验证证据。
### 2026-12-26 10:33–10:34 UTC · 行为接口与身体模型复核

- 继续执行后复核行为、身体、平衡木计划、视频事件和运动统计接口。第一次命令误用了不存在的 `test_full_network_beam_trial.py` 文件名，收集阶段失败且没有运行测试，日志 `cycle_14/logs/behavior_recheck_01.txt` 原样保留。
- 使用实际存在的测试文件重跑后共 194/194 通过，日志 `cycle_14/logs/behavior_recheck_02.txt`。缺行为数据时 `incomplete=true`、`valid_steps=0` 边界仍保持，缺少身份、接触事件、轨迹或观察窗口时不会补填结果。
- 新 receipt 和报告在 `cycle_14/behavior_recheck_01/`。这项复核只证明接口和失败关闭行为，不产生肌肉动力学、足底接触、真实视频、SCA 行为或超声疗效证据。

### 2026-12-26 10:38–10:40 UTC · EPSC/IPSC、重放与事件时钟接口复核

- 继续执行后复核 `test_full_network_synaptic.py`、重放登记/绑定、重放时钟、条件访问和事件时钟接口，共 214/214 通过。收据、中文报告和逐文件哈希位于 `cycle_14/synaptic_recheck_01/`，兼容 Python 3.10.12，未启动网络仿真。
- 该复核确认 EPSC/IPSC 成分身份、来源与记录绑定、显式时钟、重放注册以及 holdout/D_TUS 访问合同仍能拒绝不一致输入。首次收据生成误引用不存在的 `event_clock.py`，已保留失败记录并改用实际的 `tus.py` 与 `runner.py`，没有修改模型代码或测试结果。
- 当前没有真实 EPSC/IPSC 波形、钳制质量、液接电位、共同时间轴或病鼠记录进入模型。因此这项通过只属于接口工程证据，不能支持突触机制、SCA 病理、超声疗效或行为闭环结论。

### 2026-12-26 10:45–10:47 UTC · 证据清单刷新与完整性复核

- 将 `synaptic_recheck_01` 登记到 `current_source_inventory.json`、`requirement_audit_20261226.md` 和本日志，并重新生成 `cycle_14/current_working_tree_manifest.json`。当前清单包含 2,297 个证据文件、20,162,555 字节，明确排除 `raw/` 和清单自身。
- 对清单内 2,297 个文件逐一复算大小和 SHA256，结果无缺失或不一致；`synaptic_recheck_01/SHA256SUMS` 在其目录内核验通过。`git diff --check`、当前修改源码 `py_compile` 和 JSON 语法核对通过。
- 该收尾只验证证据链完整性，没有启动网络仿真，没有接入真实动物数据，也没有改变任何疾病、超声或行为参数。

### 2026-12-26 10:50–10:52 UTC · 源清单哈希陈旧项修正

- 对 `current_source_inventory.json` 的 18 项 `supplemental_source_sha256` 逐项回查时发现，`scripts/research/audit_public_sca1_constraints.py` 与 `tests/unit/test_public_sca1_constraint_audit.py` 两项哈希已经落后于当前工作树文件。该问题只影响清单新鲜度，未改变公共资料收据、模型参数或测试结论。
- 已将两项哈希更新为当前文件值，并重新运行所有 18 项源文件哈希核对。后续重新生成工作树清单并逐文件复算，避免把旧清单误当成当前源码证明。

### 2026-12-26 10:53 UTC · SHA256 路径根审查失败记录

- 对历史 `SHA256SUMS` 做统一目录级核验时，首次命令把 `behavior_peer/SHA256SUMS` 的归档源树路径和 `event_directions_05/SHA256SUMS` 的仓库根相对路径都误按当前目录解析，产生大量“缺失文件”假失败。完整命令、缺失计数和修正路径已保存在 `cycle_14/logs/sha256_scope_audit_01.txt`。
- `event_directions_05` 改从仓库根核验后 9/9 通过；其余 17 份清单按各自有效路径核验通过。`behavior_peer` 的 913 个缺失条目属于保留的历史压缩源树，没有被当作当前工作树损坏。该过程没有修改任何证据或模型文件。

### 2026-12-26 10:56 UTC · manifest 边界字段低成本复核

- 独立读取 `src/dn_sca_tus/full_network/manifest_v2.json` 与 `models/full_network/full_network_v2.json`，两份对象完全相同。当前边界为 2,576 个 reduced 单元、50 条动态通路、70,876 条动态边、20 条注册核心通路和 46,540 条注册核心边，`disease_profile=SCA_unspecified`、`biological_validation=false`、`counts_are_biological_cell_numbers=false`。
- 四条 TUS 路线的 `pressure_pa`、PRF 和 duty cycle 仍全部为空，路线名为 `sham`、`direct_lcn`、`sensory_auditory`、`off_focus`。该复核支持继续阻止压力剂量和细胞 transfer function 外推。
- 首次审计脚本错误地把路线字典直接排序，留下 `TypeError` 记录，随后按实际 `route` 字段修正。失败和修正输出分别保存在 `cycle_14/logs/low_cost_boundary_audit_01.txt` 与 `.corrected.txt`，没有修改模型或参数。

### 2026-12-26 10:58–11:02 UTC · TUS 合成默认入口 fail-closed 修正

- 静态审查 `tus_synthetic_default_audit_01` 证实，`run_route_controls` 原先默认 `pressure_pa=500.0`、`gain_nS_per_pa=1e-5`，在 manifest 的非 sham 路线压力、PRF 和 duty cycle 都为空时仍会构造主动合成暴露。原收据保留 `decision=revise_guardrail`，没有网络运行或真实样本。
- 将 `run_route_controls` 改为要求显式 `synthetic_opt_in=True`。未显式选择时立即拒绝，显式选择时仍允许历史 500 Pa 工程夹具以便回归。新增测试覆盖默认拒绝和显式运行，结果 2/2 通过，其中显式路线测试实际运行四条各 1 ms 的工程路线。`tus_synthetic_default_audit_02/` 记录源哈希、收据和边界，`network_runs=4` 已纳入当前总计。
- 当前源码重建隔离 gate `current_gate_06`，在移除 `neural_kernel.c`、不启动原生后端的条件下 36/36 通过。首次 gate 因未预创建输出目录留下 FileNotFoundError，随后创建目录重跑成功；失败记录保存在 `current_gate_06/gate_current8_initial_failure.log`。该修正只收紧工程入口，没有改动主网络拓扑、疾病 profile、声场标定或真实数据状态。
- 为核对收据修正又重复执行一次同样的路线定向测试。该次仍为 2/2，并再次运行四条各 1 ms 工程路线，单独归档在 `tus_synthetic_default_audit_03/`。当前清单累计工程 `network_runs=9`（fraction 烟测 1 次，加两轮路线测试各 4 次），`real_samples=0`，没有把重复工程运行当成动物重复。

### 2026-12-26 11:07 UTC · 当前工作树状态

- 当前 `current_working_tree_manifest.json` 已纳入 `current_gate_06`、两轮 TUS 合成默认入口复核及全部失败记录，共 2,457 个 cycle_14 文件、21,529,445 字节。逐文件 SHA256、`git diff --check`、源码哈希、JSON 和 Python 语法核对均通过。
- 当前累计 `network_runs=9` 均为工程烟测，`real_samples=0`、`biological_validation=false`。没有运行大规模仿真，没有激活 SCA 亚型，没有进行治疗剂量筛选，也没有修改原始仓库或推送分支。
- `tus_synthetic_default_audit_01` 的 SHA256SUMS 首次使用仓库根相对路径，目录内核验时出现路径错误，已改为目录相对清单并通过；该失败记录追加在审查收据中，没有证据文件损坏。
- 入口保护修改后未重复耗时的 2,552 项全网络回归。当前 gate 和路线定向测试覆盖了本次改动，2,552 项全回归仍标记为修改前最近完整快照，不能被表述为本次入口修改后的全回归。
- 由于 `MODEL_CARD.md` 增加了合成 TUS 入口边界，补做 `document_claim_audit_02`。模型卡、变体表、架构说明和去留矩阵的当前哈希已重新登记，机器可读检查通过，仍保持工程标签、`SCA_unspecified` 和无生物学验证。
- 进一步发现“单细胞标定 surrogate”措辞仍可能暗示已有声学标定，已改为“单细胞工程 surrogate”并明确没有脑内压力或细胞 transfer function 标定。`document_claim_audit_03` 重新登记当前哈希并通过全部主张边界检查。

### 第十四轮恢复后边界审查（2026-12-26 11:41–11:46 UTC）

- 账号切换恢复后先核对分支、工作树和进程，没有发现 `DN_SCA_TUS_full_network_rebuild` 项目计算，也没有重复派发已完成的 `/root/neural_readout_14`。
- 在项目锁定的 `/root/.cache/dn-sca-tus-arm64/bin/python3.10`（Python 3.10.12）下运行恢复后定向测试，10 个测试文件共 **336 passed**。测试覆盖路线 fail-closed、事件端点、读出身份、四态交换、区间支持、声学来源、公共 SCA1 约束、fraction 收据和靶群覆盖。
- 第一次误用系统 Python 3.9，先后得到模块路径缺失和 `dataclasses.field(kw_only=...)` 不兼容。失败日志保存在 `cycle_14/recovery_boundary_audit_01/pytest_targeted.log`，随后使用项目锁定解释器通过。该失败是环境选择问题，没有修改源码或证据结论。
- `current_source_inventory.json` 的 14 项修改源码和 20 项补充源码哈希全部匹配。隔离 gate `current_gate_06` 继续为 36/36，`network_runs=0`、`real_samples=0`、`biological_validation=false`。
- 未显式传入 `synthetic_opt_in=True` 时，`run_route_controls` 在创建 runner 前直接拒绝，未产生网络运行。当前项目进程为空。
- 新增 `cycle_14/recovery_boundary_audit_01/receipt.json` 和 `REPORT_zh.md`，并刷新 `current_working_tree_manifest.json`。当前清单 2,467 个 cycle_14 证据文件、21,539,503 字节，逐文件大小和 SHA256 通过。
- 本轮没有新增真实样本、SCA 亚型、EPSC/IPSC、声压/温升或行为证据。疾病 profile 继续 Stop，超声模块继续 Revise，行为闭环继续 Rebuild。336/336 和 36/36 只能作为工程边界证据。

### 第十四轮恢复后资料接入审查（2026-12-26 11:48–11:50 UTC）

- 复用 `scripts/research/audit_subtype_intake.py` 对当前疾病资料模板进行无动物数据审查。空白模板保持 `pending_metadata`，合成登记保持 `synthetic_interface_only`，没有自动激活 profile。
- 23 个故障注入全部拒绝，覆盖未证实 SCA 亚型、synthetic→animal 升级、疗效方向、RNA 比例、未注册通路、单位错误、重复样本、动物级泄漏、D_TUS 前瞻访问、来源摘要修改、缺失来源、年龄字段错误和错误核团。收据见 `cycle_14/recovery_intake_audit_01/receipt.json`。
- 首次直接调用脚本因未把仓库根目录放入 `PYTHONPATH` 得到 `ModuleNotFoundError: scripts`，已记录于 `cycle_14/logs/recovery_intake_audit_01.txt`。改为 `python -m scripts.research.audit_subtype_intake` 后通过，未启动网络。
- 本审查仍为 `animal_count=0`、`biological_validation=false`、`SCA_unspecified`，不能把资料模板通过解释为 SCA 病理、外侧核生理或超声疗效证据。疾病 profile 继续 Stop。
- 当前 `current_working_tree_manifest.json` 已刷新到 2,496 个证据文件、21,582,149 字节，逐文件记录仍作为未提交工作树证据。

### 第十四轮真实数据接口复核（2026-12-26 11:51 UTC）

- 使用 Python 3.10.12 运行动物登记、尖峰测量、EPSC/IPSC 事件、波形重放和条件输入五组单元测试，共 **234 passed**。
- 该复核覆盖来源绑定、动物级 split、留出访问、细胞/记录身份、事件时间窗、波形保管和条件输入权限。它没有读取真实样本，也没有启动网络或激活疾病 profile。
- 收据见 `cycle_14/recovery_data_interface_01/receipt.json`，日志见 `cycle_14/logs/recovery_data_interface_tests_01.txt`。结果只能证明数据接口的工程拒绝边界，不能证明 EPSC/IPSC 生物学来源、SCA 机制或超声疗效。

### 第十四轮疾病 gate 复核（2026-12-26 11:54 UTC）

- 疾病资料与 subtype pair gate 单元测试共 **56 passed**。未完整资料不会自动激活 profile，独立 source inventory、spike policy 和 D_sham 留出名单必须一致。
- 收据见 `cycle_14/recovery_disease_gate_01/receipt.json`，日志见 `cycle_14/logs/recovery_disease_gate_tests_01.txt`。没有真实动物或网络运行，当前疾病状态仍为 `SCA_unspecified`。

### 第十四轮 Golgi 上游连接证据审查（2026-12-26 11:57–11:58 UTC）

- 对活动 manifest、项目设计合同和开放模型资料进行独立边界核查。当前有 `Golgi_L` 及 `Golgi_to_Granule`，没有 `MF_to_Golgi` 或 `Granule_to_Golgi`，Golgi 是从 Ia/Skin 出发不可达的唯一群体。
- 开放论文 DOI `10.3389/fncom.2019.00035` 支持 Golgi/granule 细胞类别和颗粒层抑制环路的定性背景，但没有给出本课题所需的外侧核相关地址、权重、延迟和 EPSC/IPSC 联合时间轴。项目 `module_contracts.json` 仅是设计计划。
- 决定暂不补边。该决定避免把定性连接存在误写成可执行的生物学连接，也避免增加无法独立校准的参数。审查收据见 `cycle_14/golgi_connectivity_audit_01/`，未启动网络，未修改 manifest。

### 第十四轮恢复后 TUS fail-closed 修正的完整回归（2026-12-26 12:01–12:05 UTC）

- 为避免把入口修正前的旧回归误当作当前证据，在锁定 Python 3.10.12、`PYTHONPATH=src:$PWD` 下重新运行 `tests/unit/test_full_network_*.py`。
- 正确环境下结果为 **2554 passed，0 failed，0 errors**，耗时约 136.15 秒。完整日志位于 `cycle_14/logs/full_network_regression_post_tus_failclosed_01/pytest_with_pythonpath_correct.log`，收据和中文报告位于 `cycle_14/full_network_regression_post_tus_failclosed_01/`。
- 两次未设置工作树导入路径的收集失败保留在同目录日志中，原因均为 `ModuleNotFoundError: dn_sca_tus.full_network`，不计为源码测试失败。
- 本次回归没有新增真实样本，也没有改变 `network_runs=9` 的工程烟测计数。`real_samples=0`、`animal_count=0`、`SCA_unspecified` 和 `biological_validation=false` 保持不变。
- 该结果确认 `synthetic_opt_in` fail-closed 修正没有破坏现有工程接口。它仍不能证明 SCA 病理、超声疗效、直接外侧核作用、机制因果或行为闭环。
- `current_source_inventory.json` 和 `current_working_tree_manifest.json` 已登记本次回归，当前清单包含 2,509 个 cycle_14 文件、21,696,259 字节。未提交、未推送、未修改原始仓库。

### 第十四轮入口数值反例守门与回归（2026-12-26 12:07–12:10 UTC）

- 对 `run_route_controls` 做低成本故障注入时发现 Python `bool` 会被当作数值压力或增益接受，且非有限值和负值可能延后到下游才被拒绝。入口现在显式拒绝布尔、NaN、无穷和负的合成压力/增益，避免非法工程参数绕过 `synthetic_opt_in` 合同。
- 新增 6 类输入故障测试，连同原有路线测试共 **8/8 定向测试通过**，日志见 `cycle_14/logs/route_controls_numeric_guard_01.txt`。
- 由于修改了源码，重新运行完整 `tests/unit/test_full_network_*.py`，结果为 **2560 passed，0 failed，0 errors**，耗时约 137.27 秒。收据见 `cycle_14/full_network_regression_numeric_guard_01/receipt.json`。
- 本轮没有读取真实样本或启动额外网络烟测，`network_runs=9`、`real_samples=0`、`animal_count=0`、`SCA_unspecified` 和 `biological_validation=false` 保持不变。该修正只提高工程入口的失败关闭能力，不改变疾病、超声或行为证据等级。

### 当前源码隔离 gate 复核（2026-12-26 12:12 UTC）

- 针对路线入口数值守门后的工作树，复制当前源码到隔离目录并移除 `neural_kernel.c`，运行离线 gate。结果 **36/36 通过**，`network_runs=0`、`real_samples=0`、`biological_validation=false`。
- 新收据位于 `cycle_14/current_gate_07/current_gate_receipt.json`。该 gate 只检查读出、交换身份、事件边界和外部输入拒绝，不启动原生网络，也不能替代真实动物验证。
- `current_source_inventory.json` 已把当前 gate 更新为 `current_gate_07`，工作树清单随之刷新。未提交、未推送、未合并。

### TUS 默认入口无启动断言（2026-12-26 12:14–12:16 UTC）

- 新增 runner 构造哨兵测试，验证未显式 `synthetic_opt_in=True` 时路线控制在创建 `FullNetworkRunner` 之前即失败，避免未标定路线产生隐藏网络运行。
- 定向测试 **9/9** 通过，完整 `tests/unit/test_full_network_*.py` 回归 **2561/2561** 通过，日志和收据见 `cycle_14/logs/route_controls_numeric_guard_02.txt` 与 `cycle_14/full_network_regression_numeric_guard_02/`。
- 该反例只强化工程 fail-closed 顺序，没有真实样本、额外网络运行或生物学验证。当前 `network_runs=9`、`real_samples=0`、`animal_count=0`、`SCA_unspecified` 和 `biological_validation=false` 保持不变。

### 收据措辞边界更正（2026-12-26）

- 回查完整单元测试后确认，测试集合确实包含若干合成 `FullNetworkRunner` 调用，尤其是路线控制、交付和事件时钟测试。此前新增回归收据中“network_runs_started_by_test_suite=0”的字段过窄，已移除并改为明确记录 `engineering_runner_calls_in_unit_tests=true`。
- 这些调用只属于工程单元测试，不是动物重复，不读取真实样本，也不改变独立 smoke inventory 的 `network_runs=9` 计数。相关收据与中文报告已同步修正，避免把“未新增独立烟测”误写成“未发生 runner 调用”。

### 持续状态审查（2026-12-26 12:20–12:22 UTC）

- 新增只读状态审查 `cycle_14/continuation_state_audit_01/`，逐项核对固定 manifest、一致性、疾病边界、TUS 未标定字段、Golgi 上游缺边、当前 gate、最新回归和入口守门，共 **18/18** 通过。
- 首次脚本因仓库根路径层级写错而失败，未读取到模型文件，也未启动网络。失败记录保存在 `initial_failure.log`，修正后通过。
- 该审查只整合当前工程状态，没有读取真实动物数据，不能提升 SCA、超声、机制或行为证据等级。

### 当前文档主张边界复核（2026-12-26 12:25–12:26 UTC）

- 重新读取模型卡、变体表、架构说明、重构规范、再审查文档和第十四轮去留矩阵，检查 `validated` 定义、reduced scaffold、`SCA_unspecified`、TUS 工程 surrogate、无压力/transfer 标定、疾病/TUS/行为去留标签，共 **12/12** 通过。
- 首次检查器因使用英文子串匹配中文措辞得到 9/12，未改变文档或模型。失败原因与修正脚本均保存在 `cycle_14/document_claim_audit_04/initial_failure.log` 和 `audit.py`。
- 修正后的收据明确当前文档仍只支持工程主张，不提升为动物、疾病、治疗、机制或行为验证。

### 参数来源与证据层审查（2026-12-26 12:28–12:29 UTC）

- 新增 `cycle_14/parameter_provenance_audit_01/`，核对 `neural_parameters.json` 与两份 manifest 的 SHA256、通路证据层、参数资产中的疾病/TUS字段、未标定工程量说明和中性疾病 profile，共 **9/9** 通过。
- 参数文件明确区分 simulator values、reduced soma 和未标定工程数量。它没有把 SCA profile、超声压力/PRF/duty 或 transfer function 写入默认参数资产。
- 首次检查器因将 `scaffold`/`escape` 子串误判为 SCA 而得 8/9，失败记录和修正脚本已保留。该错误没有修改模型或参数。
- 这项审查只确认哈希与标签边界，不把文献引用或模拟器数值升级为实测生理。

### 2026-12-26 12:33–12:35 UTC · 工程敏感性独立时长复核

- 对上一轮 `engineering_sensitivity_01` 的 5 ms 零差值结果做独立低成本复核，固定 seed=5、`D_sham`、同一 manifest 和中性基线，运行 5、20、50 ms 三个观察时长，共 15 次合成 runner 调用。中性条件不传入 `DiseaseProfile`，与接口定义一致。
- 5 ms 结果与前一轮完全一致。PC→Lat_E 的 1.2 因子在 20/50 ms 分别使总尖峰减少 2/5、Lat_E_L 减少 2/9。PC 0.8 和两个 MF 因子在这些窗口中没有改变总尖峰。50 ms 中性运行的 `MF_L` 只有 4 个尖峰，而 `PC_L` 有 1150 个尖峰，说明 MF 零差值至少部分受当前工程输入事件稀少影响。
- 该结果把“路径未生效”和“观察窗/输入端点不敏感”区分开。当前不能删除 MF 或把 PC/MF 因子解释为疾病机制。零差值只适用于该 seed、窗口和 synthetic 输入。
- 收据、独立脚本、输出和哈希位于 `cycle_14/engineering_sensitivity_02/`。本项新增 `network_runs=15`，均为工程烟测，`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。
- 下一最高优先级是用登记的真实 MF/PC 事件重放，在固定窗口和独立动物层级输入下检验端点敏感性。无真实波形时不继续扩展通路或优化参数。

### 2026-12-26 12:37–12:39 UTC · PC→DN 通路语义审查

- 只读核查发现 `PC_DN_E` 的历史 `backend_name=purkinje_to_dn_excitatory_glutamatergic` 与 manifest 的 `sign=inhibitory`、`port=IN` 不一致。参数表使用正峰值电导，后端由 `IN` 端口把事件送入抑制性电导项。
- 当前不直接改名，因为该别名同时出现在 manifest、参数、测试和历史收据中，贸然改名会破坏连接合同。新增审查要求以源/靶群、`sign` 和 `port` 解释该路径，禁止从 legacy backend name 推断递质。
- `pathway_semantics_audit_01/` 共 5/5 项通过，未启动网络，`network_runs_started=0`、`real_samples=0`、`biological_validation=false`。这只澄清实现语义，不能证明 PC→DN 的真实递质或机制。
- 为防止未来把旧别名重新当作递质身份，新增 `tests/unit/test_full_network_pathway_semantics.py`，检查 PC_DN_E 的源/靶群、抑制性符号、IN 端口和正峰值电导，定向测试 2/2 通过。
- 语义审查、路线控制和 full-network spec 的联合定向回归为 23/23，通过后未发现合同回归。

### 2026-12-26 12:43–12:44 UTC · 用户声场工作簿独立关键词核对

- 只读扫描用户上传的 15 个声场资料文件，重点检查文本与 Excel 中是否存在可直接用于模型的脑内 Pa、PRF、占空比、温升和细胞 transfer function 字段。工作簿确认包含 XY/XZ 的 mV 输出和颅骨表数据，但修正版词边界扫描没有发现上述可用标定字段。
- 首轮脚本把 `pa` 子串误识别为压力单位，原因是命中 `PART` 和 `PANAMETRICS`。该失败原样保留在 `acoustic_workbook_keyword_audit_01/initial_false_positive.log`，修正版改用词边界并得到空命中。
- 该结果支持继续把资料限制为测量电压场形状先验，不把 mV 转换为 Pa、温升、细胞电导或治疗剂量。关键词缺失不构成对实验过程的反证，仍需设备和脑内标定。

### 2026-12-26 12:45–12:48 UTC · 语义审查后的完整工程回归

- 在新增 PC→DN 语义保护测试后，锁定 Python 3.10.12 并设置 `PYTHONPATH=src:$PWD`，完整运行 `tests/unit/test_full_network_*.py`。
- 结果 **2563/2563 passed，0 failed，0 errors**，耗时约 135.78 秒。收据在 `cycle_14/full_network_regression_after_semantics_01/`，日志在 `cycle_14/logs/full_network_regression_after_semantics_01.txt`。
- 这是工程接口回归，测试中的合成 runner 调用不计入动物重复。`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变，科学去留决策不变。

### 2026-12-26 12:50–12:51 UTC · 四态机制交换分群终点复核

- 使用固定图、seed=17、20 ms 和 common-cell `spike_count`，运行 DD、UD、DU、UU 四态，共 4 次工程 runner。
- 8 个群体（MF、PC、Lat_E、Lat_I_local、Lat_I_NO、IO、Golgi、Granule）均有完整分群读出，四态恒等式全部通过。Lat_E_L 读出为 124/127/136/137，输入贡献 3，内在贡献 12，交互项 -2。
- PC、MF、IO、Golgi 和 Granule 在本合成窗口中没有变化，不能被解释为真实通路隔离或生物学无效。该收据证明分群接口可用，仍不提供 EPSC/IPSC、SCA 机制或超声因果证据。
- 收据在 `cycle_14/mechanism_group_readout_01/`，新增 `network_runs=4`，累计工程运行更新为 28；`real_samples=0`、`animal_count=0`、`biological_validation=false` 不变。

### 2026-12-26 12:52–12:56 UTC · 机制读出窗口探针

- 在 50 ms 四态读出中，Lat_E_L 平均放电率可计算，但 ISI-CV/CV2 四态均无可定义细胞。为区分短窗限制和实现错误，追加了事后标注的 200、500、1000 ms 探针，共 36 次合成 runner。
- Lat_E_L 可定义 CV/CV2 细胞数依次为 50 ms: 0/0/0/0，200 ms: 0/0/0/0，500 ms: 0/3/0/14，1000 ms: 96/218/124/222（DD/UD/DU/UU）。Lat_I_NO_L 在 200 ms 已为 112/112，Lat_I_local_L 仍只有少数。
- 结论是窗口和细胞级放电覆盖强烈影响 CV/CV2 可用性。未定义值继续保留 null，不能填零、插值或把 1000 ms 写成真实脑片推荐时长。真实先导数据必须先冻结窗口和动物级分母。
- 汇总审查在 `cycle_14/mechanism_metric_window_audit_01/`，50 ms 读出在 `mechanism_metric_readout_01/`。累计工程 `network_runs=64`，`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。

### 2026-12-26 12:57–12:58 UTC · 当前工作树 F–I 独立复核

- 重跑历史 `audit_network_fi.py` 于当前工作树，覆盖 Lat_E_L、Lat_I_local_L、Lat_I_NO_L、PC_L，3 个时间步和 5 个电流步长，共 60 个断开突触工程条件。
- 离散闭式阈值计数不一致为 0，单调性通过。连续 ODE 近似有 366 个计数差异，最大 1 个尖峰，因此只把离散闭式一致性作为通过条件，不把连续近似当作精确后端验证。
- 首次命令因输出目录已预创建而失败，失败记录保留在 `fi_reaudit_01/initial_failure.log`，随后输出写入 `fi_reaudit_01_result/`。
- 该审查不含适应、反跳、突触输入或真实数据。累计工程 `network_runs=124`，`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。

### 2026-12-26 12:59–13:00 UTC · 数值积分当前工作树复核

- 重跑 `audit_network_integrators.py pressure`，检查 Euler 和 exponential-midpoint 在 0.1、0.05、0.025、0.0125 ms 下的标量响应和高抑制网络控制。
- 全部工程检查通过。Euler 在高抑制 0.1/0.05 ms 按预期触发单调性守门，midpoint 不触发。midpoint 电压误差约按四分之一收敛，最大误差 0.1041→0.00166 mV，电导误差约 1e-11 nS。
- 当前数值守门保持有效。该复核没有真实样本或疾病/TUS参数，累计工程 `network_runs=148`。

### 2026-12-26 13:00–13:01 UTC · 疾病 profile fail-closed 复核

- 当前工作树重跑疾病输入故障注入，共 13 项全部通过。未证实亚型、疗效方向、表达比例、CV 作为参数、空 profile、非注册通路、隐式 manifest 修改和混合输入均被拒绝。
- 显式工程假设可以运行，但保持 `hypothesis` 标签和 `SCA_unspecified` 运行边界。没有激活真实疾病 profile。
- 该命令启动 13 次 1 ms 工程运行，全部不是动物重复。累计 `network_runs=161`，`real_samples=0`、`animal_count=0`、`biological_validation=false`。
- 完整疾病 profile 四条件复核追加完成，13 项故障注入加 16 个 H/D 状态运行共 28/28 检查通过。中性与假设状态标签、局部 override 和单一拓扑均符合合同。新增 29 次工程运行，累计 `network_runs=190`。

### 2026-12-26 13:05–13:07 UTC · 当前累计计数与清单复核

- 账号切换恢复后先检查了本工作树、分支和进程，没有发现本项目仍在运行的网络计算，也没有重复派发已完成的原子任务。系统中可见的 `clock_partitions.py` 进程属于其他工作，不纳入本项目操作。
- 更新 `cycle_14/requirement_audit_20261226.md` 和 `cycle_14/decision_status_20261226.md`，将当前累计工程运行统一写为 `network_runs=190`。早期 `9`、`24`、`28` 的数字保留为历史子集计数，并明确单元测试中的合成 `FullNetworkRunner` 调用不能视为动物重复。
- 重新逐文件核验 `current_working_tree_manifest.json` 和 `current_source_inventory.json`。随后加入 `current_count_consistency_01` 审查收据、SHA256 清单和首次误匹配失败记录，并把该审查登记进源清单后再次刷新。当前 cycle_14 清单为 3,081 个文件、28,037,680 字节，逐文件大小和 SHA256 全部一致，`real_samples=0`、`animal_count=0`、`biological_validation=false`。
- 该轮只做文档口径和证据清单维护，没有新增网络运行、真实数据、模型参数或生物学结论。当前去留矩阵不变，下一步仍以真实动物登记、外侧核电生理、声学标定和行为视频为恢复条件。

### 2026-12-26 13:14–13:20 UTC · 当前模型卡与架构文档对齐

- 将 `MODEL_CARD.md` 改为当前 full-network rebuild 为主，明确 22 个 reduced populations、2,576 个工程单元、50 条动态通路、70,876 条动态边和 20/46,540 条注册核心图。旧 PC–DN–IO 模型被明确标记为历史回归与来源材料，避免把旧模型误读为当前 canonical network。
- 在 `docs/current_model_architecture.md` 增加当前 canonical scaffold、四个条件、四条 TUS 路线和 `SCA_unspecified` 边界。Golgi 上游缺边、工程缩减计数和 `engineering_only` 状态均显式保留。
- 文档主张审查从 12 项扩展为 15 项，新增当前架构数量和证据边界检查，结果 **15/15** 通过。审查只验证文档与 manifest 边界，没有读取真实动物数据或启动网络。
- 将模型卡、当前架构文档和审查脚本哈希加入 `current_source_inventory.json`，随后刷新工作树清单。当前 cycle_14 清单为 3,074 个文件、28,027,400 字节，逐文件哈希复核通过。
- 该修订没有改变模型参数、网络拓扑、`network_runs=190`、`real_samples=0`、`animal_count=0` 或 `biological_validation=false`。疾病 profile 继续 Stop，超声模块继续 Revise，行为闭环继续 Rebuild。

### 2026-12-26 13:20–13:22 UTC · 模型卡–manifest 一致性审查

- 新增 `cycle_14/model_card_manifest_consistency_01/`，只读逐一核对当前 manifest 与模型卡、当前架构文档。12/12 检查通过，覆盖 22 个群体名称、2,576 个工程单元、50/70,876/20/46,540 图计数、四个条件、四条 TUS 路线以及 `SCA_unspecified` 和工程证据边界。
- 该审查未启动网络，没有读取真实样本，收据标记 `network_runs_started=0`、`real_samples=0`、`biological_validation=false`。它只防止文档表格与固定 manifest 漂移。
- 审查脚本已加入 `current_source_inventory.json` 的补充源哈希。清单随后刷新为 3,078 个 cycle_14 文件、28,035,219 字节，逐文件哈希复核通过。当前去留决策不变。

### 2026-12-26 13:22–13:23 UTC · 模型卡一致性单元测试

- 新增 `tests/unit/test_model_card_manifest_consistency.py`，把模型卡–manifest 的 22 群、总单元数、图计数、条件和路线边界固定为可执行保护。锁定 Python 3.10.12 下结果 **3/3 通过**。
- 测试只读取 manifest 和文档，不启动网络。测试源码哈希已加入 `current_source_inventory.json`，并与 `model_card_manifest_consistency_01` 收据关联。
- 当前清单刷新为 3,079 个文件、28,035,629 字节，累计 `network_runs=190`、`real_samples=0`、`biological_validation=false` 保持不变。

### 2026-12-26 13:23–13:25 UTC · 重构规范状态边界复核

- `docs/FINAL_FULL_NETWORK_REBUILD_SPEC.md` 的收尾措辞已更新，明确统一 runner、四条件输出、声场收据接口和失败关闭边界已经在独立 worktree 建立。文档不再把“接入 runner”写成未来待完成事项。
- 文档主张审查扩展为 **16/16**，新增检查重构规范不残留 runner 尚未接入的陈旧表述。没有启动网络或读取真实样本。
- 审查脚本哈希和结果已登记到当前源清单。当前 cycle_14 清单为 3,079 个文件、28,036,084 字节，逐文件哈希复核通过。`network_runs=190`、`real_samples=0`、`biological_validation=false` 与去留矩阵不变。

### 2026-12-26 13:25–13:26 UTC · README 当前分支边界复核

- README 增加当前独立重构分支入口，明确 canonical model、22 群/2,576 单元、50/70,876/46,540 图计数、四条件、`SCA_unspecified`、`engineering_only` 和 TUS 合成显式 opt-in。旧 Normal/SCA/TUS 描述被标为历史主线状态，避免与当前分支混读。
- 文档主张审查扩展为 **17/17**，新增 README 当前重构边界检查。没有启动网络或读取真实样本。
- README 和审查脚本哈希已登记到源清单。当前 cycle_14 清单为 3,079 个文件、28,036,446 字节，逐文件哈希复核通过。去留矩阵不变。

### 2026-12-26 13:26–13:27 UTC · 文档边界最终定向复核

- 锁定 Python 3.10.12 运行模型卡–manifest 单元测试和 PC→DN 语义保护测试，共 **5/5** 通过。随后重跑文档主张审查，结果 **17/17** 通过。
- 该定向复核没有启动网络、没有读取真实样本，也没有改变参数或拓扑。当前工作树清单刷新为 3,081 个文件、28,036,869 字节，逐文件大小和 SHA256 通过。
- `network_runs=190`、`real_samples=0`、`animal_count=0`、`SCA_unspecified` 和 `biological_validation=false` 保持不变。当前去留矩阵仍为科学问题 Keep，reduced scaffold Revise，完整生物学网络 Rebuild，SCA profile Stop，超声模块 Revise，行为闭环 Rebuild。

### 2026-12-26 13:27–13:28 UTC · 工程运行计数范围字段纠偏

- 发现 `current_source_inventory.json` 的 `network_run_count_scope` 仍保留旧的 `network_runs_in_this_inventory=24` 表述，和当前总计 190 不一致。已改为明确当前 cycle_14 专用收据累计 190，且把 9、24、28 标为历史子集计数。
- 重新刷新工作树清单并逐文件核对。当前为 3,081 个文件、28,036,962 字节，`network_runs=190`、`real_samples=0`、`biological_validation=false`。此次只修正计数语义，没有新增网络运行或真实样本。

### 2026-12-26 13:28–13:29 UTC · 计数审查收据补强

- 将 `current_count_consistency_01/receipt.json` 补充为显式检查 `network_run_count_scope` 已指向当前 190 次工程收据，并更新其报告和 SHA256 清单。
- 重新刷新工作树清单。当前为 3,081 个文件、28,037,187 字节，逐文件哈希通过，`network_runs=190`、`real_samples=0`、`biological_validation=false` 不变。

### 2026-12-26 13:30–13:31 UTC · 旧科学框架措辞纠偏

- `docs/current_model_architecture.md` 中一段旧审查措辞称“最终框架没有固定的脑区细胞总数”，容易与当前 canonical reduced scaffold 混淆。现已明确区分 AdEx 外侧核校准层与当前 22 群/2,576 单元工程网络，保留“reduced 计数不是生物学细胞总数”的边界。
- 文档主张审查仍为 17/17。源清单中的架构文档哈希已更新，工作树清单再次逐文件核验通过。该修订没有改变网络、参数、运行计数或生物学证据等级。

### 2026-12-26 13:31–13:32 UTC · 历史再审查快照边界

- `docs/FINAL_MODEL_REAUDIT_20261219.md` 增加版本边界说明，明确该报告是第十四轮重构前快照。报告中的单细胞校准层描述不再被误读为当前 canonical 网络没有工程规模。
- 文档主张审查扩展为 **18/18**，包含历史报告快照边界检查。源清单和当前工作树清单已刷新，当前为 3,081 个文件、28,037,680 字节，逐文件哈希通过。
- 这项修订只澄清文档版本关系，没有启动网络、增加真实样本或改变去留决策。

### 2026-12-26 13:33 UTC · 历史报告措辞再核对

- 将历史再审查表中“当前 checkout 缺少完整复现收据”改为明确的 2026-12-19 快照条件，并链接第十四轮收据目录。文档主张审查保持 18/18，未启动网络。

### 2026-12-26 13:50–13:57 UTC · PC→LCN 机制 profile 与双向 TUS 接口

- 基于 Mayoral-Palarz 2022、van der Heijden 2024、Telgkamp 2002、Husson 2014、Najac 2015、Uusisaari 2011/2007、Yu 2021、Manuel 2020、Darrow 2019、Baek 2021、Guo 2018、Kop 2024 和 Murphy 2024 建立文献证据报告 `cycle_14/pc_dn_sca_tus_mechanism_review_01.md`。
- 新增 `mechanism_profiles.py`，把 PC→Lat_E、PC→Lat_I_local、PC→Lat_I_NO 三条抑制路径作为独立轴，增加 local compensation 和 low-rate/high-CV 竞争 profile。所有 profile 保持 `hypothesis` 标签，不自动激活。
- 新增 `tus_bidirectional.py`，要求 PC、Lat_E、Lat_I_local、Lat_I_NO 各自的 signed transfer row，缺失时 fail-closed。支持 excite、inhibit 和需要完整 waveform 的 biphasic 状态，禁止复制 PC transfer 到 DN。
- 新增 9 个定向单元测试，结果 9/9 通过。
- 固定 seed=23、1000 ms 的工程 probe 显示静态 PC-loss 0.65 使 Lat_E 11.93→29.04 Hz、Lat_I_local 7.73→14.84 Hz、Lat_I_NO 30.69→41.06 Hz、IO 1.06→0.94 Hz；这些仅是网络方向探针，不是 SCA 结果。
- 同一病理 profile 下，PC bias ×1.1 的 probe 仅使 Lat_E 降至 27.88 Hz，Lat_E bias ×0.7 的 probe 降至 5.98 Hz。该结果说明网络对直接 Lat_E 内在调控很敏感，不能把 PC facilitation 直接当作充分校正机制。
- 初次 sweep 运行后在 JSON 序列化阶段因 undefined CV 使用 NaN 失败，失败记录保留在 `pc_dn_mechanism_probe_01/sweep_initial_failure.log`。随后把未定义指标写为 null 重跑，12 个 sweep 结果写入 `sweep_receipt.json`。
- `0.65`、`1.10`、`0.70`、`1.25` 均未作为文献参数或治疗剂量采用，只用于可辨识性与方向性工程测试。`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。

### 2026-12-26 13:58–14:01 UTC · 机制接口完整回归

- 运行固定 Python 3.10.20 环境下的 `tests/unit/test_full_network_*.py` 加新增机制和 TUS 接口测试。
- 结果 **2572 passed，0 failed**，耗时 137.78 s。
- 回归只证明软件合同、固定图和 fail-closed 边界未被新模块破坏。`real_samples=0`、`animal_count=0`、`biological_validation=false` 继续保持。

### 2026-12-26 14:01 UTC · 关键反例

- 固定 seed=23、1000 ms 的 probe 显示静态 PC-loss 0.65 使 Lat_E 平均率 11.93→29.04 Hz，但 ISI-CV 1.19→1.07；加入 Lat_E bias ×0.70 后平均率降至 1.30 Hz，ISI-CV 降至 0.27。
- 因此当前静态权重/bias 不能同时重现已发表 SCA3 的低率+高 ISI-CV，下一优先级必须是共同时间轴事件、短时程突触动力学、内在噪声/适应或细胞亚群混合，而不是继续调静态比例。

### 2026-12-26 14:03–14:05 UTC · 参数范围与拟合合同

- 用户确认最终参数可在合理范围内优化。新增 `calibration_contract.py` 和 3 个单元测试。
- 预声明 PC 有效抑制因子 `[0,1]`，以健康参考和完整 PC GABA 缺失作为机制边界；PC 短时程抑制、局部抑制和内在 bias 只允许在工程域内拟合，并要求对应细胞/突触测量。
- TUS signed gain 不设置无证据的数值上限，要求脑内压力、温升、PRF/duty、细胞响应和 sham/auditory 对照共同约束。
- 12 个新增机制、TUS 和参数合同测试通过。最终参数仍未拟合，`real_samples=0`、`animal_count=0`、`biological_validation=false`。

### 2026-12-26 14:05–14:08 UTC · 参数合同后的完整回归

- 固定 Python 3.10.20 环境运行 full-network、PC/DN mechanism、signed-TUS 和 calibration-contract 测试。
- 结果 **2575 passed，0 failed**，耗时 135.82 s。
- 这是工程与数据治理验证，不是动物或超声生物学验证。

### 2026-12-26 14:09–14:10 UTC · PC 事件时序与短时程抑制层

- 新增 `synaptic_timing.py`，以共同物理时间轴实现 PC→LCN 事件级短时程抑制，参数含 release probability、recovery tau、facilitation tau 和 initial resources。
- 该结构由 Telgkamp & Raman 2002（DOI 10.1523/JNEUROSCI.22-19-08447.2002）的 10/50/100 Hz 频率依赖抑制和约 0.1 s/10 s 恢复时间支持。参数仍需本课题年龄/亚型匹配 IPSC 估计。
- 在固定 U=0.5、tau_rec=50 ms 的工程探针中，100 个规则 50 Hz 事件的平均有效峰值为 0.201 nS，同样事件数的 burst/pause 序列为 0.0996 nS。该结果说明事件时序可以在不改变静态路径权重的情况下改变有效抑制输入，不能作为 SCA 结果或治疗机制。
- 新增 3 个单元测试，定向机制测试合计 15/15 通过。`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持。

### 2026-12-26 14:11–14:14 UTC · 事件级层后的完整回归

- 加入 `synaptic_timing.py` 后运行完整工程、机制、TUS、参数和时序测试。
- 结果 **2578 passed，0 failed**，耗时 140.76 s。
- 该回归确认事件级校准层没有改变固定图、路线合同或 fail-closed 约束。没有新增真实样本。

## 2026-12-26 cycle_14 parameter candidate and signed-current integration

- 用户授权在机制合理且仍处于证据边界内时优化参数。本轮没有修改 manifest 默认条件，也没有把候选升级为真实 SCA。
- 新增 `pc_loss_intrinsic_compensation_candidate()`。它把 PC→Lat_E、PC→Lat_I_local、PC→Lat_I_NO 的有效抑制因子、Lat_E intrinsic bias 和 Lat_I_local→Lat_E 反馈保持为三个独立轴。默认工程锚点为 0.80、0.90、1.10，均在 `calibration_contract.py` 预声明域内。依据为 Husson 2014、Najac & Raman 2015、Telgkamp & Raman 2002 及 van der Heijden 2024 的分支和放电签名证据，不能解释为年龄/亚型拟合值。
- `FullNetworkRunner.run_raw()` 新增 signed population current 路径。它要求显式 evidence label，检查路由目标，按 `pulse_overlap_fraction()` 在每个 neural step 施加正负电流，receipt 记录 pA、证据标签和 gate。未提供显式标签的非零电流 fail-closed。现有正向 conductance schedule 保持不变。
- 固定 seed=5,17,23,29,41、1 s 仿真完成 H_sham、D_sham 候选、D_TUS signed current。Lat_E_L 五种子平均 rate 为 15.455、16.964、14.908 Hz，CV2 为 0.222、0.148、0.167。H_TUS 同一 synthetic transfer 的平均 rate 为 13.372 Hz，说明健康网络也被改变，不能声称疾病特异疗效。
- 新收据目录：`cycle_14/parameter_optimization_01/`，主要文件 `selected_candidate_multiseed.json`、`bidirectional_probe.json`、`tus_tuning.json`、`candidate_tuning.json`、`REPORT_zh.md`。
- 这些是 fixed-scaffold engineering probes，仍为 `real_samples=0`、`animal_count=0`、`biological_validation=false`。SCA profile 仍未激活，超声 gain 仍未标定。
- 下一优先级：将共同 PC 事件时间轴和 EPSC/IPSC 波形接入 runner，完成事件时序/噪声竞争模型及动物级留出接口，然后再做完整回归和独立复算。
- 独立复核发现 signed-current 初版在无外部命令时错误使用 constant_zero 交换块时钟，仅在每个 0.5 ms 块首计算一次 gate。该缺陷已记录并保留所有 `_pre_signed_clock_fix` 收据。修复后 `CommandClock(force_neural_step=True)` 使 signed-current 按 0.1 ms 神经步处理，并在 receipt 中记录 active_steps、envelope_fraction_sum 和群体 pA ms 电荷。
- 修复后重新生成 `parameter_optimization_01` 全部探针和 H_TUS 对照。选定协议的 signed current 覆盖 5,000/10,000 步，Lat_E/Lat_I_local/Lat_I_NO 电荷为 -5000/+2000/+1000 pA ms。1000 Hz、0.5 ms 交换块的数值趋势与修复前一致，但时间合同已得到独立验证。
- 修复后完整回归：**2583 passed, 0 failed**，日志 `cycle_14/logs/pc_dn_full_regression_signed_current_02.txt`。
- 又增加非交换块对齐的 320 Hz、37% duty signed-current gate 单测，按精确 Fraction tick 重建 gate，相关回归更新为 **2584 passed, 0 failed**，日志 `cycle_14/logs/pc_dn_full_regression_signed_current_03.txt`。
- 生成可复现汇总表 `parameter_optimization_01/metrics_summary.csv` 和工程结果图 `metrics_summary.png`。图注明确计算 seed 不是动物，`biological_validation=false`。

### 2026-12-26 14:52–14:56 UTC · 四态输入轴哈希校验纠偏与回归

- 发现 signed-current 四态交换在 `CommandClock(force_neural_step=True)` 下会让 TUS 输入轴按 0.1 ms 神经步采样，而 sham 疾病输入轴仍按 0.5 ms 交换块采样。四态收据因此出现跨轴 `external_input_sha256` 不同。原先要求四态全局哈希相同，会错误拒绝有效的 `DD=F(S_D,M_D)`、`DU=F(S_D,M_U)` 与 `UD=F(S_U,M_D)`、`UU=F(S_U,M_U)` 分解。
- `exchange_origin.compare()` 已改为只检查同一输入轴的哈希配对，即 `DD==DU` 和 `UD==UU`。保留输入轴内的命令、声学 gate、signed-current、突触图和事件一致性检查。修改没有放宽内在轴隔离，也没有改变默认 manifest 或候选参数。
- 机制交换与输入来源定向回归为 **32/32 通过**。当前 Python 3.10.12 下 `tests/unit/test_full_network_*.py` 为 **2568/2568 通过**。
- 当前工程锚点仍为 PC 抑制 0.80、Lat_E bias 0.90、局部反馈 1.10，TUS signed current 为 Lat_E −10 pA、Lat_I_local +4 pA、Lat_I_NO +2 pA。允许后续在 `calibration_contract.py` 预声明域内修改，但没有真实年龄/亚型病鼠数据时不升级为最终生物学参数。
- 该修复只解决四态输入轴的正确性，不增加真实样本、声压标定或行为验证。`real_samples=0`、`animal_count=0`、`biological_validation=false` 继续保持。

### 2026-12-26 15:00–15:08 UTC · 仓库级单元测试范围分离

- 为排查新模块与历史接口的联动，运行了整个 `tests/unit`。该范围包含多个旧项目和公开数据审查，不等同于当前 full-network rebuild。
- 在 3060 项通过后出现 41 项失败，集中于缺失历史公开数据压缩包/结果目录、旧只读权限预期和源码哈希资产。一个数据依赖测试继续运行较久后安全中断，完整失败清单已由 pytest 输出保留在会话记录，并在 `cycle_14/full_unit_regression_01/receipt.json` 归档失败类别。
- 当前模型的 `tests/unit/test_full_network_*.py` 已独立通过 2568/2568，机制交换与输入来源定向测试通过 32/32。没有为历史失败伪造数据或修改其项目文件。
- 该范围分离不改变 `real_samples=0`、`animal_count=0`、`biological_validation=false`，也不改变疾病 Stop、超声 Revise 或行为 Rebuild 决策。

### 2026-12-26 15:09–15:12 UTC · 预声明参数范围探针

- 为避免把一个合成结果误当成唯一最优值，预先写明工程守门并运行 3 个候选、5 个 seed、H/D/D_TUS 条件，共 35 次 fixed-scaffold engineering runs。守门要求 D/H Lat_E 率比在 0.80–1.20，TUS 使率和 CV2 到健康的距离不变差，且指标有限。
- 当前锚点 0.80/0.90/1.10 的 D/H 率比为 1.098，D_sham 率 16.964 Hz，D_TUS 率 14.908 Hz，D_sham CV2 0.148，D_TUS CV2 0.167，唯一满足预声明守门。
- 较轻 PC-loss 0.75/0.90/1.10 的 D/H 率比为 1.245，较高 intrinsic bias 候选 0.80/0.95/1.05 的比值为 1.348，均因率比超界而保留为失败候选，没有升级。
- 该探针支持继续保留当前锚点作为工程候选，但不提供唯一参数识别。结果和失败候选见 `cycle_14/parameter_range_probe_01/`。`real_samples=0`、`animal_count=0`、`biological_validation=false` 不变。

- 参数优化收据和范围探针完成后，当前 cycle_14 独立工程收据累计更新为 **308**。该数值包括此前 190 次、signed-current 修复后参数优化 83 次和范围探针 35 次，不重复计算修复前收据，也不把单元测试 runner 调用当作独立运行。

### 2026-12-26 15:16 UTC · 参数范围收据独立算术复核

- 独立脚本不调用神经后端，读取 `parameter_range_probe_01/result.json` 并重新核对 35 行、5 个健康参考行、3 个候选、率比和两项回移守门。
- 复核确认只有 `anchor_080_090_110` 通过，其他两候选仍因 D/H 率比超界失败。收据见 `parameter_range_probe_01/independent_recheck/`。

### 2026-12-26 15:18–15:25 UTC · 带符号路线控制扩展与缺陷修复

- 新增 `run_bidirectional_route_control()`，把细胞类型独立 transfer rows 接入固定 runner，对 active route 与同 seed sham 成对运行。函数拒绝缺失 transfer、双相但无 waveform 的请求，并显式覆盖 `tus_route_override`。
- 首次四路线探针发现两个接口缺陷。`D_TUS` 默认 route 未被请求 route 覆盖，导致 sensory/off-focus 暴露被拒绝。其次 `tus_bidirectional.TARGETS` 漏登记 manifest 已声明的 `CFA_L23E_R` 靶外皮层代理。两项缺陷均保留在 `bidirectional_route_probe_01/initial_failure.log`，已修复并增加保护测试。
- 修复后 route/TUS 定向测试为 18/18。四路线 probe 使用 seed=23、20 ms、synthetic transfer rows，direct inhibit、direct excite、sensory excite、off-focus inhibit 均运行成功，active steps 均为 100/200 神经步。结果见 `cycle_14/bidirectional_route_probe_01/result.json`。
- 结果只验证带符号路线工程接口。transfer 仍为 synthetic，不能推断直接 DN 作用、听觉/温度机制或治疗疗效。新增独立工程运行 8 次，真实样本、动物数和生物学验证均为 0。

- 修复后 full-network 回归更新为 **2571/2571**，覆盖新的 route override 和 `CFA_L23E_R` target 保护测试。该回归仍是工程测试，不包含动物重复。

- 模型卡与当前架构文档已补充 `run_bidirectional_route_control()` 的使用边界、三条非 sham 路线、`CFA_L23E_R` 靶外代理和双相 waveform 要求。文档只描述工程能力，不提高证据等级。

### 2026-12-26 15:31–15:34 UTC · 双相拒绝门与最终路线回归

- 新增 route-level biphasic 保护测试，要求完整 measured waveform，不能用零净电流替代。
- 定向 route/TUS 测试为 19/19。修复后的 full-network 回归为 **2572/2572**。
- 当前路线控制接口、CFA_L23E_R 目标合同和双相 fail-closed 边界均通过工程测试，真实声学和细胞响应证据仍缺失。

- 独立脚本重新核对四路线 probe 的路线标签、signed current、100/200 神经步时钟和 active/sham route，4/4 行通过。该复核不调用后端，不增加生物学证据。

## 2026-12-26 15:41–15:46 UTC · EPSC/IPSC 共同时间轴重放层

- 新增 `src/dn_sca_tus/full_network/synaptic_replay.py`，要求 EPSC/IPSC 共享动物、细胞、记录、条件、split 和物理时钟元数据，分别保留两条 outward-positive pA 序列。
- `superpose()` 现在是显式工程操作。代码不会把 EPSC 自动命名为 MF，也不会把 IPSC 自动命名为 PC 或局部抑制。叠加后的合成 replay 只能标记为 synthetic，并接入一个 Lat_E `CurrentDrive` 作为时钟/地址测试。
- 新增 7 个共同时间轴单元测试，覆盖因果性、来源分离、元数据不一致、错误受体和时钟不一致。定向重放回归为 **313 passed, 0 failed**。
- 两次独立合成 runner probe 记录在 `cycle_15/common_synaptic_axis_01/` 和 `_02/`。第二次使用非零净叠加电流，完成 200 步、seed=23 的 D_sham engineering insertion。独立算术复核检查数组长度、SHA256、逐点叠加和电荷，全部通过。
- 新增 full-network 回归 `cycle_15/full_network_regression_common_axis_01/`，结果 **2572 passed, 0 failed**。固定 scaffold、四态交换、TUS 路线和疾病标签没有改变。
- 当前专用工程收据累计登记为 **318**，包括本轮 2 次合成 runner probe。`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。
- 该层解决的是事件输入的共同时间轴和显式叠加接口。它没有实现由真实 EPSC/IPSC 波形到通路特异突触电导的生理校准，也没有证实 PC-loss、SCA 或 TUS 机制。下一步优先级是把真实记录的 holding potential、液接电位、串联电阻和波形积分进入同一接口，并在动物级 split 上比较静态权重、PC 短时程、输入时序和 intrinsic 竞争模型。

### 2026-12-26 15:48–15:51 UTC · 共同时间轴时钟边界补强

- 复查发现仅比较 `recording_id` 仍可能把两个不同采样时钟误认为共同时间轴。`build_common_synaptic_time_axis()` 现同时要求 `record_start_ms`、`record_stop_ms` 和 `sample_interval_ms` 一致。
- 新增不同采样间隔的拒绝测试，定向共同轴测试更新为 **8 passed**。
- 重新运行合成共同轴 probe 和独立算术复核，收据见 `cycle_15/common_synaptic_axis_03/`。重新运行 full-network 回归为 **2572 passed, 0 failed**，收据见 `cycle_15/full_network_regression_common_axis_02/`。
- 本轮仅增加共同时钟的 fail-closed 约束，未改变 manifest、SCA 标签、TUS transfer 或任何默认参数。专用工程收据计数更新为 **319**；`real_samples=0`、`animal_count=0`、`biological_validation=false` 不变。

### 2026-12-26 15:53 UTC · 参数状态和文献边界汇总

- 新增 `cycle_15/parameter_status_01/`，把当前可保留工程候选、预声明范围、必须采集的真实指标和文献依据放在同一张表中。
- 报告明确区分基线 Keep、SCA Revise（默认中性）、TUS Revise（路线分离的 synthetic transfer）和行为 Rebuild/暂缓。它不把 0.80/0.90/1.10 或 −10/+4/+2 pA 写成真实病理或治疗参数。
- 该汇总没有启动网络运行，没有新增真实样本，`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持。

### 2026-12-26 15:56 UTC · 用户实测超声资料独立复核

- 使用附件 `超声参数数据.zip` 的 SHA256 `f10ad0f70b879c79e8a7c11f301f98faed154ecefba1d034cd77441562f92d09` 重新运行声场资料审计。15 个原始成员均与只读副本匹配，XY/XZ 共 1241 个单元格核对通过，颅骨表公式和 0.1/0.05/0.025 ms 包络时钟测试通过。
- 复核得到 0.48 MHz measured / 0.50 MHz nominal，XY 5.30–75.19 mV，XZ 5.30–65.38 mV，颅骨同位置输出比约 0.723604。该资料仍只支持频率、二维场形状和衰减敏感性先验，不能转换为 Pa、温升或细胞 transfer。
- 收据见 `cycle_15/acoustic_recheck_01/`。没有启动网络运行，`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持。
- 首次运行缺少 Python 3.10 环境中的 `xlrd`，该失败已保留在会话记录。随后只读复用了已有 `xlrd 2.0.2` 包路径重跑通过，没有修改项目依赖或原始资料。

### 2026-12-26 15:58 UTC · cycle_14/cycle_15 清单一致性复核

- 重新核对 `cycle_15/current_working_tree_manifest.json` 与 `current_source_inventory.json`。3,193 个证据文件、29,255,226 字节的路径、大小和 SHA256 全部一致。
- 清单登记 `network_runs=319`、`real_samples=0`、`biological_validation=false`，未把 full-network 单元测试中的合成 runner 调用计作动物重复。

### 2026-12-26 15:59 UTC · 参数状态表独立复核

- 独立脚本重新核对参数名、0.80/0.90/1.10 候选、PC 短时程 U=0.5/τ=50 ms、TUS −10/+4/+2 pA 和 `SCA_unspecified` 边界，全部通过。
- 该复核只检查报告一致性，不调用后端，也不增加真实样本或网络运行。
- 本次清单刷新第一次临时脚本因括号缺失未执行，未写入部分结果；随后使用独立文件脚本重跑并完成 3,194 个文件的清单刷新。该代码生成失败已留在会话记录，未影响模型或收据内容。

### 2026-12-26 16:01–16:04 UTC · 真实双通道数据防重标门

- 共同轴层新增 fail-closed 规则。`evidence_label != synthetic` 时禁止 `superposed_synthetic_replay()`，防止真实 EPSC/IPSC 被重标为单条 synthetic replay。
- 新增保护测试后共同轴定向测试为 **8/8**。full-network 回归重新运行结果为 **2572/2572**，收据见 `cycle_15/full_network_regression_common_axis_03/`。
- 合成共同轴 probe 更新至 `common_synaptic_axis_04/`，算术复核通过。该轮没有真实样本，专用工程收据计数更新为 **320**。
- 真实双通道记录目前只能进入共同轴对象并保留两个来源，尚未接入可同时保留双注册来源的多通道 runner；不能为了运行而把它们转换为 synthetic。`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持。

### 2026-12-26 16:06–16:10 UTC · 原始来源哈希与数组哈希分离

- 共同时间轴对象新增 `epsc_source_sha256` / `ipsc_source_sha256` 和 `epsc_array_sha256` / `ipsc_array_sha256` 四个字段。原始记录来源和重采样后的共同时钟数组现在可以分别追溯。
- 独立共同轴测试为 **8/8**，合成共同轴 probe `common_synaptic_axis_05/` 的独立复核通过。
- full-network 回归最终完成 **2572 passed, 0 failed**，收据见 `cycle_15/full_network_regression_common_axis_04/`。上一轮曾在约 39% 处被会话中断，半截日志没有被当作结果，随后重新运行并取得完整终态。
- 当前专用工程收据累计登记为 **321**，`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持。

### 2026-12-26 16:10–16:17 UTC · 双组件 EPSC/IPSC runner

- 新增 `CommonSynapticDrive`，正式接入 `FullNetworkRunner.run_raw(common_synaptic_drive=...)`。runner 在同一地址施加 EPSC/IPSC 的显式和，同时将两个组件数组、来源哈希和共同时钟哈希写入 raw/receipt。
- 非 synthetic 共同轴要求两个注册 sample ID 和同一 cohort registry hash。synthetic 共同轴禁止携带动物 registry identity。
- 定向回归为 **69 passed**，完整 full-network 回归为 **2572 passed, 0 failed**，收据见 `cycle_15/full_network_regression_common_axis_06/`。
- 这一层解决了真实双通道数据进入网络 runner 的工程路径。通路归因仍需独立的 PC/MF/局部抑制/IO 操纵，当前 `real_samples=0`、`animal_count=0`、`biological_validation=false` 不变。

### 2026-12-26 16:17–16:22 UTC · 最终源码哈希后的完整回归

- 共同轴来源身份校验加入后，定向回归保持 **69 passed**。
- 为确保收据对应最终源码，重新运行完整 `tests/unit/test_full_network_*.py`，结果 **2572 passed, 0 failed**。最终收据见 `cycle_15/full_network_regression_common_axis_07/`。
- `real_samples=0`、`animal_count=0`、`biological_validation=false` 继续保持。

### 2026-12-26 16:22–16:27 UTC · 共同突触输入进入四态机制交换

- `NetworkState` 新增 `common_synaptic_drive`，四态交换将相同疾病输入轴复制到 DD/DU，将相同超声输入轴复制到 UD/UU。
- `exchange_origin` 现在识别 paired drive 的来源、组件哈希和共同时钟字段。合成 4 状态测试通过，DD=DU、UD=UU 的输入轴合同保持成立。
- 定向机制回归为 **42 passed**，完整 full-network 回归为 **2572 passed, 0 failed**，收据见 `cycle_15/full_network_regression_common_axis_08/`。
- 该接口为未来用共同时间轴 EPSC/IPSC 进行输入贡献、内在贡献和交互项分解提供了 runner 路径。当前仍没有真实动物突触记录，`real_samples=0`、`animal_count=0`、`biological_validation=false`。

### 2026-12-26 16:27 UTC · Cycle 15 去留矩阵更新

- 新增 `cycle_15/decision_status_20261226.md`，将共同时间轴、双组件 runner 和四态输入轴的最新状态纳入模块去留决策。
- 当前建议为 canonical reduced scaffold Keep as engineering base，PC→外侧核和四态机制 Revise，SCA profile Stop pending subtype-matched data，TUS direct/sensory/off-focus Revise，TUS 剂量疗效 Stop pending calibration，行为闭环 Rebuild。
- 生成清单的临时脚本第一次因字符串括号缺失失败，未写入部分结果。随后重写脚本完成清单刷新，逐文件复核通过。

### 2026-12-26 16:30 UTC · 共同轴四态机制交换收据

- 新增 `common_axis_mechanism_exchange_01/`，使用同一合成 EPSC/IPSC 输入轴运行 DD、UD、DU、UU，只改变 Lat_E intrinsic bias=166.5 pA。
- 读出为 DD=1622、UD=1622、DU=1546、UU=1546 spike counts。输入轴差异为 0，内在轴差异为 -76，交互项为 0。独立闭合复核全部通过。
- 这是固定 scaffold 的机制交换工程收据。它不表示 SCA intrinsic 参数或真实突触机制。专用工程收据计数更新为 **325**。

### 2026-12-26 16:35–16:40 UTC · TUS 载频范围约束

- `CellTypeTransfer` 新增独立载频范围，和已有 PRF、占空比范围一起参与 transfer gating。超出范围时该目标响应为零。
- TUS 定向测试为 **22/22**，full-network 回归为 **2572/2572**，收据见 `cycle_15/full_network_regression_tus_frequency_01/`。
- 用户实测 480 kHz 作为频率先验进入文档边界，细胞 transfer gain 仍未标定。真实样本和生物学验证状态不变。

### 2026-12-26 16:40 UTC · 参数状态表补充 TUS 载频域

- 参数状态报告补充每条 TUS transfer 的 100–1000 kHz 工程载频域，并标明该域需要独立细胞响应数据替换。
- 新报告见 `cycle_15/parameter_status_02/`，独立一致性复核通过。

### 2026-12-26 16:42 UTC · 最新工程状态图

- 新增 `cycle_15/figures/engineering_status.png` 和可编辑 SVG，直接读取五种子参数范围收据，展示 H_sham、D_sham、D_TUS 的 Lat_E rate、CV2、ISI-CV 和长暂停比例。
- 图注明确计算种子不是动物，`biological_validation=false`。图件只作为工程结果展示，不承担生物学验证。

### 2026-12-26 16:44 UTC · TUS 双向 transfer gate 独立收据

- 新增 `tus_transfer_gate_01/`，固定 480 kHz、500 Pa、1000 Hz、50% duty，核对 excite/inhibit 符号相反、超出 100–1000 kHz 时零响应和缺失 transfer 的 fail-closed 行为。
- 三项 gate 全部通过。该收据只验证工程 transfer 方向和边界，不增加声学或细胞响应证据。

### 2026-12-28 08:43–08:51 UTC · 合成真值恢复与清单闭合

- 新增 `src/dn_sca_tus/full_network/truth_recovery.py`，把 PC 短时程释放概率、恢复时间和 EPSC/IPSC 共同轴电荷闭合变成独立的工程校准层。拟合只读取四只 `train` 合成动物，保持两只 `held_out` 动物完全封存。
- `cycle_15/synthetic_truth_recovery_01/receipt.json` 恢复预先写入的 `U=0.48` 和 `tau=55 ms`，留出动物 RMSE 低于 `1e-8 nS`，规则事件与 burst/pause 事件的有效峰值方向符合短时程抑制方程。该结果是合成真值恢复，不是 SCA 参数估计。
- 共同轴 EPSC/IPSC 组件电荷审查通过，闭合残差为零；来源与数组哈希仍分别保留。该结果不把 EPSC/IPSC 归因成 MF、PC 或局部抑制。
- 新增 `tests/unit/test_truth_recovery.py` 后，`tests/unit/test_full_network_*.py tests/unit/test_truth_recovery.py` 完整回归为 **2576 passed, 0 failed, 0 errors**。收据见 `cycle_15/full_network_regression_truth_recovery_01/`。
- 独立逐文件清单复核见 `cycle_15/inventory_recheck_truth_recovery_01/`。当前清单为 3,262 个证据文件、30,746,954 字节，`network_runs=325`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。
- 该轮新增的是可恢复性与数据治理证据，未激活 `SCA_unspecified` 之外的疾病 profile，未标定 TUS transfer、声压或疗效，也未改变 canonical scaffold。下一优先级仍是真实记录导入后的 holding-potential/液接校正、串联电阻门、PC-evoked IPSC 拟合和动物级留出。

### 2026-12-28 09:00–09:03 UTC · 机制不可辨识性反例

- 使用同一 fixed scaffold、seed=23 和 1 s 窗口，比较了带 `Lat_I_local→Lat_E` 补偿的 profile 与不带该补偿的 low-rate competitor。两个 profile 的参数集合不同，但 Lat_E 的 firing rate、CV2、ISI-CV 和长暂停比例差值分别为 0.0133 Hz、0.00792、0.000264 和 0.00379，均落入预先声明的工程筛查容差。
- 收据 `cycle_15/mechanism_identifiability_counterexample_01/receipt.json` 将状态标为 `non_identifiable_under_declared_readouts`，同目录 `independent_recheck.json` 独立重跑得到相同差值。这直接阻止仅凭这些输出把 PC-loss、局部补偿或 intrinsic 变化作确定性归因。
- 一次更大的预声明网格因运行规模高于估计而安全中断，失败记录 `initial_grid_failure.log` 已保留，未把半截结果写入收据，也未计入 network runs。固定两 profile 的 2 次工程运行才计入清单，累计 `network_runs=327`。
- 最有价值的区分实验保持为 PC-evoked IPSC 峰值/电荷、Lat_I_local→Lat_E 诱发 IPSC、同细胞 PC/MF 事件时序和动物级留出 spike trains。该反例没有增加真实样本、SCA 亚型证据、TUS 细胞 transfer 或疗效证据。

### 2026-12-28 09:21 UTC · 非合成共同轴质量门故障注入

- 复查 `CommonSynapticTimeAxis.validate()` 时发现，直接构造非合成对象可以携带结构正确但
  `quality_label=review/reject` 的钳制收据。虽然正常构造路径已经调用 `require_clamp_quality()`，
  直接构造仍会绕过该门。已在 `synaptic_replay.py` 增加二次 fail-closed 检查，并加入
  `test_non_synthetic_axis_rejects_structurally_valid_review_receipt`。
- `tests/unit/test_clamp_quality.py tests/unit/test_synaptic_replay.py` 定向回归为 **18/18**。
  该测试只构造注册身份和质量收据反例，没有读取或伪造动物波形，未启动网络运行。
- 该修正不改变固定图、任何候选参数或科学去留矩阵。非合成 EPSC/IPSC 仍须同时满足原始
  注册来源、共同时钟、holding potential、液接电位、串联电阻和 `quality_label=pass`，
  `real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。

- 首次全回归命令错误地引用了文件通配符，pytest 返回 `no tests ran`。该失败保留在 `cycle_15/logs/full_network_regression_clamp_quality_02.txt` 和对应空收据中，不作为通过证据。
- 修正命令后，最终源码回归 `tests/unit/test_full_network_*.py tests/unit/test_truth_recovery.py tests/unit/test_clamp_quality.py` 为 **2584 passed, 0 failed, 0 errors**，收据为 `cycle_15/full_network_regression_clamp_quality_03/receipt.json`。该回归启动的网络运行数为 0，单元测试中的合成 runner 调用不计入 `network_runs`。
- 文档、参数状态和路线边界定向检查在最终源码回归后为 **14/14** 通过（模型卡/manifest 一致性、公开 SCA1 边界、声学来源审查和 TUS 双向路线）。参数状态独立复核继续确认唯一工程候选为 `anchor_080_090_110`，不改变 `SCA_unspecified` 或任何生物学结论。

### 2026-12-28 09:29 UTC · 注册质量门故障注入收据

- 新增 `scripts/research/audit_clamp_quality_gate.py`，对已登记非合成共同轴的 `both_pass`、
  `missing_epsc`、`review_epsc` 和 `reject_ipsc` 四种情况进行独立故障注入。
- 四项预期结果全部通过，收据见 `cycle_15/clamp_quality_gate_fault_injection_01/receipt.json`。
  该脚本不启动神经后端，`network_runs_started=0`，也不提供真实波形或生物学证据。
- 清单一致性复核发现 manifest 缺少显式 `animal_count` 字段。`refresh_cycle15_inventory.py` 已补写 `animal_count=0`，并在 inventory 镜像中增加 `animal_count_in_this_inventory=0`。刷新后 3,280 个文件、30,786,794 字节逐文件 SHA256 复核通过，`network_runs=327`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 一致。
- 在真实数据模板 README 中补充 `ClampQuality` 与旧 `clamp.rule` 合同的边界说明，明确两者不能互相替代，避免把旧事件检测规则误认为新的非合成共同轴质量门。

### 2026-12-28 09:32 UTC · TUS pending transfer fail-closed

- 代码审查发现 `evidence_label=pending` 的 transfer row 可能被误当作已参数化响应。已修复
  `evaluate_bidirectional_tus()`，pending 行现在返回 `unparameterized_pending_cell_transfer`
  和零电流；`run_bidirectional_route_control()` 在 runner 创建前拒绝该状态。
- 新增 pending transfer 回归后，TUS 双向与 route-control 定向测试为 **23/23**。该修正没有
  声压、温升、细胞响应或真实样本，未改变 TUS Revise/Stop pending calibration 决策。
- pending transfer 修复后的最终 full-network 回归为 **2585 passed, 0 failed, 0 errors**，收据见 `cycle_15/full_network_regression_tus_pending_01/receipt.json`。该回归没有启动独立网络运行，单元测试中的合成 runner 调用不计入 `network_runs`。
- 模型卡、manifest 一致性、公开 SCA1 边界、声学来源、TUS 双向和 route-control 定向检查最终为 **28/28**。这些是文档与工程边界检查，不是动物验证。

### 2026-12-28 09:39–09:45 UTC · TUS transfer 来源一致性

- 非 synthetic transfer 现在必须提供 `source_sha256`。同一请求中的 transfer 行必须使用同一
  evidence label，避免将 animal 响应降级成 cell_response 或把混合来源重标成 synthetic。
- 定向 TUS/route 测试为 25/25。显式加入 `tests/unit/test_tus_bidirectional.py` 的最终 full-network
  回归为 **2595 passed, 0 failed, 0 errors**，收据见 `cycle_15/full_network_regression_tus_provenance_02/receipt.json`。
- 该修正只加强来源追踪和 fail-closed 规则，没有新增真实样本、声压/温升记录或生物学验证。
- 最终文档/模型卡、公开 SCA1、声学来源、TUS、route-control 和 clamp-quality 定向检查为 **38/38**。这些检查只确认工程边界与来源约束，未升级为生物学验证。
- 新增 `cycle_15/decision_status_20261228.md` 冻结本轮最新去留矩阵。pending transfer、来源哈希和 ClampQuality 修复只提升工程准入，未改变科学层的 PC→外侧核 Revise、SCA Stop、TUS Revise/剂量 Stop 和行为 Rebuild 决策。
- 清单镜像也补入 `animal_count=0`，使 manifest、inventory 顶层和 `current_working_tree_manifest` 子项的状态字段一致。
- 模型卡与架构说明补充 TUS transfer 来源哈希和单一 evidence label 规则，保持来源追踪边界与当前 2,595 项全回归收据一致。
- 机制假设、疾病 profile、参数合同、突触时序和合成真值恢复定向检查为 **45/45**。该检查只确认 profile 保持 hypothesis、默认中性和合成可恢复性，不激活 SCA 亚型。

### 2026-12-28 09:52–09:55 UTC · canonical manifest 状态一致性

- canonical `manifest_v2.json` 补入 `real_samples=0` 和 `animal_count=0`，解决源 manifest 与
  cycle inventory 状态字段不一致。模型卡一致性测试新增显式断言。
- 包含 canonical manifest、TUS transfer 来源门、ClampQuality、truth recovery 和模型卡测试的
  最终回归为 **2598 passed, 0 failed, 0 errors**，收据见 `cycle_15/full_network_regression_manifest_state_01/receipt.json`。

### 2026-12-28 09:57–10:01 UTC · TUS 数值类型故障注入

- `BidirectionalTUSRequest` 和 `CellTypeTransfer` 现在明确拒绝布尔数值字段。定向 TUS/route 测试为 29/29。
- 包含该守门、canonical manifest、模型卡、ClampQuality 和 TUS 来源测试的最终回归为 **2603 passed, 0 failed, 0 errors**，收据见 `cycle_15/full_network_regression_tus_numeric_01/receipt.json`。
- 保留旧版 `tus_transfer_gate_01` 后，用当前源码重新生成 `cycle_15/tus_transfer_gate_02/`，三项方向/频率/缺失 transfer 检查全部通过。旧收据不覆盖，避免把修复前源码哈希误当成当前证据。
- cycle_15 目录内 68 个 JSON 文件经过严格 `json.loads` 解析，未发现 NaN、Infinity 或其他非标准常量。

### 2026-12-28 10:10–10:13 UTC · M0/M1/M2 竞争模型工程层

- 新增 `src/dn_sca_tus/final_model/model_hierarchy.py`，实现预先冻结的 M0 零条件效应参考、M1 导电型 LIF 和 M2 导电型 AdEx。M1/M2 共用事件时间、导纳单位、时间步、观察窗口和随机种子，M0 只接受外部参考指标向量。
- 新增 `docs/MODEL_HIERARCHY_AND_CALIBRATION.md`，明确模型层级、单位、独立留出选择规则、AdEx 原始文献 DOI 和真实数据进入门。没有独立观测靶值时 `selected_model=None`，禁止按合成输出挑选复杂模型。
- `cycle_16/model_hierarchy_audit_01/receipt.json` 在四个合成条件上重复运行，六项工程 gate 全部通过。专门 `final_model` 测试为 **17 passed**。
- 一次整仓 `pytest -q` 在当前服务器 Python 3.9.9 下收集失败，主要报错为 Python 3.10 的 `dataclasses.field(kw_only=...)` 和 PEP 604 类型语法不被 3.9 支持，另有可选依赖 `pypdf/nibabel` 缺失。该失败记录为环境阻塞，不能算模型回归失败。可运行的 `final_model` 定向回归仍为 **17/17**。
- 本轮仍没有真实动物记录、SCA 亚型参数、脑内声压/温升/细胞 transfer 或治疗结果。下一优先级是等待/接入年龄和亚型匹配的外侧核记录，随后按动物级留出冻结模型选择，而不是继续增加自由参数。

### 2026-12-28 10:26–10:36 UTC · 独立文献核查与项目 Python 3.10 回归

- `cycle_16/sca_pc_dn_literature_review.md` 完成 SCA3、SCA1、SCA2、SCA6 原始研究核查。SCA3 有清醒深部小脑核放电异常证据，但没有找到 SCA3 PC→齿状/外侧核 GABA 突触电流、连接概率或外侧核兴奋/抑制亚型的直接定量研究。因此 PC 抑制减少继续保持为待检验假设，不能写成疾病事实。
- `cycle_16/tus_bidirectional_literature_review.md` 完成小脑 TUS 双向和混杂核查。文献支持频率/时序依赖的局部或网络响应，也显示平均放电率可能不变而时间锁定改变，听觉、温升和偏焦暴露仍是主要竞争解释。用户实测资料只作为 0.48 MHz 频率和二维 mV 场形状先验，不能转换成脑内 Pa 或治疗剂量。
- 使用项目缓存的 Python 3.10.12 和锁定依赖运行选定的 full-network、final-model、TUS、钳制、时序和真值恢复测试，共 **2646 passed, 0 failed, 0 errors**。收据为 `cycle_16/targeted_regression_receipt.json`，原始日志为 `cycle_16/targeted_regression.log`。
- 在模型比较故障门修正后，使用同一测试文件清单重跑当前源码为 **2651 passed, 0 failed, 0 errors**。最新收据为 `cycle_16/targeted_regression_receipt_v2.json`，日志为 `cycle_16/targeted_regression_v2.log`。旧 2646 项收据保留为历史版本，不覆盖。
- 整仓回归同一环境为 **3142 passed, 98 failed, 14 errors**。失败和错误集中在未随当前工作树提供的历史 WHS/SCA 外部原始资产，不能代表本轮代码失败。该结果不替代通过的目标子集，也不改变 `real_samples=0` 和 `biological_validation=false`。
- cycle_16 清单已更新为 8 个证据文件、73,078 字节，状态为 `network_runs=327`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。下一优先级转为真实年龄/亚型匹配电生理接入、PC-evoked IPSC 和同步 MF/PC 时间轴，随后才是 TUS 细胞 transfer 校准。
- 文献报告中的 DOI 通过 Crossref 可解析性复核：SCA 报告 9 个 DOI、TUS 报告 20 个 DOI 均未发现解析失败。该检查只确认标识可解析，不替代逐篇原文和图表核查。
- 对模型比较接口做布尔值、字符串、NaN 和 Infinity 故障注入后，`tests/unit/test_final_model.py` 为 **22 passed**。`null_reference_metrics` 和 `observed_targets` 现在均拒绝非数值与非有限值，避免错误打开模型选择门。`cycle_16/model_hierarchy_audit_03/` 在当前源码下六项 gate 仍全部通过。
- 使用当前源码重新运行 `scripts/research/audit_tus_transfer_gate.py`，`cycle_16/tus_transfer_gate_03/receipt.json` 的 excite/inhibit 符号、载频越界零响应和缺失 transfer fail-closed 三项均通过。该收据仍是 synthetic transfer arithmetic，不增加声学或细胞校准证据。
- 新增 `scripts/research/audit_calibration_contract.py`，对 PC 抑制因子端点、越界/布尔值拒绝、TUS gain 不虚构上限、动物级拟合单位和五类竞争机制进行独立审计。`cycle_16/calibration_contract_audit_01/receipt.json` 的 8 项 gate 全部通过，参数仍是工程合同而非疾病或治疗估计。
- 参数状态报告新增单元测试，`tests/unit/test_final_model.py tests/unit/test_parameter_status_report.py` 当前为 **23 passed**。该测试只确认报告和独立复核的边界，没有开放任何生物学验证门。
- 故障注入发现 `pc_loss_with_local_compensation()` 可在候选构造阶段暂存超出 [0,2] 的局部反馈因子，已将范围门前移到候选生成处。负值、2.01 和布尔值均拒绝，`test_mechanism_profiles.py test_calibration_contract.py` 为 **12 passed**。该修复不改变任何已收录工程锚点。

### 2026-12-28 11:08–11:16 UTC · cycle_16 共同突触时间轴与 TUS 路线复核

- 重新刷新 cycle_16 清单。清单从 8 个证据文件扩展到 27 个，登记 `network_runs=327`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。源清单现在显式包含机制 profile、校准合同、EPSC/IPSC 重放、共同时间轴和 TUS 审计脚本。
- `audit_common_synaptic_axis.py` 在固定 0.1 ms 共同时钟上构造 EPSC/IPSC，并完成一次 Lat_E 工程插入。`verify_common_synaptic_axis.py` 的 steps、有限性、数组哈希、显式叠加和电荷检查全部通过。收据见 `cycle_16/common_synaptic_axis_audit_01/`。
- `audit_common_axis_mechanism_exchange.py` 使用同一合成 EPSC/IPSC 轴运行 DD/UD/DU/UU。`verify_common_axis_mechanism_exchange.py` 的四态、输入轴、内在轴、闭合关系和边界检查全部通过。该结果只证明工程接口闭合，不代表 PC 或 MF 的真实身份。
- `audit_mechanism_identifiability.py` 的最小反例仍显示两个不同参数集在 Lat_E 放电率、CV2、ISI-CV 和长暂停读出下落入预声明工程容差，状态为 `non_identifiable_under_declared_readouts`。机制归因继续暂停，优先级保持在 PC-evoked IPSC、局部 IPSC 和共同 PC/MF 时间轴。
- 当前源码重新执行 `audit_tus_route_target_coverage.py`、`audit_tus_fraction_consistency.py` 和 `audit_tus_transfer_gate.py`。三条路线仍是代表性工程控制，历史一份 fraction 收据含旧单位错配，当前 1 ms smoke 的时间比例字段一致，双向符号/越界/缺失 transfer 门通过。没有新增声压、温升或细胞 transfer 证据。
- 使用项目 Python 3.10.12 对目标测试清单重跑，**2654 passed, 0 failed, 0 errors**，收据为 `cycle_16/targeted_regression_receipt_v3.json`，日志为 `cycle_16/targeted_regression_v3.log`。这是当前源码工程回归，不是动物验证。
- 一次系统 Python 3.9 的共同时间轴命令因 `dataclasses.field(kw_only=...)` 失败，已保留为环境失败记录，随后在 Python 3.10.12 中通过。该环境失败不计入模型失败。
- 双向 direct-LCN 审计首次运行因把病态未参数化条件的 `evidence_label=engineering_unparameterized_disease` 误写成严格 `engineering` 而失败。失败目录未生成收据，错误已定位并修正为同时检查请求的 `synthetic` 标签、`biological_validation=false` 和允许的未参数化疾病工程标签。修正后的 `bidirectional_route_control_audit_02` 六项检查全部通过。该失败保留在本日志中，不删除或改写为通过。
- 为避免只依赖审计脚本自身，新增 `verify_bidirectional_route_control.py`，对 excite/inhibit 方向、三目标列表、同一时间窗、sham 零 block 和证据边界进行独立读取复核，结果 7/7 通过。刷新后的 cycle_16 清单登记 56 个证据文件，仍为 `real_samples=0`、`animal_count=0`、`biological_validation=false`。
- README、模型优化状态和最终审查已同步最新 `2654` 项回归及 56 文件 cycle_16 清单。清单总字节数为 740,716，状态字段未改变。

### 2026-12-28 11:27–11:32 UTC · TUS 路线目标白名单前移

- 代码审查发现 `evaluate_bidirectional_tus()` 单独调用时只对 `direct_lcn` 做目标白名单检查，`sensory_auditory` 和 `off_focus` 可能接受其他路线目标。该漏洞会让底层 transfer 接口绕过路线语义，已在 `tus_bidirectional.py` 增加三条路线的显式允许目标集合。
- 新增跨路线故障注入测试，`sensory_auditory→Lat_E_L` 和 `off_focus→Lat_E_L` 均 fail-closed。TUS/route/runner 定向测试为 **39 passed**。
- 修复后重新运行 direct-LCN 双向工程审计和独立复核，`bidirectional_route_control_audit_03` 的方向、三目标、同一时间窗、sham 和证据边界全部通过。当前 transfer gate `tus_transfer_gate_05` 的 excite/inhibit、载频越界和缺失 transfer 三项仍通过。
- 使用项目 Python 3.10.12 重跑完整 cycle_16 目标测试，**2656 passed, 0 failed, 0 errors**，最新收据为 `targeted_regression_receipt_v4.json`。修复没有增加真实样本或改变 `SCA_unspecified`、`biological_validation=false`。
- v4 收据、双向审计和目标白名单源文件加入 cycle_16 后，清单刷新为 65 个证据文件、842,621 字节，`network_runs=327`、`real_samples=0`、`animal_count=0` 保持不变。
- 路线修复后重新生成当前源码收据 `model_hierarchy_audit_04`、`calibration_contract_audit_02`、`common_synaptic_axis_audit_02`、`common_axis_mechanism_exchange_02`、`mechanism_identifiability_counterexample_02`、`tus_route_target_coverage_02` 和 `tus_fraction_consistency_02`。相应 gate/独立复核均通过，机制反例仍为 `non_identifiable_under_declared_readouts`，路线仍为代表性工程控制。最新清单为 87 个证据文件、1,343,112 字节，状态字段不变。
- 对 cycle_16 内 56 个 JSON 文件进行严格解析和有限数值检查，未发现解析错误、NaN 或 Infinity。该检查只验证收据格式，不升级证据等级。
- 当前 manifest 重新运行 `architecture_audit_02`，仍确认 22 populations、50 pathways、70,876 generated edges、两份 manifest 相同，`Golgi_L` 是从 `Ia/Skin` 出发唯一不可达群体。该结构缺口保持 Rebuild 风险，不用未约束的补边覆盖。
- 新增 `audit_model_hierarchy_timestep.py` 对 M0/M1/M2 在 0.1、0.05 和 0.025 ms 的合成数值敏感性进行预声明阈值检查。最大差异为 M1 速率 2 Hz、M2 CV2 0.0091，全部工程 gate 通过，收据见 `cycle_16/model_hierarchy_timestep_audit_01/receipt.json`。这只说明当前数值实现稳定，不能替代年龄匹配的外侧核留出验证。
- 独立重新计算 cycle_16 inventory 的 36 个源码哈希和 94 个证据文件哈希，错误数与缺失文件数均为 0。该复核确认清单完整性，不改变任何科学证据等级。

### 2026-12-28 11:47–12:00 UTC · cycle_17 工程读出、动物级留出和 ClampQuality 复核

- 先核对暂停前工作树和现有 cycle_16 收据，未重跑已通过的 2,656 项 cycle_16 目标回归。当前源码仍保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。
- 在项目 Python 3.10.12 下重新运行外侧核相关的 cohort、holdout、spontaneous measurement、truth recovery、synaptic replay、ClampQuality、TUS transfer 和 mechanism-profile 测试，共 **195 passed, 0 failed, 0 errors**。日志与收据见 `cycle_17/targeted_regression_01.log` 和 `cycle_17/targeted_regression_receipt.json`。
- 新增 `scripts/research/run_cycle17_engineering_readouts.py`，在固定 22-population scaffold、seed=23、dt=0.1 ms、exchange=0.5 ms、1 s 合成窗口上运行 PC-loss + intrinsic/local compensation 候选。分别使用 synthetic direct-LCN `inhibit` 和 `excite` transfer，逐群体输出 `firing_rate_hz`、`CV2`、`ISI-CV` 和长暂停负担，并保留 DD/UD/DU/UU 输入/内在交换。
- 该轮专用读出完成 8 次四态交换，等价于 32 个固定图网络状态。收据、PNG/SVG 图和中文说明见 `cycle_17/engineering_readouts_01/`。所有值均为 `engineering/synthetic`，只用于接口和数值行为检查。
- 合成 direct-LCN inhibit 的 Lat_E 读出相对 DD 为速率 13.61→11.49 Hz、CV2 0.184→0.224、ISI-CV 0.788→0.694、长暂停比例 0.061→0.078。excite 方向为速率 13.61→15.78 Hz、CV2 0.184→0.175。该方向性只说明当前 synthetic transfer 的算术响应，不能解释为超声纠正 SCA。
- 运行 `audit_network_cohort.py`、`audit_clamp_quality_gate.py` 和 `audit_synthetic_truth_recovery.py`。动物级 freeze/unblind 反例、四种 ClampQuality 故障门和训练/留出真值恢复全部通过。它们只验证分区、来源、质量和接口，不增加真实动物或生物学证据。
- `cycle_17/current_working_tree_manifest.json` 登记 36 个证据文件、197,107 字节、32 个专用网络状态运行，逐文件 SHA256 复核无误。cycle_17 清单与 cycle_16 分开保留，未覆盖历史收据。
- 本轮没有修改主模型的默认疾病状态，也没有把 PC-loss 候选提升为 SCA 亚型。下一最高优先级仍是获取年龄/亚型匹配的 Lat_E、Lat_I_local、Lat_I_NO 细胞身份、PC-evoked IPSC、局部 IPSC、MF-EPSC 和 TUS 声学/温升/细胞 transfer 数据，然后按动物级冻结留出重新校准。

### 2026-12-28 12:02–12:03 UTC · 共同突触轴直接构造访问门修复

- 代码审查发现 `CommonSynapticTimeAxis.validate()` 直接构造对象时没有重复核查 `condition`、`split` 和 `evidence_label`，也没有阻断手工写入 `D_TUS`。这会留下绕过底层 `CurrentWaveform` replay 开发门的接口风险。
- 现在共同轴显式限制 condition 为已登记条件或 synthetic、split 为注册分区、evidence label 为允许的 replay 来源，并在开发接口中拒绝 `D_TUS`。未来真实 D_TUS 解盲后的使用必须走独立的 custody-bound 入口，不能通过对象布尔值解锁。
- 新增四项直接构造故障注入，当前定向回归为 **199 passed, 0 failed, 0 errors**。收据 `cycle_17/targeted_regression_receipt_v2.json`，旧 195 项收据保留为历史版本。
- 该修复只收紧数据访问合同，不修改任何神经参数、疾病候选或 TUS transfer，也没有新增真实样本。

### 2026-12-28 12:04–12:06 UTC · cycle_16 完整目标回归

- 使用暂停前保存的 `cycle_16/targeted_test_files.txt`，在项目 Python 3.10.12 下对当前源码完整重跑，结果为 **2,660 passed, 0 failed, 0 errors**。收据见 `cycle_17/cycle16_targeted_regression_receipt.json`，日志见 `cycle_17/cycle16_targeted_regression_after_axis_gate.log`。
- 4 项新增共同轴故障注入包含在该回归中。固定图计数、四态机制交换、TUS 路线白名单、ClampQuality 和模型层级回归均保持通过。
- 该回归仍是工程软件证据，未增加真实样本、动物数量、声学标定或生物学验证。

### 2026-12-28 12:07 UTC · 当前源码机制不可辨识性复算

- 重新运行 `audit_mechanism_identifiability.py`，在 seed=23、1 s 固定窗口和当前源码下，PC-loss + local compensation 与无局部补偿的两个不同参数集合在 Lat_E 的 firing rate、CV2、ISI-CV 和长暂停读出差异分别为 0.0133、0.00792、0.000264 和 0.00379，均落入预声明工程容差。
- 收据见 `cycle_17/mechanism_identifiability_01/receipt.json`，状态仍为 `non_identifiable_under_declared_readouts`。这进一步否定仅靠放电读出确定 PC 抑制损失机制的做法，优先级仍是 PC-evoked IPSC、局部抑制 IPSC 和共同 PC/MF 时间轴。
- 该复算为固定 seed 合成反例，不是动物拟合，也没有打开任何 SCA 或 TUS 结论。

### 2026-12-28 12:10 UTC · 参数证据准入矩阵

- 新增 `cycle_17/model_parameter_evidence_matrix.md`，逐项映射 PC→LCN、PC intrinsic、DCN readout、EPSC/IPSC、TUS direct/sensory/off-focus、温升和行为模块到原始 DOI、可允许的解释、最低拟合证据和当前状态。
- 矩阵明确禁止把公开 DCN 均值、转录组倍数、二维 mV 场形状或 synthetic TUS gain 直接写成 SCA/TUS 定量参数。它只冻结证据升级顺序，不增加任何样本或模型自由度。

### 2026-12-28 12:14 UTC · cycle_17 去留矩阵

- 新增 `cycle_17/decision_status_20261228.md`，分别给固定 scaffold、M0/M1/M2、PC-loss、SCA profile、TUS direct/sensory/off-focus、EPSC/IPSC 接口和行为闭环标记 Keep、Revise 或 Stop，并写明最低恢复证据。
- 当前判断没有被合成读出改变。工程接口可继续，SCA 亚型参数和 TUS 剂量/疗效仍暂停，机制归因仍不可辨识。

### 2026-12-28 12:15 UTC · 机制表述纠偏

- 复核 `mechanism_profiles.py` 发现候选注释把 van der Heijden 2024 的核内 signature 过度概括为“更规则”。已改为中性表述，明确文献只显示 rate/regularity signature 可改变，当前 regularity-oriented profile 是可证伪工程竞争者，不是文献结论。
- `test_mechanism_profiles.py`、`test_parameter_status_report.py` 和机制交换测试共 **15 passed**。该修正不改变任何参数和收据，仅降低文献外推风险。

### 2026-12-28 12:20–12:25 UTC · 公开邻近方向多 seed 工程筛选

- 新增 `scripts/research/run_cycle17_public_neighbor_screening.py`，在固定 scaffold 上对预先冻结的
  `pc_factor ∈ {0.40, 0.60, 0.80, 1.00}` 和 `lat_e_bias_factor ∈ {0.30, 0.50, 0.70, 0.90, 1.10}`
  网格运行 3 个随机种子，共 60 个 D_sham 工程状态，并保留一个 seed=23 的 H_sham 参考。
- 收据见 `cycle_17/public_neighbor_direction_screening_01/receipt.json`。固定图、有限性、网格完整性和
  synthetic 边界检查全部通过。cycle-17 清单更新为 53 个证据文件、521,888 bytes、93 个专用 network runs。
- H_sham 的 Lat_E_L 参考为 11.93 Hz、CV2=0.291、ISI-CV=1.189。较低 bias 可产生低率，甚至静默，
  但低率点的 CV2/ISI-CV 并不稳定地同时升高。例：`pc=1.00,bias=0.90` 的三 seed 均值为 7.98 Hz、
  CV2=0.313、ISI-CV=0.779，说明仅降低内在驱动也能改变率和部分规律性读出。`pc=0.60,bias=0.30` 的
  三个 seed 均静默，CV2、ISI-CV 和长暂停指标按预先规则保持 undefined，不能填零。
- 该筛选没有选出正式参数，也没有把公开深部核结果映射成 Lat_E 或 SCA3。它强化了竞争机制结论：
  当前放电率、CV2、ISI-CV 和长暂停读出无法区分 PC 抑制改变与内在驱动改变。后续真实数据优先加入
  PC-evoked IPSC、局部 IPSC、F-I 和共同 PC/MF 时间轴，而不是继续追逐网格中的某个表面方向。
- 新增 `scripts/research/verify_public_neighbor_screening.py`，独立重算全部聚合统计，并以
  `seed=29, pc_factor=1.00, lat_e_bias_factor=0.90` 作为哨兵点重新运行固定图。网格去重、聚合重算、
  固定图、证据边界和哨兵逐项读出均通过，结果保存在同目录 `verification.json`。cycle-17 清单的
  `network_runs` 更新为 94，包含这次独立哨兵重跑。

### 2026-12-28 12:28–12:31 UTC · PC-loss 与内在机制多群体竞争比较

- 新增 `scripts/research/run_cycle17_competing_mechanisms.py`，在 3 个 seed 上并列运行
  `H_sham`、`PC_loss_only`、`intrinsic_only`、`local_compensation` 和
  `PC_loss_plus_intrinsic`，读取 Lat_E、Lat_I_local、Lat_I_NO、IO 的 firing rate、CV2、
  ISI-CV 和长暂停指标，共 15 个工程状态。
- `PC_loss_only` 相对 H_sham 的三 seed 均值方向为 Lat_E +9.10 Hz、Lat_I_local +3.69 Hz、
  Lat_I_NO +5.55 Hz、IO −0.07 Hz。`intrinsic_only` 则为 Lat_E −7.08 Hz、Lat_I_local −2.19 Hz、
  Lat_I_NO −3.93 Hz、IO +0.07 Hz。联合候选的 Lat_E +1.50 Hz、Lat_I_local +1.68 Hz、
  Lat_I_NO +2.13 Hz，说明内在改变可以显著抵消 PC-loss 的放电方向。这里的方向只属于当前
  synthetic scaffold，不是病鼠观测。
- 收据见 `cycle_17/competing_mechanisms_01/receipt.json`。独立 `verify_competing_mechanisms.py`
  重新计算全部聚合统计，并对 `PC_loss_only, seed=29` 重跑哨兵，全部检查通过。cycle-17
  `network_runs` 更新为 110，`real_samples=0`、`animal_count=0`、`biological_validation=false`
  未改变。
- 该结果支持保留至少 PC-loss-only、intrinsic-only 和联合模型三类竞争假设。它不能决定 SCA
  中哪一条轴真实改变。需要同一动物的 PC-evoked IPSC、局部 IPSC、F-I 与细胞身份分层记录来
  约束这些方向，不能用综合放电读出替代。
- 新增脚本后运行核心 profile、runner、TUS、突触重放和真值恢复定向回归，结果为 **53 passed,
  0 failed, 0 errors**。本次只确认软件合同未被审查脚本改变，不升级任何生物学证据。
- 由 `plot_competing_mechanisms.py` 生成了 `competing_mechanisms.png/.svg`，以相对 H_sham 的
  firing-rate 变化展示四类竞争候选在四个核群体上的方向。图是可复现的工程图，不是动物结果。
- 额外读取默认 manifest 并运行 100 ms `D_sham` smoke，确认默认状态仍为
  `disease_status=unparameterized_neutral`、`evidence_label=engineering_unparameterized_disease`、
  `biological_validation=false`、`animal_count=0`。竞争 profile 只在明确传入工程脚本时激活。
- 对 cycle-17 当前清单的 60 个证据文件执行 SHA256、JSON 解析和有限值检查，结果为
  `missing=0`、`bad_hash=0`、`bad_json=0`、`nonfinite=0`。清单状态仍为
  `real_samples=0`、`animal_count=0`、`biological_validation=false`。

### 2026-12-28 12:37–12:42 UTC · TUS 双向竞争矩阵

- 新增 `scripts/research/run_cycle17_tus_competitor_matrix.py`，在 `PC_loss_only`、
  `intrinsic_only` 和 `PC_loss_plus_intrinsic` 三个 profile、三个 seed 及 direct-LCN
  synthetic `sham/inhibit/excite` 条件下运行 27 个状态。每个 active TUS 状态都与同 seed 的
  `D_sham` 配对，记录 Lat_E、Lat_I_local、Lat_I_NO 和 IO 的 firing rate、CV2、ISI-CV 和长暂停。
- 当前合成 transfer 的 Lat_E firing-rate 方向在三个 profile 中一致，inhibit 约降低 1.6–2.0 Hz，
  excite 约增加 1.8–2.1 Hz。其他群体的方向和幅度依赖 profile，不能把这一算术方向写成细胞直接
  作用或治疗恢复。TUS 矩阵图见 `cycle_17/tus_competitor_matrix_01/tus_competitor_matrix.png/.svg`。
- `verify_tus_competitor_matrix.py` 对 27 个状态和 `PC_loss_only, seed=29` 的 sham/inhibit/excite
  哨兵重跑全部通过。cycle-17 `network_runs` 更新为 140。该矩阵仍不提供脑内声压、温升、细胞
  transfer、耳蜗控制或疗效证据。
- 更新模型卡后，`test_model_card_manifest_consistency.py`、`test_mechanism_profiles.py` 和
  `test_tus_bidirectional.py` 定向回归为 **29 passed**。

### 2026-12-28 12:46–12:47 UTC · TUS 多目标覆盖再审

- 用当前源码重新运行 `audit_tus_route_target_coverage.py`，收据见
  `cycle_17/tus_route_target_coverage_recheck_01/receipt.json`。direct-LCN 仍只实现 Lat_E_L
  的代表性 `AcousticExposure` 目标，Lat_I_local 和 Lat_I_NO 处于未覆盖状态。sensory-auditory
  与 off-focus 也分别只覆盖一个代表目标。
- signed-current 行可以逐目标注入，但这不等于多目标声场已经实现。该缺口保持为 TUS `Revise`，
  需要逐群体声场映射、独立声学标定和每个目标的神经响应，不能用当前合成 transfer 补齐。
- 独立覆盖复核首次运行因把字典列表直接转换为集合而触发 `TypeError: unhashable type: dict`，
  失败记录保留在当前会话日志中。修正为按 route 字段核对后，`verify_tus_route_target_coverage.py`
  的 schema、路线集合、manifest 一致性和代表性覆盖检查全部通过，结果见同目录 `verification.json`。
- 相关 route-control、TUS coverage 和模型卡一致性定向回归为 **18 passed, 0 failed, 0 errors**。

### 2026-12-28 12:53–12:58 UTC · 开源 PC→DN 因果方向桥接

- 发现并核对原仓库 `/root/work/DN_SCA_TUS_open_source` 中 v17 source-silencing 的四个源文件。
  当前桥接审计 `cycle_17/open_data_pc_dn_bridge_01/receipt.json` 逐项确认 SHA-256、10 个配对 seed、
  rate gate、burst 方向、当前 `PC_L→Lat_E_L` 抑制边和禁止升级项，全部通过。
- 该开源正常缩减模型结果的 PC source silencing 使 DN_E 总体 rate 增加 24.51 Hz，95% CI 为
  24.40–24.63 Hz，burst fraction 增加约 0.440。它支持“正常 PC→DN 抑制方向和总体率因果”的结构先验，
  同时明确 millisecond PC-pause/rebound timing 未被识别。
- 该证据没有进入当前模型参数拟合，也没有改变 `SCA_unspecified`、TUS transfer 或生物学验证状态。
  参数矩阵已新增 `normal_model_causal_sign_prior_only` 条目。当前仍需要同亚型、同年龄、同核团的
  PC-evoked IPSC 和细胞身份数据。
- 对不存在的 source root `/tmp/nonexistent_dn_source` 做故障注入，桥接脚本以 exit=1 返回，明确
  拒绝缺失原始源文件和结果哈希。该失败作为 fail-closed 记录保留，未写入 cycle 收据。
- 桥接后运行机制 profile、TUS、route-control 和模型卡一致性定向回归，结果为 **43 passed,
  0 failed, 0 errors**。

### 2026-12-28 13:02–13:05 UTC · 开源共同输入特异性桥接

- 读取原仓库 v16 corrected common-input control 结果，并核对 contract、结果 JSON、seed 指标、
  null permutation 和 worker config 的 SHA-256。4250 ms 持续时间一致，原始事件锁定关联、时间
  移位差值和度匹配拓扑差值的 95% CI 均跨越零。
- 当前模型清单、共同时间轴的注册 split 和来源合同均通过桥接检查。状态登记为
  `normal_common_input_specificity_not_demonstrated`，只要求 PC/MF 时序分析保留时间移位和拓扑
  对照，禁止根据自发共变事件拟合 PC→Lat_E 延迟或权重。
- 该证据不进入 SCA 或 TUS 参数拟合，没有打开任何疾病或治疗结论。

### 2026-12-28 13:07–13:09 UTC · 抑制性细胞身份边界桥接

- 核对 GSE160471 正常小鼠小脑核细胞级矩阵及其 17 个源文件的 SHA-256。i1、i2.1、i2.2、i2.3、
  i3 的正常身份候选和 Lat/Int/Med 核分布可以追溯，逐细胞投射身份和功能电生理推断均被原审计禁止。
- 当前桥接收据 `cycle_17/open_data_dn_inhibitory_identity_bridge_01/receipt.json` 全部通过，
  状态为 `normal_identity_boundary_only`。当前模型继续分开 `Lat_I_local_L` 与 `Lat_I_NO_L`，
  但没有把任一转录组类别直接写成已确认的投射或疾病细胞类型。
- 桥接后核心 profile、TUS、route-control、突触重放和模型卡一致性回归为 **57 passed,
  0 failed, 0 errors**。
- 更新 open-data validation plan 和模型卡后，模型卡、机制 profile、TUS 和 route-control 定向
  回归为 **43 passed, 0 failed, 0 errors**。

### 2026-12-28 13:16–13:19 UTC · 正常 PC–DCN 短潜伏期证据桥接

- 修正并运行 `scripts/research/audit_open_data_normal_pc_dcn_bridge.py`。脚本直接读取已锁定的
  `manifest_v2.json`，避免在系统 Python 3.9 中导入需要 Python 3.10 的完整 dataclass 后端。
  该环境差异只影响脚本运行方式，不改变模型源码或参数。
- 收据位于 `cycle_17/open_data_normal_pc_dcn_bridge_01/`。源文件存在性、SHA-256、24 个
  PC–DCN 配对、其中 20 个短潜伏期负向配对、0–5 ms 窗口、麻醉大鼠和无超声条件共 11 项检查全部通过。
  当前 `PC_L→Lat_E_L` 边保持抑制符号，2 ms 延迟落入该正常邻近数据的窗口。
- 该资料只提供正常线路方向和毫秒时间尺度先验。它不能校准八月龄小鼠、外侧核终末脑片、SCA
  或 TUS，未进入任何疾病或治疗参数拟合。桥接状态为
  `normal_short_latency_sign_and_window_prior`。
- 已生成该目录 `sha256.json`，并将脚本加入 `refresh_cycle17_inventory.py`。清单刷新后为
  82 个证据文件、935,448 bytes、140 个工程 network runs，`real_samples=0`、`animal_count=0`、
  `biological_validation=false` 保持不变。
- 本轮只完成公开正常证据的只读边界桥接，尚未完成真实 SCA 参数化、声学/细胞 transfer 标定或行为闭环。

### 2026-12-28 13:22–13:25 UTC · 正常 PC–DCN 桥接后回归

- 在项目声明的 Python 3.10.12 环境中，按 cycle-16 原始 94 个测试文件完整重跑，结果为
  **2660 passed, 0 failed, 0 errors**。日志和收据分别为
  `cycle_17/cycle16_targeted_regression_after_normal_pc_dcn_bridge.log` 与同名 `receipt.json`。
- 回归只验证源码和数据合同兼容性，不启动 network runs，也不增加动物或生物学证据。刷新后的
  cycle-17 清单为 84 个证据文件、939,818 bytes、140 个工程 network runs，
  `real_samples=0`、`animal_count=0`、`biological_validation=false` 仍保持不变。
- 参数证据矩阵新增 `normal_short_latency_sign_and_window_prior` 行，将该公开邻近证据限制为
  正常线路符号和 0–5 ms 时间窗先验，未改变任何可拟合参数状态。
- 模型卡同步记录该桥接的物种、麻醉、核团和疾病外推边界。模型卡、机制 profile 和 TUS
  transfer 定向回归为 **29 passed, 0 failed, 0 errors**。
- 对不存在的 `/tmp/nonexistent_dn_sca_source` 做故障注入。脚本以 exit=1 返回，收据状态为
  `not_admitted`，且 `source_files_present=false`、`source_hashes_match=false`。失败记录保留在
  `cycle_17/open_data_normal_pc_dcn_bridge_fail_closed_01/` 和对应日志中，未写入任何模型参数。
- 含失败记录后 cycle-17 清单为 88 个证据文件、947,016 bytes。该计数包含审计输出与失败记录，
  工程 network runs 仍为 140，真实样本和生物验证状态未改变。

### 2026-12-28 13:32–13:34 UTC · Golgi 结构缺口最小动态探针

- 读取当前 manifest 和固定后端，在 seed=23、200 ms、dt=0.1 ms、exchange=0.5 ms 下分别运行
  `H_sham` 与保持中性的 `D_sham`。两种条件共用同一固定图，`Golgi_L` 均为 0 个尖峰。
- manifest 显示 `Golgi_L` 入度为 0，只有 `Golgi_L→Granule_L` 输出边。因此该输出边在当前
  基线运行中没有动态源，不能支持已实现的完整颗粒层抑制环路。
- 未增加 MF→Golgi 或 Granule→Golgi 连接。缺少连接规则、权重、时延和同条件实验约束时，
  自动补边会把解剖常识误写成模型参数。Golgi 模块已在去留矩阵中更新为 `Revise, blocked`。
- 收据见 `cycle_17/golgi_activity_probe_01/`。该探针只暴露工程缺口，不提供生物学、SCA、
  TUS 或行为证据。清单更新为 91 个证据文件、950,556 bytes，工程 network runs 仍为 140。

### 2026-12-28 13:35–13:36 UTC · 定向回归环境失败与修复

- 一次定向回归忘记设置 `PYTHONPATH=src`，Python 3.10 环境在收集阶段以 exit=2 报
  `ModuleNotFoundError: dn_sca_tus.full_network`。失败输出保留在
  `cycle_17/logs/targeted_regression_missing_pythonpath.txt`。
- 使用项目约定的 `PYTHONPATH=src` 重新运行相同三份测试，结果为 **29 passed, 0 failed, 0 errors**。
  该环境纠正不涉及源码或模型参数。
- 公开桥接报告补充了 4 个 session、18/24（75%）负向配对、−50 至 −10 ms 基线窗和原文的
  5 ms 连接判据，并重新生成成功与 fail-closed 收据。当前 cycle-17 清单为 92 个证据文件、
  953,671 bytes，SHA-256、JSON 和有限值检查均通过。
- 参数证据矩阵新增 MF/Granule→Golgi 上游驱动条目。相关文献只支持连接类别的定性存在，
  不能提供当前 reduced scaffold 所需的连接概率、权重或时延，因此状态为
  `blocked_missing_connection_parameters`，没有补边。
- 追加合成直流诊断：向所有 Golgi 单元施加 0、50、120、200 pA 时分别得到 0、0、507、917
  个尖峰。它确认单元在外部驱动下可放电，但不能把这些电流当作生物输入。明细写入
  `golgi_activity_probe_01/intrinsic_drive_probe.json`，当前清单为 93 个文件、956,142 bytes。
- 去留矩阵将 M0/M1/M2 健康校准层限定为 DN-focused calibration。完整小脑皮层整合基线需先解决
  Golgi 上游连接缺口，避免把无源 Golgi 输出误写成已验证的基线网络。
- 新增 `golgi_reconstruction_minimum_plan.md`，把 MF→Golgi、Granule→Golgi 的文献边界、最低
  波形和连接数据、动物级留出、通过条件及否定条件写成可执行的补测方案。该方案不授权自动补边。
- 文档纳入后 cycle-17 清单为 95 个证据文件、964,701 bytes，SHA-256、JSON 和有限值检查仍全部通过。
- 新增 `tus_bidirectional_minimum_plan.md`，把 excite/inhibit/biphasic 的工程语义、direct/sensory/
  off-focus/thermal 对照、细胞 transfer 最低数据和独立留出准入写成可执行方案。该方案继续
  保持 TUS 为 `synthetic only`，不授权剂量或疗效结论。

### 2026-12-28 14:02–14:03 UTC · 运行环境 doctor

- `dn_sca_tus doctor` 首次运行发现 `HDF5_USE_FILE_LOCKING` 未设置，唯一失败项为
  `hdf5_file_locking`。原始输出保留在 `cycle_17/logs/doctor_unset_hdf5_file_locking.txt`。
- 按项目复现约定设置 `HDF5_USE_FILE_LOCKING=FALSE` 后，依赖、NEST 3.9.0、BSB 7.3.1、
  NESTML 8.2.0、cerebmodule.so 和 86/86 资产检查均通过。修正输出保留在
  `cycle_17/logs/doctor_hdf5_file_locking_false.txt`。该问题属于运行环境，不是模型结果。
- 当前 cycle-17 清单为 97 个证据文件、968,034 bytes，工程 network runs 仍为 140，
  `real_samples=0`、`animal_count=0`、`biological_validation=false` 未改变。

### 2026-12-28 14:26–15:01 UTC · 三窗口并行审查与协调封存

按三窗口规范启动健康基线、SCA 机制和 TUS 可辨识性三个隔离窗口。窗口产物统一写入独立重构工作树的 `research/full_network_rebuild_20261219/multi_window/`，原始仓库保持只读。

- 窗口一完成架构与健康基线审查。当前 22 群、2,576 个 reduced 单元、50 条路径、70,876 条动态边和 46,540 条核心边保持一致。`Golgi_L` 入度为 0，H_sham 与中性 D_sham 均无 Golgi 尖峰。M0/M1/M2 仍为 `selected_model=None`，仅作工程校准阶梯。
- 窗口二完成 SCA 亚型证据、竞争机制、多群体读出、四态交换和不可辨识反例交接。SCA3 有 PC 与 DCN 放电异常证据，但没有同亚型、同目标核团的 PC→DN IPSC 定量。局部补偿与无补偿在预声明静态读出容差内不可辨识，未激活疾病 profile。
- 窗口三完成 direct/sensory/off-focus/sham 路线、双向 signed transfer、目标白名单、biphasic gate、越界和缺失 transfer fail-closed 审查。Python 3.9 运行在导入阶段因 `kw_only` 不兼容而失败，Python 3.10.12 的 isolated checks 与 independent recompute 通过。所有 transfer 仍是 synthetic，未打开剂量或疗效门。
- 主窗口新增 `scripts/research/audit_multi_window_coordination.py`，对三个窗口文件、规范 handoff、哈希和边界字段独立核对，`coordination_audit_01/receipt.json` 状态为 `passed=true`。
- 主窗口新增隔离 `cycle_17/golgi_upstream_candidate_01/`。依据 Geminiani 2019 Table 3 的 Glom→GoC、aa→GoC、pf→GoC 权重/时延，在候选副本加入三条路径。seed=23 和 seed=29 复算均使 Golgi 产生动态尖峰，但 indegree 是 reduced-network scaling candidate，不能进入 canonical manifest。`PATCH_REVIEW.md` 记录修改、回滚、测试和证据等级影响。
- 历史 TUS fraction 收据保留 3 个 stale mismatch。当前 smoke 一致，未删除历史失败。

本轮仍保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。没有修改 canonical manifest、runner、疾病 profile 或 TUS 核心。

### 2026-12-28 15:04–15:07 UTC · 三窗口整合后完整目标回归

在三窗口交接、Golgi 候选和协调脚本封存后，按 cycle-16 原始 94 个测试文件运行完整目标回归。Python 3.10.12、`PYTHONPATH=src` 下结果为 **2660 passed, 0 failed, 0 errors**，收据位于 `cycle_17/final_targeted_regression_01/`。本次回归确认新增隔离审查没有改变 canonical runner、manifest、机制交换、TUS 路由和数据访问合同。

刷新后的 cycle-17 inventory 为 516 个证据文件、4,399,342 bytes、140 个 canonical engineering network runs。Golgi 候选的两次隔离运行单独记录，不计入 canonical network_runs。全局状态仍为 `real_samples=0`、`animal_count=0`、`biological_validation=false`。

### 2026-12-28 15:08–15:09 UTC · canonical D_sham 最终冒烟

一次只读结果汇总命令误读了不存在的 `RunReceipt.real_samples` 属性，失败日志保存在 `cycle_17/logs/final_smoke_attribute_error.txt`。该错误发生在 100 ms `D_sham` 运行完成后的汇总阶段，没有修改源码或写入结果。修正读取字段后，`final_canonical_smoke_01.txt` 显示 manifest 2,576 cells、50 pathways、70,876 dynamic edges，`disease_status=unparameterized_neutral`、`evidence_label=engineering_unparameterized_disease`、Golgi_L=0、`animal_count=0`、`biological_validation=false`，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

### 2026-12-28 15:10–15:11 UTC · Golgi 候选独立复算补封

报告重建候选目录后重新运行 `verify_golgi_upstream_candidate.py`，恢复了 `verification_seed29.json`。候选图哈希与 seed=23 主运行一致，seed=29 的 H/D 总尖峰和 Golgi 尖峰一致，Golgi=1,610，候选状态仍为 isolated engineering candidate。刷新后的 cycle-17 inventory 为 521 个证据文件、4,401,851 bytes，canonical network runs 仍为 140。

### 2026-12-28 15:12–15:13 UTC · Golgi 连接密度敏感性

在不改 canonical 图的隔离副本中测试了低、中、高三组 MF/aa/pf→Golgi indegree，分别为 25/9/37、50/18/74、75/27/111。seed=23 和 seed=29 均运行 200 ms。三组都产生 Golgi 活动，但 seed=23 的 Golgi 尖峰随密度为 1,322、1,459、1,683，总尖峰和 Granule 读出也随密度改变，说明连接数会实质影响网络输出。Lat_E 在这三点恰好保持 137 个尖峰，不能因此认为下游读出对结构不敏感。三组 H/D 在中性 `SCA_unspecified` 下完全一致。收据见 `cycle_17/golgi_upstream_sensitivity_01/summary.json`。该敏感性结果强化了“不能用单点候选晋级 canonical”的决定。

### 2026-12-28 15:17–15:19 UTC · 账号切换后的三窗口继续复核

- 读取原始仓库只读的 `docs/multi_window_prompts/README.md` 与 `window_launch_instructions.md`，并复核当前独立工作树、规范交接、manifest 和进程状态。三个窗口交接文件仍齐全，未发现活动的网络仿真进程，canonical manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。
- 重新运行 `audit_multi_window_coordination.py`。窗口一、窗口二和窗口三均通过文件、哈希、交接边界及全局状态检查。历史 TUS fraction 的 3 个 stale mismatch 继续保留，当前 smoke fraction 合同一致。
- 首次目标测试命令遗漏 `PYTHONPATH`，Python 3.9 收集阶段失败。按既有运行约定使用 `/root/.cache/dn-sca-tus-arm64/bin/python3.10`（3.10.12）和 `PYTHONPATH=.:src` 重跑 `synaptic_replay`、`tus_bidirectional`、TUS target coverage 和 exchange identity 测试，结果为 **90 passed, 0 failed, 0 errors**。两次环境失败输出均保留在 `cycle_17/continuation_audit_01/`，不计为源码回归失败。
- 本次只读复核未修改 manifest、runner、疾病 profile、TUS 核心或原始仓库。`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变，去留矩阵不变。
- 本轮结束后刷新 cycle-17 证据清单，当前清单覆盖 1,772 个证据文件、14,605,431 bytes，canonical engineering network runs 仍为 140。新增清单只反映证据文件登记，不代表新增动物或生物验证。

### 2026-12-28 15:20–15:21 UTC · 合成真值恢复与机制不可辨识复核

- 在不接入真实动物数据的条件下运行 `audit_synthetic_truth_recovery.py`。训练/留出动物身份分离、参数恢复、留出 RMSE 和波形电荷闭合五项工程门均通过。该结果只验证合成数据治理和接口，不代表真实数据可恢复。
- 运行 `audit_mechanism_identifiability.py`。在预声明的 firing rate、CV2、ISI-CV 和长暂停读出下，竞争参数集合状态为 `non_identifiable_under_declared_readouts`，差异分别为 0.01333 Hz、0.00792、0.000264 和 0.00379。该阴性结果强化了 PC-loss、内在变化和局部补偿不能仅靠当前静态读出区分的决定。
- 没有改变 manifest 或模型参数，未打开 SCA 机制准入门。
- 最终协调复核发现窗口一 SHA-256 清单引用的三个主窗口可变文件已在本轮刷新，先出现 3 个预期 hash mismatch。按 `coordinator_update` 规则仅重读并更新这三个条目的 hash 和字节数，未修改窗口正文、交接或源码。更新后三个窗口再次全部通过协调审计。

### 2026-12-28 15:24–15:25 UTC · 架构合同只读复核

- `audit_network_architecture.py` 再次确认 22 个群体、50 条路径和 70,876 条动态边。`Golgi_L` 仍无输入可达性，`Ia`、`Skin` 为外部编码器无上游，`MN` 为末端输出无下游，这些与既有工程合同一致。
- 该复核没有修改 canonical manifest。Golgi 缺口继续作为 cortex-integrated baseline 的阻断项，不能解释为真实小鼠 Golgi 静默。

### 2026-12-28 15:33–15:44 UTC · 定向原始文献补充与 IO 竞争机制接口

- 通过 NCBI PubMed E-utilities 和 PMC 全文补查 SCA3、SCA1、PolyQ 亚型和小鼠外侧核 LIFU。新增证据补充见 `cycle_18/literature_supplement_01/REPORT_zh.md`，检索收据和哈希均已保存。
- 新证据没有找到同亚型、同年龄、外侧核 PC-evoked IPSC 或逐细胞 TUS transfer。SCA1 下橄榄核脑片研究支持内在兴奋性竞争机制，SCA3 区域注射研究支持区域和白质/胶质竞争，外侧核 LIFU 研究只支持工程靶点和行为邻近证据。
- 新增 `io_intrinsic_excitability_candidate`，仅将 SCA1 相邻证据映射为可审计的 IO bias 假设轴，不自动激活，不改变 SCA_unspecified。修改理由、依据、回滚和风险见 `PATCH_REVIEW.md`。
- 修正后机制 profile、四态机制、runner、TUS 和 synaptic replay 定向回归共 **57 passed, 0 failed, 0 errors**。seed=23、20 ms IO 竞争网络探针已保存，明确标记为 engineering_probe_only。
- 一次单测错误把 IO 基线 bias 误写成 200 pA，失败记录保留，修正后基线 300 pA × 1.10 = 330 pA。
- 运行 `cycle_18/mechanism_competitor_matrix_01/`，比较 neutral、PC-loss、局部补偿、PC-loss+Lat_E intrinsic、low-rate 和 IO intrinsic 六个候选。三 seed、100 ms 的结果显示 IO 候选主要改变 IO 读出而不稳定改变 Lat_E 平均率，PC-loss 主要改变 Lat_E 和核内抑制群体。该轴分离支持保留竞争机制，不能用于选择病理机制。

### 2026-12-28 15:51–15:52 UTC · TUS 多目标 signed-transfer 接口审计

- 运行 `cycle_18/tus_multitarget_transfer_audit_01/`，对 direct-LCN、sensory-auditory 和 off-focus 三条路线同时声明全部 manifest 目标。每个目标均有独立 signed-current 行和 charge 账本，`all_targets_charged=true`。
- 31 项 TUS route-control 和 bidirectional 单测通过。该结果说明接口支持多目标工程电流投递，但不证明声场覆盖、脑内压力、温升或逐细胞 transfer。TUS 剂量和疗效门保持关闭。

### 2026-12-28 15:33–16:00 UTC · cycle-18 IO 竞争机制与完整回归封存

- 定向文献补充保留 `io_intrinsic_excitability_candidate` 作为 SCA1 下橄榄核相邻直接证据启发的竞争轴。该轴只修改隔离 profile 的 `IO_L.bias_pA`，300 pA × 1.10 = 330 pA，未修改 canonical manifest、PC→Lat_E、MF、TUS transfer 或疾病准入。
- `PATCH_REVIEW.md` 记录了修改理由、DOI 10.1093/hmg/ddae146、修改前后参数、单元测试、独立复算、回滚方案和新增风险。修正后的 `test_mechanism_profiles.py` 为 13 passed，独立复算确认 330 pA。该 profile 标记为 `adjacent_direct_competitor`、`candidate_only` 和 `activated_automatically=false`。
- 六候选矩阵 `cycle_18/mechanism_competitor_matrix_01/receipt.json` 在 neutral、PC-loss、局部补偿、联合内在补偿、low-rate competitor 和 IO intrinsic competitor 间完成 3 seed、100 ms 工程读出。IO 轴主要改变 IO 读出，不能凭当前 Lat_E 静态读出选择 SCA 机制。所有行保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。
- TUS 多目标 signed-transfer 审计确认 direct-LCN、sensory-auditory 和 off-focus 的目标账本均闭合，仍只有 synthetic signed-current。逐目标电流行不等于逐目标声场或逐细胞 transfer，TUS 剂量和疗效门继续关闭。
- 已完成原封存 94 个目标测试文件的完整回归。Python 3.10.12、`PYTHONPATH=.:src` 下为 **2664 passed, 0 failed, 0 errors**。原包装脚本在回归完成后未写 receipt，已根据完整 `pytest.log` 补齐 `cycle_18/full_targeted_regression_after_io/receipt.json`，没有重复运行测试。该收据明确标记为 reconstructed receipt，日志哈希已封存。
- 刷新 cycle-17 证据清单后为 1,797 个文件、14,673,087 bytes。协调审计首次发现窗口一对 coordinator-owned 清单文件的旧哈希，按既有规则只更新两项哈希并再次审计。三窗口最终均 `passed=true`，canonical manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。
- 没有新增真实样本、动物或生物学验证。去留矩阵不因工程回归或 IO 竞争轴改变。

### 2026-12-28 16:02 UTC · cycle-18 全局边界字段审计

- 对 cycle-18 内 17 个 JSON 收据进行了只读字段审计，检查 `disease_profile`、`real_samples`、`animal_count`、`biological_validation` 和 IO profile 的自动激活标记。
- 发现 0 项升级或不一致。canonical manifest 与所有含边界字段的收据保持 `SCA_unspecified`、0、0、false，IO 竞争 profile 仍 `activated_automatically=false`。
- 收据 `cycle_18/global_boundary_audit_01/receipt.json` 通过。该审计只检查元数据和收据边界，不构成生物学验证。

### 2026-12-28 16:03–16:04 UTC · 架构与可辨识性独立复核

- `architecture_recheck_01` 只读检查当前 manifest 和模型 manifest，确认 22 个群体、50 条通路、70,876 条生成边，两份 manifest 逐对象一致。`Golgi_L`、`Ia` 和 `Skin` 无声明入边，`Golgi_L` 仍是从外部编码器不可达的结构缺口。未启动网络仿真。
- `mechanism_identifiability_recheck_01` 在当前源码下重跑 PC-loss/局部补偿反例，四个 Lat_E 指标差异为 0.01333 Hz、0.007924、0.000264 和 0.003788，均在预声明工程容差内，状态仍为 `non_identifiable_under_declared_readouts`。
- 两项复核均保持工程证据边界，不改变任何模块去留或全局字段。

### 2026-12-28 16:07 UTC · 目标要求逐项审计

- 新增 `cycle_18/requirement_audit_01/REQUIREMENT_STATUS_zh.md`，逐项对照固定图、时序、机制交换、EPSC/IPSC、SCA 资料、TUS、动物留出、行为、收据和多窗口协调十项要求。
- 工程证据已覆盖固定图、数值合同、接口、合成留出和协调审计。真实动物数据、亚型匹配、声学标定和行为闭环仍登记为未完成，未用较窄的工程通过替代用户要求的完整科学验证。

### 2026-12-28 16:11–16:14 UTC · 三窗口延续审查交接

- 窗口一通过 PubMed/PMC 逐篇核对 MF→Golgi 和 Granule→Golgi。Tabuchi 2019（DOI 10.1523/JNEUROSCI.1448-18.2018）是最接近的成年小鼠直接 MF→GoC 证据，但只有 2–5 月龄、30°C。Hull 2013 为 P17–P22 大鼠，Cesana 2021 和 Pali 2025 为 P16–P21 小鼠。没有找到同时匹配八月龄小鼠、来源身份和记录温度的可校准参数。Golgi 继续 `Revise, blocked_missing_connection_parameters`，没有自动补边。
- 窗口二在固定图、1 s、dt=0.1 ms、exchange=0.5 ms、seeds 23/29/31 下比较六候选和四群体读出。PC-loss-only 的 Lat_E 平均率为 24.16 Hz，PC-loss+local compensation 为 24.13 Hz，联合内在补偿为 16.57 Hz，low-rate competitor 为 7.98 Hz，IO intrinsic competitor 主要改变 IO 而 Lat_E 为 15.09 Hz。18 行聚合复算和边界检查通过。结果继续支持不可辨识性，不能选择病理机制。
- 窗口二初次汇总读取不存在的 `RunReceipt.real_samples` 属性，失败记录已保留在 `grouped_readouts_failed_attempt.log` 和 `failed_boundary_receipt.json`。修正后复算通过。
- 窗口三只读解压用户超声 ZIP 并保存 16 个文件哈希。可保留 0.48–0.50 MHz 设备频率先验和相对 mV 场形状。xy 为 15×17 网格，xz 为 54×17 网格，物理步长和三维原点缺失。颅骨输出比约 0.620–0.903，0.7236 字段的物理定义未解析。资料不能支持 Pa、个体外侧核覆盖、温升或细胞 transfer。
- 新交接文件已写入 `multi_window/handoff/window_01_continuation_to_main.md`、`window_02_continuation_to_main.md` 和 `window_03_continuation_to_main.md`。主窗口协调审计重新通过，三个窗口状态均为 true。

### 2026-12-28 16:15 UTC · 延续交接边界元数据修复

- 新增 continuation handoff audit 初次发现窗口三 `sha256.json` 没有显式 `status_fields`。交接正文和 TUS 收据已有完整边界，因此该问题属于交接元数据缺口，不是模型或科学结论错误。
- 只在窗口三 SHA-256 清单中补入 `SCA_unspecified`、`real_samples=0`、`animal_count=0` 和 `biological_validation=false`，保留 coordinator_update 记录。
- 修复后三个延续交接的 handoff、SHA schema、边界字段和 Keep/Revise 建议全部通过 `continuation_handoff_audit_01`。协调审计再次通过。

### 2026-12-28 16:17–16:21 UTC · 用户声场资料独立复算

- 直接调用既有 `audit_network_field.py` 首次因环境缺少 `xlrd` 在导入阶段失败。失败命令和错误保存在 `cycle_18/user_field_independent_recompute_01/failed_attempt.txt`，分类为环境依赖失败。
- 随后使用标准库、`openpyxl` 和当前 `ExposureSchedule` 编写隔离 fallback 复算。ZIP 的 15 个成员逐一通过 SHA-256。xy 15×17 网格范围为 5.30–75.19 mV，xz 54×17 网格范围为 5.30–65.38 mV。
- 颅骨输出比复算为 0.6196–0.9031，0.723604 仍保留为未定义单位的电压输出比。0 增益时序在 0.1、0.05、0.025 ms 和两个 onset 下均为 150 ms、300 个脉冲、零注入。
- 独立收据继续明确 `pressure_pa=null`、`temperature_change_C=null`、`targeting_verified=false` 和 `transfer_function_validated=false`。该结果只加强工程资料完整性，未打开 TUS 生物学门。

### 2026-12-28 16:21–16:22 UTC · M0/M1/M2 当前源码复核

- 当前源码的 M0/M1/M2 hierarchy recheck 通过模型注册、条件完整性、M0 常数零效应、相同 seed 重放、无观测靶值不选择模型和 engineering-only 六项门。
- 当前时间步复核在 0.1、0.05 和 0.025 ms 下通过 M1/M2 的 rate、ISI-CV、CV2、长暂停和有限值检查。
- 这两项收据只证明数值合同和选择门可以运行。`selected_model` 仍为 `None`，没有真实外侧核记录时不晋级任何模型。

### 2026-12-28 16:23 UTC · 六候选分群结果图

- 根据窗口二 18 行、3 seed、1 s grouped receipt 生成 `cycle_18/figures_grouped_mechanisms_01/grouped_mechanism_firing_rates.png` 和可编辑 SVG。
- 图标题和收据明确标注 synthetic engineering，展示 Lat_E、Lat_I_local、Lat_I_NO 和 IO 的均值放电率，不用于选择 SCA 机制或宣称治疗效果。

### 2026-12-28 16:24 UTC · 目标矩阵补充

- requirement audit 追加三窗口延续交接、用户声场独立复算和 M0/M1/M2 当前源码复核，工程完成与真实数据缺口边界保持不变。

## 2026-12-28 16:29 UTC · 三窗口协调复核 02

**目的**：在不重复仿真和不改共享核心的前提下，核对三个窗口交接、输入哈希、证据边界、失败记录和当前运行状态。

**执行**：读取原始仓库三窗口说明文件及独立工作树的三个规范交接，运行只读脚本 `scripts/research/audit_multi_window_coordination.py --output research/full_network_rebuild_20261219/multi_window/coordination_audit_02`，复核 manifest SHA-256 和全局边界。

**结果**：`passed=true`。窗口一、二、三均通过文件存在性、交接边界和哈希检查。manifest SHA-256 为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。未发现本工作树中的前台科研计算。历史 3 个 fraction mismatch 保留为 stale artifact，当前 smoke 的 active fraction 为 0.5。

**科学边界**：没有新的真实样本、动物数据或声学标定。没有提升任何证据等级，没有选择 SCA 机制，没有宣布 TUS 疗效或行为改善。所有窗口建议和失败记录继续保留。

**下一步**：仅在获得真实八月龄、亚型匹配的电生理和声学/温升/配准资料后，重开相应校准门。当前继续保持 fail-closed。

### 2026-12-28 16:31 UTC · 边界与清单只读扫描

对 `multi_window/` 和 `cycle_18/` 的 68 个 JSON 收据递归检查 `real_samples`、`animal_count` 和 `biological_validation`，未发现非零或 true 的越界字段。manifest 只读核对为 22 个群体、2,576 个 reduced 单元、50 条路径、70,876 条动态边和 46,540 条注册核心边，四条件均标记为 `engineering_only`。本扫描未启动网络运行，未改变任何判断。

### 2026-12-28 16:34–16:36 UTC · 行为协议与动物级留出定向复核

- 针对目标审计中行为模块状态过于简略的问题，运行 7 个行为、平衡木、盲标、测量和动物级留出测试文件。首次结果为 309 passed，但包装脚本用系统 Python 3.9.9 写入了版本字段，虽然 pytest 实际由 Python 3.10.12 执行。该 provenance 错误保留在 `cycle_19/behavior_holdout_audit_01/receipt_failed_provenance.json`，并记录于 `FAILED_ATTEMPT.md`。
- 使用同一 `/root/work/DN_SCA_TUS_open_source/.venv/bin/python`（Python 3.10.12）重新运行同一测试集合，结果为 **309 passed, 0 failed, 0 errors**。收据由同一解释器写出，`verification.json` 检查版本、边界、哈希和失败记录均通过。
- 该复核提升的是行为保管、盲标、缺失值、时序冲突、步级分母、动物级留出访问和 fail-closed 工程证据。没有打开真实行为数据，没有生成运动轨迹，没有启用神经到身体动力学，也没有改变 `SCA_unspecified`、`real_samples=0`、`animal_count=0` 或 `biological_validation=false`。

### 2026-12-28 16:38 UTC · canonical 环境 doctor

- 使用 `/root/work/DN_SCA_TUS_open_source/.venv/bin/python`（Python 3.10.12）、`PYTHONPATH=.:src` 和 `HDF5_USE_FILE_LOCKING=FALSE` 运行 `python -m dn_sca_tus doctor`。
- NumPy、h5py、SciPy、PyYAML、BSB、BSB-NEST、NESTML、NEST、NEST module、路径隔离、86/86 资产和写入路径共 13 项通过，退出码为 0。收据见 `cycle_19/environment_audit_01/receipt.json`。
- 系统 Python 3.9.9 仍作为兼容性阻断保留。当前没有统一自动入口强制解释器版本，因此正式测试命令继续显式绑定 3.10.12。没有启动网络仿真，没有增加真实样本或动物数。

### 2026-12-28 16:40–16:42 UTC · canonical Python 包装器与故障注入

- 新增 `scripts/run_canonical_python.sh`，只接受 Python 3.10.x，设置工作树 `PYTHONPATH` 和 `HDF5_USE_FILE_LOCKING=FALSE`，并拒绝显式指定的 `/usr/bin/python3`。
- 正常入口、错误版本、空命令三种路径均完成测试。错误版本以退出码 78 fail-closed，未执行用户命令。
- 新增 `tests/unit/test_canonical_python_wrapper.py`，3 项通过。收据和独立验证见 `cycle_19/environment_wrapper_audit_01/`。
- 更新 `REPRODUCIBILITY.md`，要求正式回归通过该入口执行。该改动不触及模型参数、manifest、runner、疾病 profile 或 TUS 核心。

- 通过包装器再次运行 `./scripts/run_canonical_python.sh -m dn_sca_tus doctor`，13 项 doctor 检查仍全部通过，退出码 0。包装器收据追加 `doctor_via_wrapper_passed=true`，未启动网络仿真。

### 2026-12-28 16:44 UTC · canonical 入口交叉回归

通过新包装器运行突触重放、突触时间轴、TUS 双向、交换身份和动物级留出五组测试，共 **110 passed, 0 failed, 0 errors**。收据见 `cycle_19/wrapper_cross_regression_01/receipt.json`。该回归没有启动网络仿真，也没有改变疾病、TUS 或行为证据等级。

cycle-19 的证据目录索引已写入 `research/full_network_rebuild_20261219/cycle_19/README.md`，包含行为、环境、canonical 入口和交叉回归四组收据。

### 2026-12-28 16:46 UTC · cycle-19 边界复核

canonical 入口下递归检查 cycle-19 的 12 个 JSON 收据，未发现 `real_samples`、`animal_count` 或 `biological_validation` 越界。该检查只验证新收据边界，没有运行网络仿真。

### 2026-12-28 16:46–16:47 UTC · 协调清单陈旧哈希故障注入与修复

- `coordination_audit_03` 正确拒绝窗口一，原因是 `window_01_baseline/sha256.json` 中 coordinator-owned 的 `cycle_17/decision_status_20261228.md` 仍为旧哈希。该失败收据保留，说明主窗口更新记录后必须刷新窗口清单。
- 只更新窗口一 SHA-256 清单中的该 coordinator-owned 条目，并保留旧清单副本 `sha256_before_coordination_audit_03.json`。没有修改窗口正文、manifest、runner 或模型代码。
- `coordination_audit_04` 重新通过，三个窗口均 `passed=true`，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

### 2026-12-28 16:48 UTC · 协调审计最终复核

窗口一哈希在审计记录追加后再次刷新，`coordination_audit_05` 三窗口均通过。该过程保留了两次陈旧哈希失败/修复证据，没有触及模型代码。

`coordination_audit_06/receipt.json` 是当前最新协调收据，三窗口均通过，manifest 哈希未变。

要求矩阵已将可复现性状态修正为“统一入口已拒绝系统 Python 3.9，Docker 权威环境和跨主机复现仍未完成”。

canonical 包装器下 `dn_sca_tus models` 和 `dn_sca_tus assets verify` 均退出码 0，结果已追加到 `cycle_19/environment_wrapper_audit_01/receipt.json`。这些是 CLI/资产工程检查，不是网络仿真或生物验证。

`coordination_audit_07/receipt.json` 在更新窗口一 coordinator-owned 哈希后通过，三窗口均通过，manifest 哈希仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

### 2026-12-28 16:54 UTC · cycle-19 整合审计

新增 `scripts/research/audit_cycle19_integration.py`，只读检查本轮 9 项工程一致性门。结果全部通过，收据见 `cycle_19/integration_audit_01/receipt.json`，未启动网络仿真，未改变科学边界。

当前最新窗口协调收据为 `multi_window/coordination_audit_08/receipt.json`，三窗口均通过。

### 2026-12-28 16:58–17:01 UTC · 独立 PubMed 定向复核

- 重新检索并核对 5 个主题，共返回 180 篇候选。对 4 篇与当前边界最相关的原始研究保存摘要和 DOI，见 `cycle_19/literature_recheck_01/`。
- PMID 40475566（DOI 10.1101/2025.05.19.654856）在六种小鼠小脑疾病模型中没有发现 PC 与核细胞放电率的稳定反向关系，强化 PC-loss 与内在/输入机制不可由放电率唯一归因的判断。
- PMID 35660856（DOI 10.1242/dmm.049514）支持 SCA3 小鼠深部核和 PC 多层异常，但没有提供当前外侧核 PC-evoked IPSC 参数。
- PMID 32746292（DOI 10.1109/TNSRE.2020.3002207）支持小鼠 LCN-LIFU 作为靶点/行为邻近工程证据。PMID 34098539（DOI 10.1088/1360-6560/ac08b1）支持机械与 mechanothermal 路线的竞争控制。
- 这些资料没有进入 canonical manifest，没有激活 SCA profile，也没有打开 TUS pressure、temperature 或 cell-transfer 参数门。

最新窗口协调收据更新为 `multi_window/coordination_audit_09/receipt.json`，三窗口均通过。

cycle-19 整合审计已更新为 10 项检查，纳入独立 PubMed 证据和最新 `coordination_audit_09`，结果仍全部通过。

当前最新窗口协调收据为 `multi_window/coordination_audit_10/receipt.json`，三窗口均通过。

### 2026-12-28 17:14 UTC · 文献抽取哈希和 cycle-19 指针修复

- 将 `cycle_19/literature_recheck_01/pmc9367011_near_age_extract.json` 纳入文献目录哈希与验证收据。该抽取保留 PMID 35660856 的 34 周体内 DCN 数值，但明确 `direct_target=deep_cerebellar_nuclei_in_vivo_not_lateral_nucleus_specific`、`direct_PC_evoked_DN_IPSC=false`、`canonical_parameter_admission=false`。
- 在 `cycle_17/model_parameter_evidence_matrix.md` 和文献报告中补充近龄数值及限制。该条目仍为 `public_neighbor_only`，不得映射到 Lat_E/Lat_I 或八月龄外侧核脑片。
- `scripts/research/audit_cycle19_integration.py` 现检查近龄抽取并使用 `coordination_audit_10`。canonical Python 3.10.12 重跑结果为 **11/11 通过**，收据见 `cycle_19/integration_audit_01/receipt.json`。
- 未启动网络仿真，未修改 manifest、runner、疾病 profile 或 TUS 核心。全局边界仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

### 2026-12-28 17:15 UTC · 协调哈希刷新与最终整合

更新窗口一 coordinator-owned 哈希后，`coordination_audit_11` 三窗口通过。`audit_cycle19_integration.py` 改为检查 `coordination_audit_11`，在 canonical Python 3.10.12 下 **11/11 通过**。历史 `coordination_audit_03` 陈旧哈希失败仍保留。没有启动网络仿真或修改共享核心。

### 2026-12-28 17:16 UTC · 最终协调收据

最终窗口协调收据为 `multi_window/coordination_audit_12/receipt.json`，三窗口全部通过。cycle-19 整合审计 11/11 通过，脚本已固定检查 `coordination_audit_12`。此后不再修改 `decision_status_20261228.md`，以保持窗口哈希新鲜。

### 2026-12-28 17:20 UTC · 注册表语义复核

`dn_sca_tus models` 中历史 `validated` 标签经 `docs/current_model_architecture.md` 核对，明确表示软件和抽象层级的工程检查，不表示完整小脑生理、SCA 疾病或临床有效性。`test_registry.py` 与 `test_model_card_manifest_consistency.py` 共 5 项通过。当前 manifest 的四条件仍为 `engineering_only`，全局生物学边界未改变。

### 2026-12-28 17:22 UTC · 目标矩阵与 cycle-19 索引刷新

同步更新 `cycle_18/requirement_audit_01/REQUIREMENT_STATUS_zh.md` 和 `cycle_19/README.md`，使其指向 `coordination_audit_12`、11/11 整合审计以及近龄 SCA3 原文抽取。没有改变任何模型、参数、manifest 或科学证据等级。

### 2026-12-28 18:13 UTC · Docker 权威环境复算

**目的**：完成不依赖真实动物数据的环境可复现性检查，验证镜像能加载 NEST、NESTML、自定义模块、注册表和资产清单。

**失败与修复**：在复制 `model_registry.yaml` 后，首次 doctor 到达资产门但仅 84/86 通过。原因是容器内重新编译的 `cerebmodule.so` 和 `BUILD_INFO.json` 具有容器本地哈希，而源码 `ASSET_MANIFEST.json` 仍记录宿主预构建哈希。保留失败日志 `cycle_19/docker_audit_01/build_model_registry_fix.log`。Dockerfile 随后只在镜像内调用 `generate_asset_manifest()`，不改写源码树的全局 `SHA256SUMS` 或 `SOURCE_SNAPSHOT`。

**结果**：镜像 `dn-sca-tus:full-network-rebuild-20261228` 构建成功。独立容器 `doctor` 13/13 通过，资产 86/86 通过。第二次容器启动的独立 Python 检查报告 NEST 3.9.0 和 `dn-sca-tus-model` 1.0.0rc1。完整收据为 `cycle_19/docker_audit_01/receipt.json`。

**边界**：该轮没有启动网络仿真，没有接入真实样本，没有改变 manifest、runner、疾病 profile、TUS 核心或任何生物学状态。全局字段仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。Docker 环境只获得 Keep 作为工程复现工件，不能提升科学证据等级。

**下一步**：保留镜像 ID、容器资产清单哈希和两次失败记录。正式跨主机复现时固定远端 NEST tag 的 commit/archive 哈希，并重新核对镜像内资产清单。

### 2026-12-28 18:16 UTC · cycle-19 整合审计扩展

- 将 `audit_cycle19_integration.py` 扩展为可指定协调收据和输出目录，并纳入 Docker receipt 检查。
- 第一次运行保留为失败记录，原因是审计谓词把 Docker 收据的附加工程字段误当成边界不一致。修正为只比较四个全局边界字段后重新运行。
- `cycle_19/integration_audit_02/receipt.json` 当前为 **12/12 通过**，包含 `coordination_audit_13` 和 Docker 13/13 doctor 收据。失败收据 `receipt_failed_boundary_predicate.json` 保留。
- 本次只验证工程材料的一致性，没有启动网络仿真或提升生物学证据等级。

### 2026-12-28 18:31 UTC · 全库回归负向记录

在 Docker 修复后用 canonical Python 3.10.12 运行全库 `pytest -q`。结果为 **3164 passed, 98 failed, 14 errors**，耗时 789.50 秒。逐项解析失败文件，当前 full-network、synaptic、TUS、mechanism 和 integration 前缀均没有失败或错误。

失败主要来自独立工作树中未携带的历史 open-data 原始文件、旧证据包和 readiness 产物，另有历史资产权限为 0644 而测试合同要求 0444。完整日志与失败清单见 `cycle_19/full_regression_after_docker_01/`。该负向结果不能被改写成“全库通过”，也不应通过补拷贝缺失数据或放宽权限合同来掩盖。

cycle-19 目标回归、Docker 13/13 doctor 和 12/12 整合审计仍是当前项目工程门。全库失败不改变 SCA、TUS、行为或机制的科学边界。

### 2026-12-28 18:34 UTC · TUS 历史预注册漂移复核

全库回归暴露 `tests/unit/test_dn_tus_preregistration.py` 的一个真实工程警报。历史冻结文件 `research/dn_tus_preregistration_20260724/freeze_manifest.json` 仍能匹配全部资产，唯一不匹配是 `src/dn_sca_tus/stimulation/mechanistic_runtime.py`。冻结哈希为 `709d71fce5b2b9f09725b9aaac996830ab950bdaaf018b8d757a089490138135`，当前哈希为 `5d52ec23ab48bab6a79b4dae494a16ca969465705c7c0f90d7560527952f4ce2`。

该结果被单独封存为 `cycle_19/tus_preregistration_drift_01/receipt.json`。没有覆盖历史 freeze manifest，也没有把当前代码伪装成预注册版本。必须在未来正式分析前重新冻结当前版本，并重新做独立验证。该漂移是工程 provenance 失败，不支持或反驳 TUS 生物学机制，且不改变 `direct-LCN TUS = Revise/synthetic only`、`TUS 剂量/疗效 = Stop`。

### 2026-12-28 18:35 UTC · 协调与整合审计再次封存

窗口一决策记录在加入 TUS 预注册漂移后重新计算 coordinator-owned 哈希。`coordination_audit_14` 三窗口全部通过，manifest SHA-256 未变。`integration_audit_03` 重新纳入当前协调收据和 Docker 13/13 doctor，12 项工程门全部通过。此前 `coordination_audit_13` 和 `integration_audit_02` 继续保留为历史收据。

### 2026-12-28 18:36 UTC · 整合审计纳入 TUS 漂移门

`audit_cycle19_integration.py` 新增对 `tus_preregistration_drift_01/receipt.json` 的显式检查，要求历史冻结失败被保留且边界字段不越界。使用 `coordination_audit_14` 重跑后，`integration_audit_05/receipt.json` 共 **12/12** 通过。该通过表示审计材料正确记录了一个失败的预注册冻结，不表示 TUS 预注册通过。

### 2026-12-28 18:37 UTC · 最终边界与进程检查

递归检查 cycle-19 和 multi-window 的 3,608 个 JSON 收据，四个全局边界字段零越界。manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。Docker、协调审计和整合审计进程均已安全结束，没有后台网络仿真或前台科研进程残留。

### 2026-12-28 18:42 UTC · 当前 TUS 实现候选冻结

为修复历史 TUS 预注册漂移，主窗口在独立 cycle-20 目录生成 `dn-tus-engineering-current-20261228` 当前实现候选冻结。它重新计算了历史冻结中 9 个资产和源码的当前 SHA-256，验证器报告 9/9 匹配。新增单元测试 2 项通过。

历史 `dn-tus-real-bidirectional-20260724` freeze 未覆盖，当前冻结明确标为 engineering-only。该步骤解决版本追踪问题，不能打开压力、温升、细胞 transfer、感觉路径或 TUS 疗效证据门。

### 2026-12-28 18:43 UTC · cycle-20 冻结纳入整合审计

整合脚本新增当前 TUS 工程候选冻结检查。`coordination_audit_15` 三窗口通过，`integration_audit_05` 13 项工程门全部通过，包含历史 freeze 失败记录和当前 freeze 9/9 哈希匹配。该审计仍保持 engineering-only，不打开任何 TUS 生物学或疗效门。

### 2026-12-28 18:44 UTC · 当前冻结单元测试门

当前 TUS 候选冻结收据补充了 2 项单元测试的退出码、计数和日志哈希。`integration_audit_06` 在 `coordination_audit_15` 下 13 项工程门继续全部通过。

### 2026-12-28 18:49 UTC · SCA subtype intake 最小审计

主窗口继续处理 cycle-20 的未完成项。保留了两次既有失败尝试，随后使用全新目录 `cycle_20/subtype_intake_gate_01_run2/`，在 `PYTHONPATH=.:src` 和 canonical Python 3.10.12 下运行 `scripts/research/audit_subtype_intake.py`。

结果为 23 个故障注入全部拒绝，合成 fixture 通过，空模板仍为 `pending_metadata`。收据中的 `automatic_activation=false`、`disease_status=unparameterized_neutral` 和 `biological_validation=false` 均保持。拒绝项覆盖未验证 subtype、synthetic-to-animal 升级、未注册指标、单位错误、重复样本、训练/留出泄漏、错误来源摘要、错误核团和混合制备。

这项工作只证明资料准入和数据治理的工程合同。它没有引入真实样本、没有激活 SCA profile、没有修改 manifest、runner、疾病 profile 或 TUS 核心，也没有启动正式网络仿真。SCA profile 继续 `Stop pending subtype-matched data`。

### 2026-12-28 18:55 UTC · 三窗口延续审计

主窗口读取了三个窗口的只读延续审计。窗口一确认固定 scaffold 和 M0/M1/M2 仍仅为工程基线，Golgi 上游入度为 0，健康校准暂缓。窗口二确认 PC-loss、内在兴奋性、局部补偿、输入时间结构和细胞组成仍是竞争解释，静态分群读出不可支持确定性归因。窗口三确认四路线 signed-transfer 和 fail-closed 合同可复算，但多目标声场覆盖、压力/温升、耳蜗混杂和 direct/sensory/off-focus/sham 可辨识性仍未解决。

三窗口报告均保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0` 和 `biological_validation=false`。窗口一与窗口二的子代理曾把新增报告误写到原始仓库路径，主窗口已复制到独立重构工作树并删除误写文件。原始仓库当前没有这些新增报告，后续窗口只允许写独立工作树。

### 2026-12-28 18:56 UTC · cycle-20 整合门

新增 `scripts/research/audit_cycle20_integration.py`，只检查 cycle-20 subtype intake、当前 TUS 工程冻结、coordination audit 和 manifest 的一致性。`cycle_20/integration_audit_01/receipt.json` 为 **6/6 通过**。这项通过表示工程记录与边界字段一致，不表示 subtype、SCA 机制、TUS 细胞作用、剂量、疗效或行为得到验证。


### 2026-12-28 18:58 UTC · 协调哈希刷新后的独立复核

由于将三窗口延续审计写入主窗口决策记录，窗口一 coordinator-owned SHA-256 已刷新并保留旧清单 `sha256_before_coordination_audit_17_refresh.json`。`coordination_audit_17` 三窗口通过，随后 `cycle_20/integration_audit_02` 继续 6/6 通过。该复核只更新记录新鲜度和审计指针，没有改变模型或科学证据等级。


### 2026-12-28 18:59 UTC · 最终稳定封存

窗口一决策文件更新后的 `coordination_audit_18` 三窗口全部通过，`cycle_20/integration_audit_03` 6/6 工程门通过。该收据作为本轮最终稳定指针，未启动网络仿真，未接入真实动物数据，未提升任何科学证据等级。


### 2026-12-28 19:00 UTC · 最终收据指针复核

`coordination_audit_19` 与 `cycle_20/integration_audit_04` 在最终决策记录刷新后通过。它们只是对同一工程状态的独立复核，未改变模型、参数、数据或科学边界。


### 2026-12-28 19:03 UTC · cycle-20 目标单元回归

在最终协调收据之后，用 canonical Python 3.10.12 重跑 `test_cycle20_current_tus_freeze.py` 与 `test_canonical_python_wrapper.py`，结果为 5 passed。收据和日志保存在 `cycle_20/targeted_tests_01/`。该测试没有启动网络仿真，也没有改变全局边界。


### 2026-12-28 19:07–19:08 UTC · SCA 到 DN-TUS 状态桥接审计

运行 `audit_sca_dn_tus_state_bridge.py` 到 cycle-21 独立目录，并用第二个独立目录重算。主算与重算的 bridge gate 文件逐字节一致，SHA-256 均为 `e9d547e4b4fa33731b808b5372d7d78994e39fae2232a515bd12d116fac87d56`。

结果为 `blocked_incompatible_disease_and_dn_tus_scaffolds`。两个候选状态都仍使用旧的单一 `dn_inhibitory_gabaergic` 群体，缺少 `dn_inhibitory_local` 和 `dn_inhibitory_nucleo_olivary` 的独立参数和协议资产。13 个桥接门保持关闭，状态依赖的 TUS 机制矩阵和疗效测试均为 false。没有修改核心代码或启动网络仿真。


### 2026-12-28 19:10–19:12 UTC · 状态桥接 CLI 与基线 V2 交叉复核

同一 bridge gate 通过 `dn_sca_tus research audit-sca-tus-bridge` CLI 再执行一次，输出与主脚本逐字节一致。另对 `normal_v2.yaml`、`normal_v2_parameters.json` 和 `normal_v2_benchmarks.yaml` 做三类 DN contract 检查，DN_E、DN_I_local、DN_I_NO、关键连接参数和 benchmark population 均存在。结论是健康 V2 scaffold 可作工程基础，但旧疾病状态配置不能直接用于三类 DN-TUS 状态分析。

### 2026-12-28 19:20–19:23 UTC · cycle-21 readiness 资产缺口修复与独立回归

cycle-21 targeted regression 首次运行的失败记录已保留。缺口是独立工作树不存在 `results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json`，不是模型逻辑失败。原始仓库中已有同一冻结输出，主窗口只复制该文件的原始字节到独立工作树，没有复制仿真运行目录、没有重跑公开数据矩阵，也没有修改原始仓库。

资产来源、原始仓库 commit、源/目标 SHA-256、字节相等性和边界记录在 `cycle_21/readiness_asset_import_01/receipt.json`，独立字段核验在同目录 `verification.json`。源和目标 SHA-256 均为 `89bd9217eb632c09496f2fe6081f7701a8e33712470cebde802cf1f30c1beac3`。资产状态仍为 `blocked`，`formal_candidate_ready=false`，`direct_dn_optimization_allowed=false`，`state_dependent_tus_mechanism_matrix_allowed=false`，`sca_tus_efficacy_testing_allowed=false`。

修复后的 canonical targeted regression 为 **7 passed**，收据见 `cycle_21/targeted_regression_02/receipt.json`。`integration_audit_02` 通过 6 项状态桥接工程门，`coordination_audit_22` 三窗口通过。该修复只补齐历史工程登记资产，不提升 SCA、TUS、行为或机制证据等级，未启动网络仿真。

### 2026-12-28 19:23 UTC · coordinator-owned 哈希刷新与最终指针

由于 `decision_status_20261228.md` 更新，窗口一旧 SHA-256 清单保存为 `multi_window/window_01_baseline/sha256_before_coordination_audit_23_refresh.json`，刷新后 `coordination_audit_23` 三窗口通过。以该协调收据重跑的 `cycle_21/integration_audit_03` 通过，manifest SHA-256 未变。上述收据只确认文件和边界一致，不改变任何科学去留。

### 2026-12-28 19:26 UTC · readiness provenance 与边界扫描反例

窗口二的只读复核指出，导入的 readiness JSON 含源仓库绝对路径。主窗口对其 82 个唯一绝对引用进行了独立路径审计：源仓库 82/82 存在，映射到当前工作树有 8 个缺失、0 个哈希漂移。该结果记录在 `cycle_21/readiness_asset_import_01/reference_path_audit.json`。因此该 JSON 仍只能作为 frozen historical engineering receipt，不能被解释为当前工作树重新建立的 provenance，也不能把其中的 `simulation_matrix_complete=true` 解释为生物学验证。

一次递归比较所有历史嵌套字段的边界扫描报告 261 个假阳性，失败记录保留在 `cycle_21/boundary_scan_02/`。原因是把公开来源的 cohort `animal_count` 与历史 H/H_TUS 标签误当成当前运行边界。修正后的定向边界扫描 `cycle_21/boundary_scan_03/receipt.json` 仅检查 canonical manifest 和显式 audit sidecar，全部通过，且仍保持四个全局边界字段不变。

### 2026-12-28 19:27 UTC · 最终协调与整合指针

由于本轮决策记录再次更新，窗口一清单已保存旧版本并刷新。最新 `coordination_audit_24` 三窗口通过，`cycle_21/integration_audit_04` 通过。manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，全局边界未变。

### 2026-12-28 19:28–19:29 UTC · 派生 readiness 资产完整性补齐

路径审计定位的 8 个缺失项全部是 readiness 所引用的派生工程报告。它们已从原始仓库逐字节复制到独立工作树，登记在 `cycle_21/readiness_asset_import_01/derived_asset_import.json`。没有复制任何运行目录或原始动物数据。更新后的 82 个源引用审计为当前映射缺失 0、哈希漂移 0。

`targeted_regression_03` 再次为 **7 passed**。这些派生资产仍标记为 frozen historical engineering receipts，不能作为本工作树重新生成的生物数据或参数来源。所有准入门和全局边界保持关闭。

### 2026-12-28 19:30 UTC · 当前最终工程指针

派生资产导入后刷新窗口一清单并保留旧版本。最新 `coordination_audit_25` 三窗口通过，`cycle_21/integration_audit_05` 通过。manifest SHA-256 与所有科学边界保持不变。

### 2026-12-28 19:31 UTC · 最终边界扫描

`cycle_21/boundary_scan_04/receipt.json` 对 canonical manifest、coordination/integration 收据、readiness fail-closed 字段、82 个引用完整性和 targeted regression 结果进行定向核对，全部通过。唯一仍存在的后台进程是与本任务无关的长期 `find`，没有科研计算或审计进程残留。

### 2026-12-28 19:33 UTC · 文本边界扫描反例与修正

两次宽泛的 claim scan 将拒绝规则中的文字和健康条件标签误报为正向越界，失败记录分别保留在 `cycle_21/claim_boundary_scan_01/` 和 `claim_boundary_scan_02/`。限制到 canonical manifest 顶层字段及显式 boundary/global_boundary sidecar 后，`claim_boundary_scan_03/receipt.json` 全部通过。没有发现当前运行状态把疾病、TUS 或生物学验证写成已完成。

### 2026-12-28 19:39–19:41 UTC · neutral 三类 DN 合同与 TUS 最小辨识审计

窗口一和窗口二只读复核确认可以在不激活 SCA 的情况下建立 `normal_v2` 三类 DN 的中性工程合同。主窗口在 `cycle_21/neutral_three_class_scaffold_contract_01/` 生成 sidecar，锁定 normal_v2 配置、参数和两份 benchmark 的 SHA-256。DN_E、DN_I_local、DN_I_NO 计数为 225、37、112，28 个参数键完整，legacy `dn_inhibitory_gabaergic` 不进入该合同。两个疾病状态模板保持空扰动、禁止激活和禁止参数提升。合同验证通过。

该合同只是 schema/activation boundary，不能升级为健康生理验证，也不能桥接旧 SCA 状态。既有 normal_v2 smoke 的 physiology validation 仍为 not_evaluated。

窗口三完成 `minimum_cost_identifiability_audit_20261228`，软件路线和 fail-closed 门全部通过。该结果不识别 direct、sensory、off-focus 或 thermal 生物机制，也不提供压力、剂量、疗效或状态依赖 TUS 证据。窗口三哈希和新交接文件已更新。

### 2026-12-28 19:42 UTC · neutral 合同与窗口三审计整合

窗口三哈希刷新后，`coordination_audit_26` 三窗口全部通过，`cycle_21/integration_audit_06` 通过。补充整合收据 `cycle_21/integration_audit_06_addendum.json` 同时核对 neutral 三类 DN 合同、TUS 软件辨识审计、剂量门关闭和全局边界，全部通过。没有启动正式网络仿真。

### 2026-12-28 19:43 UTC · 最新协调封存

`coordination_audit_27` 三窗口通过，`cycle_21/integration_audit_07` 通过，补充收据 `integration_audit_07_addendum.json` 通过。中性三类 DN 合同与 TUS 软件辨识审计均保持工程级别，manifest 和全局边界未变。

### 2026-12-28 19:44 UTC · 最终边界扫描 05

`cycle_21/boundary_scan_05/receipt.json` 同时核对 canonical manifest、协调与整合收据、neutral 三类 DN 合同、窗口三 TUS 审计和所有显式边界字段，全部通过。没有遗留本任务相关进程，`git diff --check` 通过。

### 2026-12-28 19:45–19:46 UTC · 当前源码合成真值恢复

在当前工作树使用 canonical Python 3.10.12 运行合成真值恢复，第一次缺少 `PYTHONPATH`、第二次预创建输出目录的失败均已保留。第三次在全新目录成功，训练/留出动物身份分离、U=0.48、tau=55 ms 恢复、held-out RMSE<1e-8 nS 和 EPSC/IPSC 电荷闭合全部通过。

`truth_recovery_current_03` 与 `truth_recovery_current_02` 独立复算逐项一致，源哈希对应当前代码。该结果只支持合成时序、参数恢复和波形接口，不支持 SCA、TUS、压力、剂量、疗效或行为结论。

### 2026-12-28 19:47 UTC · 合成真值恢复整合封存

`coordination_audit_28` 三窗口通过，`cycle_21/integration_audit_08` 通过，`integration_audit_08_addendum.json` 核对当前源码合成真值恢复和独立重算，全部通过。该工程证据不打开任何 SCA、TUS 或行为验证门。

### 2026-12-28 19:48 UTC · 合成收据边界 sidecar 修正

合成真值主收据的脚本 schema 没有顶层 `disease_profile` 字段。主收据未被修改，新增 `truth_recovery_current_02/boundary_sidecar.json` 绑定 `SCA_unspecified` 和其源收据哈希。最终边界扫描在 sidecar 约束下通过，保留了原始脚本输出和其 schema 限制。

### 2026-12-28 19:49 UTC · 定向单元回归

normal_v2、SCA-DN-TUS bridge、truth recovery、TUS bidirectional 和 target coverage 相关单元测试共 **34 passed**。这只确认工程合同与 fail-closed 行为，未启动正式网络仿真或提升生物学证据等级。

### 2026-12-28 19:50 UTC · 本轮最终封存

`cycle_21/integration_audit_09`、`integration_audit_09_addendum.json` 和 `boundary_scan_07/receipt.json` 均通过。定向单元回归、当前源码 truth recovery、neutral 三类 DN 合同和窗口三 TUS 软件审计均保持工程级别。未发现本任务相关运行进程。

### 2026-12-28 20:05 UTC · cycle-22 三窗口延续审计与最小工程复核

主窗口读取三窗口延续交接，刷新窗口哈希后生成 `multi_window/coordination_audit_31/receipt.json`，三个窗口均通过，canonical manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

窗口一的 `intake_contract_audit_01/receipt.json` 确认 EPSC、IPSC、F-I、制备条件、训练 subjects 和动物级留出字段存在，但 DN_E、DN_I_local、DN_I_NO、PC、MF、local inhibitory identity 和 NO projection identity 均缺少受控字段，`contract_ready=false`。该结果支持建立隔离 intake sidecar，暂不修改 canonical template 或疾病 profile。

窗口二的 `engineering_replay_contract_01/receipt.json` 报告 271 passed、2 deselected。测试覆盖 EPSC/IPSC replay、共同时间轴、ClampQuality、事件时钟、动物级 split/holdout 和 synthetic truth recovery。两个被排除测试会调用 FullNetworkRunner 或四态 runtime，因此本轮没有网络时间步推进。

窗口三的 `minimum_cost_identifiability_static_recheck_20261228.json` 为 `all_checks=true`，复核 direct/sensory/off-focus/sham 路线、双向 signed transfer、fail-closed、fraction 一致性和声学标定阻断。`formal_tus_dose_gate_opened=false`，`state_dependent_tus_run_allowed=false`。

主窗口另外运行 `cycle_22/independent_engineering_recheck_01/`。动物级 split 合成反例、1280 项时序标量复算和 clamp 阈值/单位故障注入均通过。这些结果只证明工程接口和失败隔离，不是动物数据、SCA 参数、TUS 剂量或疗效证据。

coordination_audit_29 和 30 因延续交接哈希尚未刷新而失败，失败收据保留。第一次 intake 审计还保留了错误根路径和错误 manifest 标签映射的失败记录。修正后 `coordination_audit_31` 和 `cycle_22/integration_audit_01` 通过。

本轮没有修改 manifest、runner、疾病 profile 或 TUS 核心，没有启动正式网络仿真。全局边界继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

### 2026-12-28 20:08 UTC · cycle-22 最终协调指针

`coordination_audit_33` 已在更新 decision status 后重新通过，三个窗口均通过。以该收据重跑的 `cycle_22/integration_audit_02` 通过，之前 `integration_audit_01` 的 31 指针保留为历史收据。manifest SHA-256 和全局边界未变。本轮没有增加任何生物学证据，下一步仍限于隔离 intake sidecar、真实亚型资料准入和 TUS 标定前的工程审查。

### 2026-12-28 20:11 UTC · intake sidecar 隔离合同

窗口一发现的身份字段缺口已用 `cycle_22/intake_sidecar_contract_01/` 建立隔离 sidecar。合同要求显式细胞身份、投射目标、身份方法、来源摘要、EPSC/IPSC 组件和动物级 split，拒绝同一动物跨训练/留出及任何 pathway/intrinsic/TUS 数值覆盖。验证 fixture 通过，故障注入全部拒绝。该 sidecar 未接入 canonical runner 或 disease profile。`cycle_22/integration_audit_04` 已核对 sidecar、依据文档和全局边界并通过。

### 2026-12-28 20:14 UTC · cycle-22 边界扫描封存

`cycle_22/boundary_scan_01/receipt.json` 的定向边界扫描通过，确认 manifest、三个窗口、intake sidecar、TUS 剂量关闭状态和无本任务进程。首次扫描因把自身 wrapper 和无关 `.pytest_cache` 路径误判为任务进程，失败记录已保留，修正谓词后通过。`cycle_22/integration_audit_06` 纳入该边界扫描并通过。

### 2026-12-28 20:16 UTC · 当前源码定向单元回归

在不改变核心代码的情况下重跑 normal_v2、SCA-DN-TUS bridge、truth recovery、TUS bidirectional 和 target coverage 单元测试，结果 **34 passed**。收据见 `cycle_22/targeted_unit_regression_02/receipt.json`。该回归只确认工程合同，不增加生物学证据。`cycle_22/integration_audit_08` 已纳入该收据。

### 2026-12-28 20:26 UTC · sidecar 资料适配器独立复算

将 intake sidecar 扩展为可执行的 metadata-only adapter。修正前的合成运行错误地接受了 `PC` 位于 `Lat` 的记录，失败说明保留在 `intake_sidecar_adapter_01/FAILED_ATTEMPT.md`。修正后要求 DN 类位于 `Lat`、PC 位于 `cerebellar_cortex`、MF 位于 `mossy_fiber_input`。正例被接受为 metadata-only，缺失投射和身份-核团不一致的两类反例均被拒绝。没有写入参数，没有调用 runner。`cycle_22/integration_audit_10` 已通过。

### 2026-12-28 20:29 UTC · 非合成资料准入门

适配器新增非合成证据保护门。`public-neighbor` 或 `animal` 在没有显式 `--allow-non-synthetic-review` 时被拒绝，显式审查标志只允许 metadata-only 收据，仍禁止参数提升和模型运行。该门用于防止公开邻近资料或未来动物资料未经主窗口审查进入当前 `real_samples=0` 状态。正例、缺失投射、身份-核团不一致和非合成未审查四类情况均已复算。

### 2026-12-28 20:31 UTC · 参数状态独立复核

当前源码重新生成参数状态报告并独立复核。PC 有效抑制因子 0.80、Lat_E intrinsic bias 0.90、局部反馈 1.10、PC 短时程候选 U=0.5/τ=50 ms 及 TUS signed-current 行均只保留为工程候选或 synthetic probe。8 项一致性检查全部通过，未获得参数识别或生物学验证。`cycle_22/integration_audit_13` 将该复核纳入整合。

### 2026-12-28 20:33 UTC · 实测超声资料 provenance 复核

重新读取用户提供的超声资料登记收据。当前可保留中心频率 0.48 MHz、名义频率 0.5 MHz、XY/XZ 输出范围和颅骨片比值作为工程先验。direct route 的压力、PRF、占空比仍为 null，cell transfer 仍 pending，未运行网络。`cycle_22/acoustic_provenance_reaudit_01/receipt.json` 已纳入下一次整合。

### 2026-12-28 20:43 UTC · intake sidecar adapter fail-closed 修补与独立复算

继续审查资料接入 adapter 的最小反例时，发现三个未被原 adapter 拒绝的工程状态：空 `identity_method`、EPSC/IPSC 行空的 `postsynaptic_cell_class`、不同 unit 复用同一 `sample_id`。重复 animal/unit、动物跨 split 和缺失突触传入身份原本已正确拒绝。保留原 adapter 收据和该负结果，不覆盖历史版本。

仅在隔离的 `cycle_22/intake_sidecar_adapter_01/validate_sidecar.py` 中修补。新增显式身份字段和突触记录细胞身份的 fail-closed 检查，新增提交内 `sample_id` 唯一性检查。非突触记录仍允许显式的 not-applicable 突触字段，不把文件名或 EPSC/IPSC 标签当作来源身份。同步扩展 sidecar contract 和静态验证脚本，未修改 canonical manifest、runner、疾病 profile、TUS 核心或原始数据。

`cycle_22/intake_sidecar_adapter_reaudit_01/receipt.json` 记录 1 个合法 fixture、8 个故障注入和两个独立进程的逐字节一致复算，全部通过。补丁审查见 `intake_sidecar_adapter_01/PATCH_REVIEW.md`，其中登记修改理由、来源依据、前后行为、回滚方案、新风险和证据等级影响。结果仍是 `engineering_contract_only`，全局边界继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

随后运行 `coordination_audit_42` 与 `integration_audit_15`，三个窗口均通过，整合门扩展为 20 项并通过。该工作只提升资料准入的工程隔离性，不增加真实样本、SCA 参数、TUS transfer、剂量、疗效或行为证据。

### 2026-12-28 20:44 UTC · 重新协调后的封存指针

由于更新了 coordinator-owned 决策记录，按流程刷新窗口一哈希并重跑协调。`multi_window/coordination_audit_43/receipt.json` 三窗口全部通过，`cycle_22/integration_audit_16/receipt.json` 的 20 项工程门全部通过。manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，未启动正式网络仿真。

### 2026-12-28 20:45 UTC · 收据计数更正

复核 `integration_audit_17/receipt.json` 后确认该收据包含 20 个检查项，19/19 均为 `true`。此前将整合门数量写成 20 项是记录性笔误，已在本日志和主审查记录中更正。该更正不改变任何收据内容、manifest 哈希或科学边界。

最新封存指针为 `multi_window/coordination_audit_44/receipt.json` 与 `cycle_22/integration_audit_17/receipt.json`。两者均通过，后者为 19/19，manifest SHA-256 未变。

### 2026-12-28 20:49 UTC · 真实采集需求覆盖审查

将 `calibration_contract.py` 的 PC-evoked IPSC、局部 IPSC、F-I、输入电阻和 rebound 需求与 sidecar 字段逐项对照。`rebound` 原先不在 sidecar 枚举中，已加入隔离合同并要求来源材料保留超极化阶跃、恢复窗口和尖峰计数规则。adapter 合法 fixture 与合同静态验证均通过。

仍未解决的采集接口缺口已登记在 `cycle_22/acquisition_requirements_gap_audit_01/receipt.json`：PC 短时程训练/恢复协议和 cell-attached 记录模式没有一等字段，IO-AHP/IO 身份应建立单独的 IO intake contract。TUS 压力、温升、PRF/duty 和细胞 transfer 继续由声学合同管理。该审查是静态工程覆盖，不是生理验证。

最新封存指针为 `multi_window/coordination_audit_45/receipt.json` 与 `cycle_22/integration_audit_18/receipt.json`。三窗口通过，整合门 21/21 通过，manifest SHA-256 未变。

### 2026-12-28 20:53 UTC · sidecar provenance 哈希刷新

`rebound` 合同扩展后，原 sidecar `sha256.json` 已保留为 `sha256_before_rebound_patch.json`，新清单和 hash-refresh receipt 已生成。adapter re-audit 目录也新增独立哈希清单。哈希项逐项核对，不修改 canonical manifest、runner、疾病 profile 或 TUS 核心。

最新封存指针为 `multi_window/coordination_audit_46/receipt.json` 与 `cycle_22/integration_audit_19/receipt.json`。三窗口通过，整合门 23/23 通过，sidecar 合同与 re-audit 哈希项一致，manifest SHA-256 未变。

最终封存指针为 `multi_window/coordination_audit_47/receipt.json` 与 `cycle_22/integration_audit_20/receipt.json`。三窗口通过，整合门 23/23 通过，decision status 哈希已刷新，manifest SHA-256 未变。

### 2026-12-28 20:59 UTC · protocol metadata contract

为关闭 PC 短时程训练/恢复、cell-attached 自发放电和 IO-AHP 的资料表达缺口，新增隔离 `cycle_22/protocol_metadata_contract_01`。合同要求协议对应的记录模式、测量类型、刺激参数和分析窗口，拒绝缺失协议元数据、错误细胞身份、错误记录模式和模型覆盖字段。

四个合法协议和四个故障注入在两个独立进程中逐字节一致，边界仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。该合同只完善未来资料接入，不激活 IO 或 SCA 参数，不启动网络仿真。

最新封存指针为 `multi_window/coordination_audit_48/receipt.json` 与 `cycle_22/integration_audit_21/receipt.json`。三窗口通过，整合门 25/25 通过，protocol metadata contract 哈希一致，manifest SHA-256 未变。

### 2026-12-28 21:02 UTC · 当前目标完成矩阵

新增 `cycle_22/current_goal_completion_matrix_01`，逐项核对固定图、时序数值、机制交换、EPSC/IPSC replay、亚型资料、TUS 四路线、动物级留出、行为接口和可复现收据。九项工程要求有对应收据，生物学完成项明确为未完成。该矩阵防止把工程通过写成 SCA 机制、TUS 疗效或行为改善。

最新封存指针为 `multi_window/coordination_audit_49/receipt.json` 与 `cycle_22/integration_audit_22/receipt.json`。三窗口通过，整合门 27/27 通过，目标矩阵显示工程要求 9 项有证据，生物学完成仍为 false。

### 2026-12-28 21:03 UTC · 目标矩阵状态字段修正

目标完成矩阵补充 `audit_passed=true` 和明确状态字符串，避免把 `biological_completion=false` 误读为矩阵失败。矩阵仍明确九项工程要求有证据，生物学完成未达到。`integration_audit_23` 27/27 通过。

### 2026-12-28 21:07 UTC · protocol validator fail-closed 复审

protocol metadata validator 的反例复核发现 IO 身份与核团不一致以及未审查 public-neighbor/animal 标签仍可进入。已修补为身份-核团一致性检查，并要求非 synthetic 资料显式协调审查。初次测试缩进错误和 PC fixture 核团错误均保留在 `FAILED_ATTEMPT_validator_reaudit_20261228.log`。

最终 11 个正负例在两个独立进程中逐字节一致，未修改 manifest、runner、疾病 profile 或 TUS 核心。

最新封存指针为 `multi_window/coordination_audit_50/receipt.json` 与 `cycle_22/integration_audit_24/receipt.json`。三窗口通过，整合门 29/29 通过，protocol validator 的失败记录和 patch review 已纳入。

### 2026-12-28 21:10 UTC · protocol 数值形状门

协议合同进一步增加最小数值结构检查。PC 频率和恢复间隔必须为正，反跳阶跃必须为负，IO-AHP 去极化阶跃必须为正，分析窗口必须有限且递增。14 个正负例在两个独立进程中逐字节一致，失败记录和 patch review 已更新。

### 2026-12-28 21:12 UTC · protocol hash failure and repair

`integration_audit_25` 正确暴露了 protocol contract 哈希清单陈旧，`protocol_metadata_hashes=false`。失败收据保留，未放宽哈希门。刷新 protocol 目录清单后，`integration_audit_26` 30/30 通过。

最新封存指针为 `multi_window/coordination_audit_52/receipt.json` 与 `cycle_22/integration_audit_27/receipt.json`。三窗口通过，整合门 30/30 通过，陈旧哈希失败仍保留。

### 2026-12-28 21:14 UTC · 当前源码架构与模型层级再审计

独立重跑 `audit_network_architecture.py` 和 `audit_model_hierarchy.py`。固定图仍为 22 个群体、50 条路径和 70,876 条动态边，manifest 与模型 manifest 一致。`Golgi_L` 仍无入度且不能从 Ia/Skin 输入可达，未自动补边。M0/M1/M2 四条件合成重放、确定性和无观测靶值时不选模型均通过。

结果属于当前源码的工程审计，不是健康生理、SCA 机制或 TUS 验证。

### 2026-12-28 21:15 UTC · 架构整合读取层级失败

`integration_audit_28` 的架构门失败，原因是整合脚本错误地从 architecture receipt 顶层读取群体/路径计数，而计数实际位于 `architecture_audit.json`。架构审计本身没有失败。该检查器错误已保留，未放宽门。

`integration_audit_29` 修正读取层级后通过 32/32。架构正文与 receipt 现在分别核对，未修改核心模型。

最新封存指针为 `multi_window/coordination_audit_54/receipt.json` 与 `cycle_22/integration_audit_30/receipt.json`。三窗口通过，整合门 32/32 通过，架构读取失败已保留并修复。

## 2026-12-28 21:38 UTC · cycle-23 三窗口最高风险整合

### 执行

- 读取窗口一、窗口二和窗口三的延续审查结果，没有启动正式网络仿真。
- 窗口一新增 `projection_identity_audit_01/receipt.json`，确认当前没有合格的样本级细胞身份/投射身份 sidecar。工程 pathway 名称不能当作真实身份。
- 窗口二新增 `competition_decision_audit_20261228/receipt.json`，固定 18 行、6 候选、3 seeds 的分群读出。PC-loss 与局部补偿在预注册静态读出下不可辨识，low-rate competitor 不需要 PC-loss 也可产生低率和不规则性。
- 窗口三新增 `highest_risk_boundary_audit_20261228.json`，识别 8 个 TUS 边界风险，包括未标定的压力/gain 上限、sensory MF_L 零电流 fixture、IO 路线合成符号冲突、代表性 field target 与多 signed rows 不一致、声场与手工 signed current 分离、软件 sham 物理等价缺失和 biphasic 响应缺失。
- `coordination_audit_56` 三窗口通过，`cycle_23/integration_audit_01/receipt.json` 18/18 整合门通过。

### 路径错误与纠偏

窗口二代理曾在原始仓库路径写入两份审查文件。主窗口已将本轮文件逐字节迁移到独立重构工作树，更新 `FAILED_ATTEMPT_original_repo_write_20261228.md`，清理原始仓库本轮误写，并补齐三个历史复核输入到独立工作树。路径迁移和字节哈希见 `cycle_23/coordinator_hash_refresh_02/`、`coordinator_hash_refresh_03/`。原始仓库跟踪文件、核心代码、manifest、原始数据和历史结果未修改。

### 当前边界

```text
SCA_unspecified
real_samples=0
animal_count=0
biological_validation=false
```

所有新结果均为工程或合成审查。没有疾病参数提升，没有 TUS 剂量或疗效门开放，没有行为闭环验证。

### 去留更新

- 固定 reduced scaffold：Keep as engineering base。
- DN-focused M0/M1/M2：Keep，`selected_model=None`。
- 样本级身份和投射接口：Revise，`contract_ready=false`。
- Golgi cortex-integrated：Revise，blocked_missing_connection_parameters。
- PC→DN 抑制损失：Revise，hypothesis only，当前读出不可辨识。
- `SCA_unspecified` profile：Stop，等待亚型匹配、身份解析、突触电生理和动物级留出。
- TUS route contracts：Keep，最高风险边界需 Revise。
- TUS calibration/route identifiability：Revise，不能用任意上限或符号补丁伪装校准。
- TUS dose/direct-cell/efficacy：Stop。
- behavior：Rebuild。

### 下一步

只继续低成本的审计、资料合同和失败隔离。不得激活 SCA profile、修改 canonical TUS transfer、选择剂量或把 synthetic route 读出写成治疗方向。恢复条件仍是同龄同制备真实外侧核身份与突触数据、PC/MF 共同时钟、脑内声压/温升/个体场配准、细胞 transfer 和动物级独立留出。

## 2026-12-28 21:40 UTC · cycle-23 canonical pointer refresh

`competition_decision_audit_20261228/receipt.json` 的 7 个输入已全部迁移到独立工作树并逐项复核，旧原始仓库路径不再作为当前 receipt 输入。`coordination_audit_57` 三窗口通过，`cycle_23/integration_audit_01/receipt.json` 20/20 检查通过。此次只更新 provenance 和 coordinator-owned 哈希，不修改 canonical manifest、runner、疾病 profile、TUS 核心或原始数据。全局边界不变。

## 2026-12-28 21:42 UTC · cycle-23 final coordination pointer

最终本轮协调指针将采用 `coordination_audit_59/receipt.json` 与 `cycle_23/integration_audit_01/receipt.json`。所有窗口文件、输入哈希和边界字段已核对，仍无正式网络仿真和真实动物数据。该条目仅封存工程审查状态。

## 2026-12-28 21:44 UTC · TUS route fixture guard

在不导入 `FullNetworkRunner` 的隔离目录运行两次 TUS route fixture guard。两次语义结果逐字一致，所有工程检查通过，同时明确保留 sensory `MF_L` target/PRF 零电流不一致。guard 只允许 fail-closed，不修改 route contract，不估计压力、gain、细胞 transfer 或疗效。`cycle_23/integration_audit_02/receipt.json` 已封存，生物学 promotion、剂量选择和网络仿真仍关闭。

## 2026-12-28 21:48 UTC · cycle-23 完成矩阵更新

新增 `current_goal_completion_matrix_02`，把 cycle-23 身份审查、SCA 不可辨识性和 TUS fixture guard 纳入十项要求矩阵。工程要求仍有 9 项通过，生物学完成为 false。`integration_audit_03` 通过，未改变任何模型核心或全局边界。

## 2026-12-28 21:56 UTC · cycle-23 结构化边界扫描

新增 `claim_boundary_scan_01`，扫描 cycle-23 的 16 个 JSON 收据，只检查结构化边界字段和禁止开启字段，0 个越界。`integration_audit_04` 通过。该扫描不解释报告文本，也不提升生物学证据。

## 2026-12-28 21:59 UTC · cycle-24 最终交付要求审计

对原始任务列出的 22 项最终交付逐项核对当前文件和收据。结果为 8 项工程完成、9 项工程/合成级、5 项因真实生物证据缺失而暂缓，22 项证据路径均存在。该审计没有把任何暂缓项提升为完成，`integration_audit_01` 通过。

## 2026-12-28 22:07 UTC · cycle-25 独立协调与复现入口审查

### 执行

- 重新读取三窗口交接、`coordination_status.md`、manifest 和运行进程。
- 运行 `coordination_audit_62`。三个窗口的文件、交接边界和哈希均通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。
- 独立运行固定图架构审计。22 个群体、50 条路径和 70,876 条动态边与两份 manifest 一致。`Golgi_L` 入度仍为 0，不能从 `Ia/Skin` 可达，未自动补边。
- 独立运行 TUS 目标覆盖审计。当前仍是每条路线一个代表性 target 的工程控制，不能声称多细胞群体声场覆盖。
- canonical wrapper 回归 4 项通过。TUS 路线、双向 transfer、模型卡和通路语义定向回归 23 项通过。

### 发现与修复

首次直接通过 `scripts/run_canonical_python.sh` 调用架构审计时因 `PYTHONPATH` 只有 `src/` 而失败，失败记录见 `cycle_25/FAILED_ATTEMPT_wrapper_src_only_01.md`。将 wrapper 改为同时暴露 `src/` 和仓库根目录，并增加直接调用审计脚本的测试。该修复只改善工程复现入口，具备明确回滚方式，没有修改模型、manifest、runner、疾病 profile、TUS 核心或原始数据。

### 边界和去留

```text
SCA_unspecified
real_samples=0
animal_count=0
biological_validation=false
```

本轮没有启动网络仿真，没有打开 TUS 剂量或状态依赖门。固定 reduced scaffold 继续 Keep as engineering base。Golgi cortex-integrated 继续 Revise/blocked。`SCA_unspecified` profile 继续 Stop。PC→DN 抑制损失继续 Revise/hypothesis only。TUS route contracts 继续 Keep，声学标定与路线可辨识性继续 Revise，剂量、direct-cell 归因和疗效继续 Stop。行为闭环继续 Rebuild。

整合收据见 `cycle_25/integration_audit_01/receipt.json`，独立材料清单见 `cycle_25/sha256.json`。

### 协调哈希刷新

主窗口更新了 coordinator-owned 的窗口一 `sha256.json`，只反映本轮 decision status 追加内容。`coordination_audit_63` 暴露的陈旧哈希失败已保留，刷新后 `coordination_audit_64` 三窗口全部通过。该过程没有改变窗口正文、manifest 或模型核心。

本段中首次运行的 `coordination_audit_62` 是起始复核，最终封存指针以最终哈希刷新后的 `coordination_audit_65/receipt.json` 为准。`coordination_audit_63` 的陈旧哈希失败已保留。

wrapper 测试随后改用 pytest `tmp_path`，避免固定 `/tmp` 输出。独立回归仍为 4 passed，审计收据已登记第二次回归日志。

最终组合回归再次覆盖 wrapper、TUS route target、双向 transfer、模型卡和通路语义，共 27 项通过。该回归仍属于工程层，未启动 FullNetworkRunner 网络仿真。

cycle-25 结构化边界扫描覆盖最终协调收据和本轮新增 JSON 共 6 个文件，0 个越界。扫描只检查元数据字段，不解释报告文本，不提高生物学证据等级。

## 2026-12-28 22:20 UTC · cycle-26 TUS 多目标覆盖账本修补

### 问题

窗口三最高风险审查指出，多个 signed transfer 行与单一 field target 在当前接口中容易被误读为同一多群体声场。旧实现的 signed current 注入本身逐群体记账，但 acoustic exposure 只调度 `request.targets[0]`，收据没有明确列出未被声场覆盖的目标。

### 修补

在 `run_bidirectional_route_control` 的活动收据中加入 `tus_field_coverage`，显式记录声场代表性 target、signed transfer targets、未被声场覆盖的目标，并固定 `multi_population_field_implemented=false`。没有改变压力、增益、PRF、占空比、网络参数或 manifest。

### 验证

两个独立进程分别运行 `test_full_network_route_controls.py` 和 `test_tus_bidirectional.py`，均为 31 passed。修补收据、输入哈希、回滚方案和新增风险见 `cycle_26/tus_field_coverage_patch_01/receipt.json`。

### 边界

该修补只改善工程 provenance，不能证明多群体声场、细胞 transfer、治疗剂量或疗效。全局状态仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

`coordination_audit_66` 三窗口通过，`cycle_26/integration_audit_01/receipt.json` 通过。该整合只记录 TUS 工程账本修补，未打开声学标定、剂量或疗效门。

cycle-26 最终 provenance 指针为 `multi_window/coordination_audit_67/receipt.json`。此前 `coordination_audit_66` 的通过结果保留，67 只反映 decision status 的最终哈希新鲜度。

cycle-26 交付矩阵继承 cycle-24 的 22 项分类，并纳入 TUS field-coverage patch。工程完成 8 项、工程/合成级 9 项、真实证据阻断 5 项保持不变，`biological_completion=false`。

cycle-26 最终哈希刷新后的协调指针为 `multi_window/coordination_audit_68/receipt.json`，三个窗口均通过。

### 三窗口 cycle-26 交叉复核

窗口一、窗口二和窗口三均完成只读交叉复核。三份收据均通过，确认 manifest、固定图、身份/投射边界、SCA 全局字段和 TUS coverage ledger 一致。窗口一发现的辅助 handoff 哈希 warning 已修复，实际 handoff 与 `files` 和 `handoff_files` 两个视图现在一致。没有启动仿真，没有修改 manifest、疾病 profile 或 TUS 数值参数。

cycle-26 三窗口交叉复核后的最终协调指针为 `multi_window/coordination_audit_70/receipt.json`，三个窗口均通过。

cycle-26 最终结构化边界扫描覆盖 5 个本轮 JSON 收据，0 个越界。三个窗口交叉复核均通过，SCA profile、TUS dose gate 和 biological_validation 字段保持关闭。

## 2026-12-28 22:37 UTC · cycle-26 最终协调指针复核

主窗口重新读取三窗口规范说明、三个规范交接、当前 manifest 和运行进程。`multi_window/coordination_audit_71/receipt.json`、`cycle_26/integration_audit_01/receipt.json` 与 `cycle_26/boundary_scan_02/receipt.json` 均通过。当前 manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

本次没有重跑网络仿真或重复窗口计算。没有发现本工作树中的前台科研进程。三窗口的交接、输入哈希、证据等级、失败记录和未决分歧保持可追溯。全局状态继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

由于本次追加会改变主窗口记录文件，窗口一的 coordinator-owned SHA-256 清单将在记录更新后刷新，并以新的协调审计收据作为最终 provenance 指针。该刷新不改变模型参数、manifest、疾病 profile、TUS 数值或科学去留。

## 2026-12-28 22:38 UTC · final provenance receipt

窗口一 SHA-256 清单已在四份协调记录更新后刷新，随后使用 canonical Python 3.10 入口重新运行只读协调审计。最终指针为 `multi_window/coordination_audit_72/receipt.json`，三个窗口均 `passed=true`。`cycle_26/integration_audit_01/receipt.json` 与 `cycle_26/boundary_scan_02/receipt.json` 仍通过，manifest SHA-256 未变。该过程只更新 provenance，不改变任何模型或科学证据等级。

## 2026-12-28 22:42 UTC · cycle-27 十项优先级接口复核

对当前实现重新执行了突触重放、突触时序、合成真值留出、TUS route/bidirectional、机制交换和读出接口测试，共 `227 passed`。证据清单见 `cycle_27/priority10_reaudit_01/receipt.json`，manifest SHA-256 未变。

该复核确认接口和工程回归仍可运行，但没有新增真实数据约束。`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。没有激活疾病 profile、没有打开 TUS 剂量/疗效门，也没有建立行为因果闭环。

### cycle-27 最终协调指针

追加 cycle-27 记录后刷新窗口一 provenance 清单，`multi_window/coordination_audit_73/receipt.json` 通过，三个窗口均通过，manifest SHA-256 未变。

## 2026-12-28 22:46 UTC · cycle-27 独立 verifier 复核与失败纠偏

对既有竞争机制、TUS target coverage、参数状态和共同 EPSC/IPSC 时间轴收据进行独立复核。第一次输入选择错误和一次 duration 不匹配均已保留在 `cycle_27/independent_verifier_recheck_01/FAILED_ATTEMPT_verifier_input_mismatch_01.md`。使用各 verifier 声明的正确 receipt、目录和 `1000.0 ms` sentinel duration 后，所有 corrected checks 通过。

聚合收据见 `cycle_27/independent_verifier_recheck_01/receipt.json`。这次复核只验证既有工程收据、算术和 provenance，未修改模型、manifest 或任何科学证据等级。

### cycle-27 verifier recheck final pointer

窗口一哈希刷新后的最终协调收据为 `multi_window/coordination_audit_74/receipt.json`，三个窗口均通过。失败记录保留，corrected verifier 收据未被写成生物学验证。

## 2026-12-28 22:48 UTC · cycle-27 工程整合审计

整合三窗口协调、十项优先级 227 项回归、corrected independent verifier 和结构化边界扫描。`cycle_27/integration_audit_01/receipt.json` 通过。manifest 未变，正式网络仿真、TUS 剂量门和行为因果闭环均保持关闭。

### cycle-27 integration final pointer

四份协调记录更新后，窗口一哈希刷新，`multi_window/coordination_audit_75/receipt.json` 通过。该收据为当前三窗口最终 provenance 指针。

### cycle-27 证据索引

cycle-27 新增 22 个非缓存证据文件已登记于 `cycle_27/sha256.json`，索引自身 SHA-256 为 `c967f018cc53b6f56d0e9c3c280e369046049c2a84156a7adf80739f0a691277`。

### cycle-27 十项优先级状态矩阵

新增 `cycle_27/priority10_status.md`，逐项区分工程通过、合成级证据和真实数据阻断。矩阵不改变既有 Keep/Revise/Stop/Rebuild 决定。

## 2026-12-28 22:54 UTC · cycle-27 固定图架构复核

重新运行静态架构审计，确认 22 个群体、50 条通路、70,876 条生成边和两份 manifest 对象一致。`Golgi_L` 入度为 0，从 `Ia/Skin` 的输入可达性缺失 `Golgi_L`。预期回路中的 `MF_L→Golgi_L` 和 `Granule_L→Golgi_L` 均未声明。

该结果没有启动网络仿真，也没有自动补边。架构整合收据见 `cycle_27/integration_audit_02/receipt.json`。Golgi cortex-integrated 继续 `Revise/blocked_missing_connection_parameters`。

### cycle-27 架构整合最终指针

窗口一哈希刷新后，`multi_window/coordination_audit_76/receipt.json` 通过，三个窗口均通过。Golgi 上游缺口和不自动补边决定已封存。

## 2026-12-28 22:57 UTC · cycle-27 M0/M1/M2 时间步复核

以 0.1、0.05 和 0.025 ms 三个时间步重新运行 M0/M1/M2 合成稳定性审计，所有预声明数值门通过。该结果只支持数值稳定性，`selected_model=None` 保持不变，不能用于生物学模型选择。

整合收据见 `cycle_27/integration_audit_03/receipt.json`。

### cycle-27 时间步审计最终指针

窗口一哈希刷新后的当前协调收据为 `multi_window/coordination_audit_77/receipt.json`，三个窗口均通过。

## 2026-12-28 23:00 UTC · cycle-27 模型层级选择门复核

补做 authoritative model-hierarchy receipt 核对，确认 `selected_model=null`，`selection_status=descriptive_only_without_observed_targets`。时间步稳定性通过没有改变模型选择状态，真实观测靶值仍是必要条件。整合收据见 `cycle_27/integration_audit_05/receipt.json`。

### cycle-27 模型选择门最终指针

窗口一哈希刷新后的当前协调收据为 `multi_window/coordination_audit_78/receipt.json`，三个窗口均通过。

## 2026-12-28 23:03 UTC · fresh model hierarchy receipt 纠偏

重新生成当前源码的 M0/M1/M2 hierarchy receipt。第一次整合误读了 receipt schema，读取不存在的顶层 `passed` 字段，失败收据和原因已保留。改用 `gates` 全部为 true 的判据后，fresh hierarchy、时间步和架构整合通过。

`selected_model=null` 和 `descriptive_only_without_observed_targets` 由当前 fresh receipt 直接支持，未修改模型或 manifest。

### cycle-27 fresh hierarchy final pointer

窗口一哈希刷新后的当前协调收据为 `multi_window/coordination_audit_79/receipt.json`，三个窗口均通过。

### cycle-27 最小真实数据恢复门

新增 `cycle_27/minimum_data_gate.md`，把身份、外侧核生理、EPSC/IPSC 共同时间轴、TUS 声学/transfer 标定和动物级独立留出写成恢复前置条件。该文档不代表数据已经获得。

### cycle-27 阶段记录

新增 `cycle_27/final_cycle_report.md`，汇总本轮现行工程结果、失败记录、未决分歧和真实数据恢复门。它不提交最终科学结论。

## 2026-12-28 23:14 UTC · cycle-27 合成真值与动物级分割复核

重新运行合成真值恢复审计，训练/留出动物身份分离、参数恢复和共同 EPSC/IPSC 波形电荷闭合均通过。收据为 `cycle_27/synthetic_truth_recovery_02/receipt.json`，整合收据为 `cycle_27/integration_audit_07/receipt.json`。

该结果确认动物级留出协议在合成真值上可运行，不增加真实样本，不解除 SCA、TUS 或行为验证门。

### cycle-27 合成真值最终指针

窗口一哈希刷新后的当前协调收据为 `multi_window/coordination_audit_80/receipt.json`，三个窗口均通过。

## 2026-12-28 23:17 UTC · cycle-27 行为协议复核与 open-loop 纠偏

行为、身体接口、动物级留出和读出协议共 236 项测试通过。第一次整合错误地把尚未实现的行为因果闭环作为必须为 true 的条件，失败记录已保留。纠偏后收据明确 `protocol_tests_passed=true`、`causal_loop_closed=false`、`causal_loop_open=true`。

该结果加强行为工程接口证据，同时保留行为闭环为 `Rebuild`。

### cycle-27 行为协议最终指针

窗口一哈希刷新后的当前协调收据为 `multi_window/coordination_audit_81/receipt.json`，三个窗口均通过。

## 2026-12-28 23:19 UTC · cycle-27 SCA 亚型入口 fail-closed 复核

重新运行亚型资料入口审计，23 个故障注入全部被拒绝。空模板保持 `pending_metadata`，synthetic 资料保持 `synthetic_interface_only`，自动激活和 `biological_validation` 均为 false。收据见 `cycle_27/subtype_intake_audit_01/receipt.json` 和 `cycle_27/integration_audit_10/receipt.json`。

### cycle-27 SCA 亚型入口最终指针

窗口一哈希刷新后的当前协调收据为 `multi_window/coordination_audit_82/receipt.json`，三个窗口均通过。

## 2026-12-28 23:25 UTC · cycle-27 calibration/TUS transfer contract integration

本轮只读整合了 `cycle_27/calibration_contract_audit_01/receipt.json`、`cycle_27/tus_transfer_gate_audit_01/receipt.json` 和 `multi_window/coordination_audit_82/receipt.json`。校准合同的 8 项 checks 和 TUS transfer gate 的 3 项 checks 全部为 `true`。本次判定读取各收据的 `checks` 字段，没有把不存在的顶层 `passed` 字段误作为校准结果。

整合收据为 `cycle_27/integration_audit_11/receipt.json`。它只证明工程合同、越界检查和 fail-closed 行为通过。TUS transfer 仍为 synthetic arithmetic only，`source_sha256=null`，没有压力标定、温升、细胞 transfer 或疗效证据。所有 calibration 参数仍为 `pending_data`。

本轮没有启动网络仿真，没有修改 manifest、runner、疾病 profile 或 TUS 核心参数。全局状态继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-28 23:26 UTC · cycle-27 final coordination pointer after integration 11

窗口一 SHA-256 清单已刷新后运行 `scripts/research/audit_multi_window_coordination.py`。最新收据为 `multi_window/coordination_audit_83/receipt.json`，三个窗口均通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。历史 3 项 TUS fraction mismatch 继续登记为 stale artifact，当前 smoke fraction 合同一致。

本次协调只更新 provenance，不改变模型参数、疾病 profile、TUS transfer 参数、行为模块或科学去留。全局状态继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-28 23:30 UTC · final machine consistency check

只读机器检查收据为 `research/full_network_rebuild_20261219/final_machine_check_03/receipt.json`，10 项检查全部通过。检查覆盖 manifest SHA-256、`coordination_audit_83`、`integration_audit_11`、calibration/TUS checks、全局边界、cycle-27 SHA-256 索引、重构工作树进程以及原始仓库跟踪 diff。

前两次机器检查和路径表达式失败均保留，见 `cycle_27/final_machine_check_01/`、`cycle_27/FAILED_ATTEMPT_final_machine_check_01.md`、`final_machine_check_02/` 和 `final_machine_check_03/FAILED_ATTEMPT_path_expression_01.md`。本次检查没有运行网络仿真，没有修改共享核心，不能解除 SCA、TUS 或行为验证阻断。

## 2026-12-28 23:40 UTC · TUS acoustic calibration provenance gate

发现并修复一个准入漏洞。原先 `cell_response` 或 `animal` transfer 只要求细胞响应哈希，未强制请求同时具备压力、场、温升和协议 provenance。新增 `AcousticCalibration`，对路线、压力/频率/PRF/duty 范围、目标群体、压力/场/温升/协议哈希和温度证据方法进行验证。

缺少声学标定时返回 `unparameterized_missing_acoustic_calibration` 并将 signed current 置零。请求超出标定范围时拒绝。合成 transfer 仍必须显式 `synthetic_opt_in=True`。

证据和验证见 `cycle_28/tus_acoustic_calibration_gate_01/` 与 `cycle_28/integration_audit_01/`。33 项定向测试、4 项门审计和独立复算全部通过。该 patch 没有修改 manifest、神经元参数、突触参数、疾病 profile 或真实数据。

证据等级仍为工程级。全局状态继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-28 23:41 UTC · cycle-28 TUS provenance final coordination

窗口一 coordinator-owned SHA-256 已刷新。`multi_window/coordination_audit_85/receipt.json` 重新核对三个窗口、manifest 和历史 TUS fraction 记录，全部通过。`cycle_28/integration_audit_01/receipt.json` 已改为引用该最新协调指针并保持通过。

本次只确认版本和 provenance。声学标定凭证门的工程修复保持有效，真实压力、温升、细胞 transfer、SCA 病理和疗效证据仍缺失。

## 2026-12-28 23:42 UTC · final machine check after TUS provenance patch

`research/full_network_rebuild_20261219/final_machine_check_04/receipt.json` 的 11 项只读检查全部通过。当前状态确认 manifest SHA-256、`coordination_audit_85`、cycle-28 integration、声学标定门、独立复算、33 项定向测试、cycle-28 SHA-256 索引、全局边界、目标工作树进程和原始仓库跟踪 diff 一致。

本次没有运行网络仿真。声学标定门只增强工程 fail-closed 约束，仍没有真实声学、SCA 或疗效证据。

## 2026-12-28 23:46 UTC · full-network regression and final machine check

TUS provenance patch 后运行 `tests/unit/test_full_network*.py`、`tests/unit/test_tus*.py` 和 `tests/unit/test_calibration_contract.py`，结果为 `2597 passed`。结果记录在 `cycle_28/tus_acoustic_calibration_gate_01/pytest.full_network.stdout.txt`。

最终只读机器收据为 `research/full_network_rebuild_20261219/final_machine_check_05/receipt.json`，12 项检查全部通过。该回归和机器检查都没有启动正式网络仿真。

声学标定门仍只属于工程 fail-closed 证据。全局状态继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-28 23:48 UTC · TUS provenance documentation sync

`docs/current_model_architecture.md` 和 `MODEL_CARD.md` 已补充 cycle-28 `AcousticCalibration` 准入说明。文档同步没有改变代码参数、manifest、疾病 profile 或证据等级。

## 2026-12-28 23:56 UTC · Golgi upstream connection evidence gate

当前 canonical manifest 继续保持 `Golgi_L` 入度为 0。新增 `GolgiConnectionEvidence` 和 `golgi_connection_gate`，要求 MF→Golgi 与 Granule→Golgi 的来源、年龄、区域、身份、连接概率、权重、延迟、失败率、来源哈希和动物级留出标志。空输入、公开邻近资料和未验证记录均保持 `blocked_missing_connection_parameters`。

只有验证标志齐全的工程 fixture 能到达 coordinator review gate，`automatic_activation=false`，不会修改 manifest。7 项单元测试、6 项审计检查和独立复算均通过。该 patch 没有加入任何连接边或生物学参数。

证据和回滚方案见 `cycle_28/golgi_connection_gate_01/PATCH_REVIEW_zh.md`。


## 2026-12-28 23:57 UTC · cycle-28 Golgi gate final coordination pointer

窗口一哈希刷新后，`multi_window/coordination_audit_86/receipt.json` 重新核对三个窗口和 manifest，全部通过。`cycle_28/integration_audit_02/receipt.json` 已引用该指针并保持通过。Golgi intake contract 仍不改变 canonical 图。


## 2026-12-28 23:58 UTC · final machine check after Golgi intake contract

`research/full_network_rebuild_20261219/final_machine_check_06/receipt.json` 的 12 项只读检查全部通过。当前状态确认 TUS provenance patch、Golgi intake contract、`coordination_audit_86`、两个 cycle-28 integration、2597 项回归、cycle-28 索引、manifest 和全局边界一致。没有运行网络仿真。

Golgi 合同继续只管理未来证据准入，未加入任何 MF→Golgi 或 Granule→Golgi 边。


## 2026-12-29 00:02 UTC · full regression after Golgi contract

加入 Golgi contract 后重新运行 `tests/unit/test_full_network*.py`、`tests/unit/test_tus*.py`、`tests/unit/test_calibration_contract.py` 和 `tests/unit/test_golgi_contract.py`，结果为 `2604 passed`。结果记录在 `cycle_28/tus_acoustic_calibration_gate_01/pytest.full_network_golgi.stdout.txt`。

最终只读收据为 `research/full_network_rebuild_20261219/final_machine_check_07/receipt.json`，所有检查通过。该回归没有启动正式网络仿真，Golgi 边仍未加入 canonical manifest。


## 2026-12-29 00:03 UTC · Golgi contract documentation sync

`docs/current_model_architecture.md` 已补充 Golgi evidence intake gate 说明。文档同步不改变 manifest、连接边、参数或证据等级。


## 2026-12-29 00:04 UTC · final machine check after documentation sync

`research/full_network_rebuild_20261219/final_machine_check_08/receipt.json` 的 11 项检查全部通过。当前文档、代码、cycle-28 索引、2604 项回归、协调收据、manifest 和全局边界一致。


## 2026-12-29 00:06 UTC · minimum data gate refresh

`cycle_27/minimum_data_gate.md` 已加入 cycle-28 的 Golgi 上游输入和 TUS 非合成 transfer 凭证要求。该更新只细化恢复条件，不把计划数据写成已获得数据。


## 2026-12-29 00:07 UTC · final machine check after minimum-data-gate refresh

`research/full_network_rebuild_20261219/final_machine_check_09/receipt.json` 的 11 项检查全部通过。最小数据恢复门已同步 Golgi 上游连接和 TUS 非合成 transfer 的新准入条件。


## 2026-12-29 00:10 UTC · DOI metadata recheck and final machine check

四个引用 DOI 均由 Crossref 解析成功。结果只属于 metadata-only provenance，未提取方法、参数或生物学结果。`final_machine_check_10/receipt.json` 的 10 项检查全部通过。

## 2026-12-29 00:20 UTC · cycle-28 Golgi gate semantic lock and regression

交接中的字段命名风险已修复。`golgi_connection_gate` 现在明确区分 `coordinator_review_ready` 与 `canonical_promotion_allowed`。空输入和未验证输入均为 `coordinator_review_ready=false`。验证 fixture 只能到达协调审查门，所有情况下 `canonical_promotion_allowed=false`，`automatic_activation=false`。

保留了两次错误运行记录：首次直接调用因缺少仓库根目录 `PYTHONPATH` 失败，第二次因输出目录预创建与 `fresh()` 的独占目录约定冲突失败。按既有方式恢复后，Golgi 审计、独立 API 复算和 43 项定向测试均通过。完整 `tests/unit/test_full_network*.py tests/unit/test_tus*.py tests/unit/test_calibration_contract.py tests/unit/test_golgi_contract.py` 回归为 2604 passed。

本轮未修改 manifest、runner、疾病 profile、TUS 核心或原始仓库，未加入 MF→Golgi/Granule→Golgi 边。cycle-28 SHA-256 索引已刷新，最新三窗口协调收据为 `multi_window/coordination_audit_87/receipt.json`，整合收据为 `cycle_28/integration_audit_05/receipt.json`。

全局状态继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。固定 reduced scaffold Keep，Golgi cortex-integrated Revise/blocked，PC→DN 抑制损失 Revise/hypothesis only，SCA profile Stop，TUS direct-LCN Revise/synthetic only，TUS 剂量与疗效 Stop，行为闭环 Rebuild。

## 2026-12-29 00:22 UTC · final machine check 11

Golgi 字段修正后的只读机器检查收据为 `research/full_network_rebuild_20261219/final_machine_check_11/receipt.json`，13 项一致性检查全部通过。覆盖 manifest、`coordination_audit_87`、`integration_audit_04`、Golgi gate、独立复算、43 项定向测试、2604 项回归、cycle-28 索引、全局边界、工作树进程和原始仓库 tracked diff。没有运行正式网络仿真。

## 2026-12-29 00:24 UTC · patch review and evidence index refresh

新增 `cycle_28/golgi_connection_gate_02/PATCH_REVIEW_zh.md`，记录字段修正的理由、依据、前后语义、测试、独立复算、回滚方案、新风险和证据等级。cycle-28 索引已更新为 43 个文件并逐项核对通过。历史 gate_01 收据原样保留，不能作为当前 canonical promotion 状态使用。

## 2026-12-29 00:25 UTC · canonical Golgi indegree recheck

独立读取 manifest 的 50 条 pathway 后，`Golgi_L` 入度仍为 0，入边来源为空。该结构检查与 Golgi intake contract、机器检查一致，未修改图或参数。

## 2026-12-29 00:41 UTC · projection identity sidecar integration

窗口一交接指出的样本级身份缺口已通过 metadata-only sidecar 合同处理。新增 `ProjectionIdentityRecord`、`projection_identity_gate` 和 `projection_identity.sidecar.template.json`，要求细胞身份、突触两端身份、投射目标与确认方法、来源哈希、制备和动物级留出同时登记。EPSC/IPSC 名称不能单独推断 MF、PC、local inhibitory 或 NO projection。

15 项定向测试、独立 API 复算和 2612 项 full-network/TUS/Golgi/identity 回归通过。`coordination_audit_88` 因 coordinator-owned decision status 哈希陈旧而失败，失败收据保留。刷新窗口一清单后，`coordination_audit_89` 三窗口全部通过。最终只读收据为 `final_machine_check_12/receipt.json`，cycle-28 和 cycle-29 索引逐项匹配。

该 sidecar 只改善真实数据接入的身份合同，没有把 fixture 当成真实样本，没有修改 manifest、runner、疾病 profile、TUS 核心或任何参数。全局边界仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 00:47 UTC · strict named-projection identity gate

sidecar 再审发现，`PC`、`MF` 和 `DN_I_NO` 等命名投射身份若缺少 `projection_target` 或 `projection_identity_method`，仍可能留下含糊记录。现在这些字段在记录构造阶段强制要求，缺失即拒绝。16 项定向测试和 2613 项 full-network/TUS/Golgi/identity 回归通过，独立复算保持通过。

最新整合收据为 `cycle_29/integration_audit_03/receipt.json`，最终只读检查为 `final_machine_check_13/receipt.json`。cycle-28 和 cycle-29 索引分别为 43 和 20 个文件且逐项哈希匹配。该修正仍只属于 metadata-only 数据接入合同，不修改模型参数或提升科学证据等级。

## 2026-12-29 00:48 UTC · final coordination pointer 90

最后协调收据为 `multi_window/coordination_audit_90/receipt.json`，三个窗口均通过。`final_machine_check_14/receipt.json` 的 10 项只读检查全部通过，cycle-28/29 索引逐项匹配，manifest 哈希未变。`coordination_audit_88` 的陈旧哈希失败记录继续保留，不作为当前状态。

## 2026-12-29 01:06 UTC · all-unit regression failure retained

完整 `tests/unit` 回归已执行，结果为 `3153 passed, 40 failed, 14 errors`。失败主要来自当前工作树缺少历史外部资源、归档结果包、冻结文件权限和无关历史哈希。完整日志保存于 `cycle_29/integration_audit_04/pytest_all_unit.stdout.txt`，分类记录保存于 `FAILED_ATTEMPT_all_unit_regression.md`。

本轮相关子集仍为绿色：身份 sidecar 定向测试 16 passed，full-network/TUS/Golgi/identity 子集 2613 passed。全体回归的失败不归因于本次 sidecar，也不构成 SCA、TUS 或行为生物学证据。最新整合收据为 `cycle_29/integration_audit_05/receipt.json`，其中明确 `all_unit_regression_green=false`，但失败记录完整保留。

## 2026-12-29 01:07 UTC · final pointer after retained all-unit failure

最新协调收据为 `multi_window/coordination_audit_91/receipt.json`，三窗口均通过。`final_machine_check_16/receipt.json` 通过，明确保留全体 unit 回归的 `3153 passed, 40 failed, 14 errors`，并将其与相关的 16 项 sidecar 定向测试和 2613 项 full-network/TUS/Golgi/identity 回归分开报告。

## 2026-12-29 01:16 UTC · canonical wrapper clean-environment reproduction

使用 `scripts/run_canonical_python.sh`，清空环境变量，仅保留最小 PATH 和 Python 3.10.12，独立运行架构、Golgi intake 和 projection identity 审计。架构收据确认 `output_schema=network-architecture-audit/1`、`simulations_executed=0`，Golgi 与身份合同 checks 全部通过。

首次收据汇总曾错误读取架构收据字段，已保留 `cycle_30/reproduction_smoke_01/FAILED_ATTEMPT_receipt_field_check.md`。第二次独立运行的 `reproduction_smoke_02/receipt.json` 已纠正并通过，整合收据为 `cycle_30/integration_audit_01/receipt.json`，最终机器检查为 `final_machine_check_17/receipt.json`。

该阶段只证明 canonical 入口、版本、manifest 和 fail-closed metadata 合同可复现，没有运行正式网络仿真，也没有提升 SCA、TUS 或行为证据等级。

## 2026-12-29 01:17 UTC · final cycle-30 coordination pointer

最新协调收据为 `multi_window/coordination_audit_92/receipt.json`，三窗口均通过。`final_machine_check_18/receipt.json` 通过，cycle-28、cycle-29、cycle-30 索引逐项匹配，manifest 哈希未变。clean-environment wrapper smoke 没有启动网络仿真，科学验证边界保持关闭。

## 2026-12-29 01:24 UTC · three-window continuation and cycle-30 identity refresh

主窗口按用户指定的三职责重新启动独立只读窗口。窗口一复核固定图、Golgi_L 入度和 M0/M1/M2，窗口二复核六候选 SCA 机制及不可辨识反例，窗口三继续复核 TUS 双向路线和声学边界。三个窗口均禁止修改 manifest、runner、疾病 profile 和 TUS 核心。

窗口一和窗口二已交接，新增 `multi_window/handoff/window_01_latest.md`、`window_01_baseline/window01_latest_receipt.json`、`multi_window/handoff/window02_latest.md` 和 `window_02_sca/window02_sca_latest_receipt.json`。窗口一报告 16 项身份/Golgi 定向测试通过，窗口二仍为 `non_identifiable_under_declared_readouts`，PC-loss 为 `hypothesis_only`，具体 SCA profile 不激活。窗口三等待最终交接。

manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。cycle-30 clean-environment 收据 `reproduction_smoke_02/receipt.json`、整合收据 `integration_audit_01/receipt.json` 和 `final_machine_check_19/receipt.json` 已通过，且明确没有运行网络仿真。所有新增结果仍属于工程或 metadata-only 证据。

## 2026-12-29 01:27 UTC · continuation coordination audit 96

主窗口读取三个最新窗口收据、交接文件、manifest 和失败记录，生成 `multi_window/coordination_audit_96/receipt.json`。检查包括 manifest SHA-256、三窗口边界字段、窗口输入摘要、窗口一 16 项定向测试、窗口二竞争机制复核、窗口三四路线 500 ms synthetic replay、TUS 剂量门关闭状态和失败记录保留，全部通过。

窗口三本轮确实运行了四路线 500 ms 合成工程重放，这是已授权的最小工程复核，不是正式网络结果或动物重复。其发现 MF_L 在 PRF=1000 Hz 超出 900 Hz transfer 上限而被置零，说明 transfer 范围不能跨路线复用。该结果未被解释为感觉通路无效。

`coordination_audit_94` 因窗口一 coordinator-owned decision status 哈希陈旧而失败，失败收据保留。刷新窗口一清单后 `coordination_audit_95` 通过，最新独立延续审计 `coordination_audit_96` 通过。没有修改 manifest、runner、疾病 profile 或 TUS 核心。

## 2026-12-29 01:28 UTC · documentation-sync regression

文档同步后运行 `tests/unit/test_projection_identity.py tests/unit/test_golgi_contract.py`，16 项通过，`git diff --check` 通过。manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。没有重复运行已经封存的 2613 项 full-network/TUS/Golgi/identity 子集，也没有启动新的网络仿真。

## 2026-12-29 01:30 UTC · coordination report sealed

`multi_window/coordination_audit_96/REPORT_zh.md` 封存了各模块 Keep/Revise/Rebuild/Stop 决定、证据等级、风险和恢复条件。报告及 receipt 已写入 audit-96 SHA-256 索引。没有新增模型参数或科学结论。

## 2026-12-29 01:34 UTC · non-synthetic multi-target field guard

窗口三的最新复核发现 `run_bidirectional_route_control()` 对多目标请求只调度 `request.targets[0]` 的代表性声场，而其余目标仍可接受 signed transfer。为避免将多个细胞响应误读为同一声场暴露，主窗口在 `route_controls.py` 加入 fail-closed 守卫。只要 transfer evidence label 为 `cell_response` 或 `animal` 且请求包含多个 target，就在 runner 创建前要求 population-wise acoustic field map。合成工程夹具保持原行为并继续显式记录 `representative_target_only`。

patch 审查、理由、依据、前后语义、回滚方案和新风险见 `cycle_31/tus_multitarget_guard_01/PATCH_REVIEW_zh.md`。16 项 route-control 测试通过，独立复算确认非合成多目标被阻断、合成多目标保留。该修改不改变 manifest、疾病 profile、声学参数或证据等级。

更正后的 TUS 相关回归覆盖 `test_full_network_route_controls.py`、`test_tus_bidirectional.py` 和 `test_cycle20_current_tus_freeze.py`，共 36 passed。首次错误测试路径已保存为 `cycle_31/tus_multitarget_guard_01/FAILED_ATTEMPT_wrong_test_path.md`。

## 2026-12-29 01:36 UTC · TUS multi-target patch coordination audit

刷新窗口一 coordinator-owned 哈希后，`coordination_audit_97` 通过。随后 `coordination_audit_98/receipt.json` 独立核对 cycle-31 patch review、独立复算、36 项更正回归、失败记录、源码守卫和全局边界，全部通过。manifest SHA-256 未变。该 patch 仍属于工程 fail-closed 修正，不提升任何生物学证据等级。

## 2026-12-29 01:38 UTC · final machine check 20

`final_machine_check_20/receipt.json` 的 9 项检查全部通过。它核对 manifest、`coordination_audit_98`、cycle-31 patch、独立复算、36 项更正回归、`git diff --check` 和原始仓库 tracked diff。全局边界保持关闭，收据仅属于工程版本与 provenance 一致性。

## 2026-12-29 01:42 UTC · runner-layer TUS guard closure

发现机制交换或底层 runner 可绕过 route-control 守卫，直接传入多个非合成 signed-current 行。`FullNetworkRunner.run_raw()` 现加入同一 fail-closed 条件。route-control、runner、bidirectional 和 freeze 相关回归为 45 passed，`runner_layer_recompute.json` 独立确认绕过路径被阻断。cycle-31 patch 审查和哈希索引已刷新。

## 2026-12-29 01:44 UTC · coordination audit 100 and final machine check 21

`coordination_audit_100/receipt.json` 修正后通过，核对 route-control 与 runner 两层守卫、45 项回归、两条独立绕过复算、失败记录和源码。首次审计脚本的错误字段读取保存在 `coordination_audit_100/FAILED_ATTEMPT_source_check.md`。

`final_machine_check_21/receipt.json` 的 9 项检查通过。manifest 哈希未变，原始仓库 tracked diff 仍为空，全局科学边界保持关闭。

## 2026-12-29 01:47 UTC · population field-map intake contract

为后续逐目标声场接入新增 `population_field_map.py`、模板和 metadata-only gate。完整目标覆盖、源哈希、个体配准、时序和动物级 split 都必须登记。gate 不允许参数准入、runner 集成或自动激活。route/runner/bidirectional/freeze/field-map 定向回归为 48 passed，独立复算确认完整 synthetic map 仍只到 coordinator review，缺目标 map 仍被阻断。

## 2026-12-29 01:49 UTC · coordination audit 101 and final machine check 22

`coordination_audit_101/receipt.json` 核对逐目标声场 map intake、模板、48 项回归、独立复算、patch 哈希和全局边界，全部通过。`final_machine_check_22/receipt.json` 的 8 项检查通过。field map 仍未连接 runner，manifest 哈希不变。

## 2026-12-29 01:50 UTC · field-map documentation sync

MODEL_CARD 和当前架构文档已补充 population-wise field map 的准入边界。文档只描述新 intake contract 和 runner fail-closed 行为，没有添加参数或声学结果。`git diff --check` 仍通过。

## 2026-12-29 02:10 UTC · cycle-32 low-level TUS acoustic provenance guard

主窗口静态追踪发现，`evaluate_bidirectional_tus()` 已要求 `AcousticCalibration`，但低层
`FullNetworkRunner.run_raw()` 对单目标 `cell_response`/`animal` signed current 只检查标签，
存在绕过压力、声场、温升和校准协议凭证的路径。该问题可能把未经声学标定的电流写成非合成响应。

本轮仅在隔离分支修复：

- `AcousticCalibration.validate_exposure()` 复用同一 provenance 范围和目标检查，并调用完整
  `validate()` 校验四类 SHA-256、温升方法和证据标签。
- `FullNetworkRunner.run_raw()` 新增 `tus_acoustic_calibration` 参数。`cell_response` 和
  `animal` 必须提供匹配凭证，runner 复核 route、pressure、carrier frequency、PRF、duty 和目标，
  并把凭证写入 `RunReceipt.tus_acoustic_provenance`。
- `route_controls.py` 和四状态 `NetworkState`/`exchange_origin.py` 传递并锁定该凭证，避免机制
  交换再次丢失 provenance。
- 无凭证、伪造哈希、超出压力范围的低层调用均 fail-closed。synthetic opt-in、多目标 field-map
  守卫和 canonical manifest 未改变。

验证：canonical Python 3.10.12 下定向测试 `114 passed`，受影响的
`full_network/TUS/Golgi/identity/population-field-map` 子集 `2623 passed`。独立复算
`cycle_32/runner_provenance_recompute.json` 确认无凭证拒绝、有凭证保留哈希、越界拒绝。
`git diff --check` 通过，manifest SHA-256 仍为
`0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

证据等级仍为工程 provenance only。没有新增真实样本，未激活 SCA profile，未提供脑内压力、温升、
逐细胞 transfer、TUS 疗效或行为闭环证据。完整 `tests/unit` 的历史失败记录继续保留，不因本轮
定向回归绿色而删除或重写。

## 2026-12-29 02:13 UTC · cycle-32 final machine check

`final_machine_check_23/receipt.json` 的 8 项工程检查通过。cycle-32 provenance patch、独立复算、
114 项定向测试、2623 项受影响回归、文档、manifest 和全局边界均一致。没有真实样本或动物数据进入，
没有把声学凭证接口写成脑内压力或治疗剂量。

## 2026-12-29 02:15 UTC · final machine check 24 sealed

最终机器检查重新核对 cycle-32 当前哈希、独立复算、受影响回归、文档和全局边界，8/8 通过。
所有合成和工程结果仍按原证据等级保存，没有新增动物数据或治疗剂量。

## 2026-12-29 02:23 UTC · cycle-32 acoustic target consistency closure

第二轮入口审查发现，低层 runner 只比较 signed-current 目标集合仍可能允许声场 target 与电流目标不一致。
`AcousticCalibration.validate_exposure()` 现在同时检查 `AcousticExposure.target_population`、
校准目标集合和 signed-current 目标集合。目标不一致时 fail-closed。

修改后 canonical Python 3.10.12 定向测试 `115 passed`，full-network/TUS/Golgi/identity/population-field-map
子集 `2624 passed`。独立复算新增声场目标错配拒绝和上层 route-control 单目标凭证传递检查。
`final_machine_check_25` 首次因文档同步后的陈旧 cycle-32 SHA 索引失败，该失败记录保留于
`cycle_32/FAILED_ATTEMPT_stale_sha_after_target_doc_sync.md`。刷新索引后 `final_machine_check_26` 的
8 项检查全部通过。

该修复仍只属于工程 provenance。全局状态保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、
`biological_validation=false`，未打开 SCA、TUS 剂量/疗效或行为验证门。

## 2026-12-29 02:31 UTC · cycle-32 static TUS entry audit

对 `src`、`scripts` 和 `tests` 的 `tus_current_evidence_label` 调用做了 AST 静态审计。
没有发现生产代码中写死 `animal`/`cell_response` 且缺少 calibration 的调用。四个 cycle-17
脚本使用动态 transfer 标签，源文件中对应 transfer fixture 明确为 `synthetic`，并且当前 runner
在标签升级时会强制要求 calibration。静态审计收据为
`cycle_32/static_runner_entry_audit.json`，其声明只属于源码检查，动态标签仍需未来修改时再审。

`final_machine_check_27` 的 9 项检查通过。该检查没有新增网络仿真或生物学证据。

## 2026-12-29 03:01 UTC · cycle-33 重放身份旁路修复

### 审查发现

独立故障注入证明旧接口可以把已注册的 `public-neighbor` EPSC 波形送入 `Lat_E_L`，并留下 `native_drive_verified=True`。这只是 provenance 旁路，不是生物学结果。旧 animal replay 还只检查 `identity_status=confirmed`，缺少核团、后突触细胞类别和样本级身份 sidecar。

### 修复

- `public-neighbor` 记录仍可载入和生成 metadata-only 收据，单路和共同 EPSC/IPSC delivery 均 fail-closed。
- `animal` 单路 `CurrentDrive` 增加 `identity_sidecar`，共同轴保存 EPSC/IPSC 两个 sidecar。
- sidecar 校验 sample、animal、unit、split、component、source SHA-256 和独立验证标志。
- 动物电流只允许送到 `Lat_E_L`、`Lat_I_local_L`、`Lat_I_NO_L`，并分别匹配 `DN_E`、`DN_I_local`、`DN_I_NO`。
- 交换来源 receipt 保留 identity sidecar，防止四态机制交换丢失身份来源。

### 验证和边界

`cycle_33/replay_identity_gate_04/receipt.json` 的 7/7 故障注入通过。定向回归为 310 passed，受影响 full-network/TUS/Golgi/identity 子集为 2612 passed。manifest 未改变，原始仓库 tracked diff 为空。完整 unit 历史失败记录仍保留，未因本轮定向回归绿色而删除。

这项修改只提升数据来源和身份保护，不能证明 SCA 病理、PC→DN 抑制损失、TUS 细胞 transfer、治疗剂量或行为改善。全局字段保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 03:04 UTC · 三窗口协调审计 104

`coordination_audit_102` 的唯一失败是窗口一 decision-status 的陈旧哈希。主窗口保留失败收据和旧索引副本，仅刷新 coordinator-owned 哈希后重跑 `coordination_audit_104`，三个窗口均通过。该步骤没有改变 manifest、窗口科学材料或任何模型参数。

## 2026-12-29 03:05 UTC · final machine check 28

cycle-33 身份门整合后，final machine check 28 的 9 项工程检查通过。收据核对 replay identity 独立复算、2612 项受影响回归、三窗口 coordination audit 104、manifest SHA-256、`git diff --check`、原始仓库 tracked diff 和全局边界。没有真实样本或正式科学仿真进入。

## 2026-12-29 03:16 UTC · 共同时间轴创建摘要修复

共同轴的第二个反例是未密封对象可被 `replace()` 改写证据标签。新增创建摘要和 `seal()`，builder 自动密封，直接构造的工程夹具必须显式密封。最新定向测试 319 passed，受影响 full-network/TUS/Golgi/identity 子集 2613 passed，独立审计 7/7 通过。该修复不改变 manifest、网络结构或生物学证据等级。

## 2026-12-29 03:18 UTC · final machine check 29

最终机器检查 29 已在共同轴创建摘要门之后重跑，9/9 工程检查通过。最新状态为定向 319 passed、受影响回归 2613 passed、独立审计 06 通过，三窗口协调 audit-104 通过。科学证据边界没有变化。

## 2026-12-29 03:22 UTC · 机制交换来源保留

`replay_identity_gate_07` 在不启动正式网络仿真的情况下核对 `declare("same_replay", ...)` 保留共同轴创建摘要以及 EPSC/IPSC 数组哈希，8/8 通过。final machine check 30 在修正 pytest 收据路径后通过。该结果只属于工程 provenance。

## 2026-12-29 03:27 UTC · cycle-34 四态共同轴独立复算

在不改生产代码的隔离目录 `cycle_34/common_axis_identity_recheck_01/` 重建合成 EPSC/IPSC 共同时间轴，并用 `record_inputs=true` 运行 DD、UD、DU、UU。逐状态核对 `creation_sha256`、EPSC/IPSC source SHA-256、EPSC/IPSC array SHA-256、受体标签、无 pathway assignment、组件叠加和合成边界，全部通过。四态读出为 DD=1622、UD=1622、DU=1546、UU=1546。独立重跑和 `test_synaptic_replay.py`、`test_full_network_exchange_identity.py` 共 75 项测试通过。

首次内联检查错误读取不存在的 `CommonSynapticTimeAxis.receptors` 属性，失败记录保留于 `cycle_34/common_axis_identity_recheck_01/FAILED_ATTEMPT_axis_attribute.txt`，修正后复算通过。该轮只证明工程 provenance 和算术闭合，没有真实样本、动物、疾病、TUS 或行为证据。

## 2026-12-29 03:29 UTC · cycle-34 协调审计

本轮首次运行 `coordination_audit_105` 因窗口一 coordinator-owned 的 decision-status 哈希陈旧而失败，失败收据保留。没有修改窗口科学材料或共享模型。刷新该单一记录哈希后，`coordination_audit_106` 三窗口全部通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。历史 3 个 TUS fraction mismatch 继续作为 stale artifact 保留，当前 smoke contract 一致。

## 2026-12-29 03:30 UTC · coordination audit 107 sealed

在记录更新后再次运行 `coordination_audit_107`，三个窗口均通过。窗口清单、交接文件、manifest SHA-256 和全局边界一致，未启动正式网络仿真。

## 2026-12-29 03:31 UTC · final machine check 31

最终只读机器检查整合 cycle-34 共同轴收据、独立重算、coordination audit 108、75 项定向测试、manifest、原始仓库 tracked diff 和全局边界，9/9 检查通过。该检查未启动正式网络仿真。

## 2026-12-29 03:41 UTC · cycle-35 核心回归与时序竞争筛查

当前 canonical Python 3.10.12 下，82 个 `test_full_network*.py` 文件共 2580 项测试全部通过。随后按预声明的 60 事件规则、burst/pause 和不规则事件列，以及 release probability 0.25/0.48/0.75、recovery tau 20/55/150 ms 网格，完成短时程突触时序竞争筛查。相同事件数下，20 个比较中有 10 个同时出现更低平均有效峰值和更高有效峰值 CV。独立重算和 7 项时序/真值恢复测试通过。

该结果加强了“输入时间结构能够替代静态 PC-loss 解释”的可辨识性警示。它不选择疾病机制，不激活 `SCA_unspecified`，也没有修改 canonical runner 或模型参数。完整结果见 `cycle_35/integration_receipt.json`。

## 2026-12-29 03:44 UTC · 三窗口提示词快照补齐

独立重构工作树此前缺少 `docs/multi_window_prompts/`。主窗口从原始仓库只读复制 README、启动说明和三个窗口提示词，并按原 `SHA256SUMS` 逐文件核对通过。第一次校验脚本错误交换了清单两列，失败记录保留，修正后快照收据通过。原始仓库 tracked diff 仍为空。

## 2026-12-29 03:49 UTC · TUS preregistration 测试契约修复

TUS/声学/行为/投射相关单元测试原本为 318 passed、1 failed。失败原因是 `test_dn_tus_preregistration.py` 把 2026-07-24 历史冻结 manifest 当作当前冻结，导致已知 `mechanistic_runtime.py` 漂移被误报为当前失败。修复后，当前 cycle-20 engineering freeze 通过，历史冻结仍显式返回 `failed_frozen_asset_drift`，相关子集为 320 passed。

该修复只改测试契约，未修改生产 TUS 代码、声场参数或历史冻结文件。补丁审查、独立验证和回滚方案见 `cycle_35/tus_preregistration_test_fix_01/`。

## 2026-12-29 03:51 UTC · TUS 测试修复最终机器核对

第一次 `final_machine_check_35` 误读取不存在的 `historical_freeze_preserved` 字段，失败记录保留。修正为读取补丁收据中明确的历史 drift 证据后，`final_machine_check_36` 全部通过。该错误属于机器检查字段契约，不涉及模型或科学判断。

## 2026-12-29 04:25 UTC · cycle-36 完整单元回归失败分类

在 canonical Python 3.10.12 下运行 `./scripts/run_canonical_python.sh -m pytest -q tests/unit`，原始输出保存在 `cycle_36/full_unit_regression_01/pytest.stdout.txt`，结果为 `3170 passed, 39 failed, 14 errors`，总计 3223 项，耗时 811.56 s。失败分类收据为 `cycle_36/full_unit_regression_01/classification_receipt.json`。

分类结果为：39 项缺失外部或开放数据资源，10 项缺失历史派生输出，3 项历史只读权限合同不满足 0444，1 项冻结 source-silencing 收据中的 `model_registry.yaml` 哈希漂移。没有补造原始数据、没有重建缺失历史结果、没有静默修改权限或刷新冻结哈希。完整回归没有覆盖当前核心全网络子集的新缺陷。核心 82 个文件的 `2580 passed` 仍以 cycle-35 收据为准。

本轮不修改生产代码、manifest、runner、疾病 profile、TUS 核心或原始仓库，不启动正式网络仿真。全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。上述失败只说明历史资产在当前工作树不可复核，不能写成模型或科学结论。

## 2026-12-29 04:27 UTC · coordination audit 114/115

`coordination_audit_114` 首次因主窗口更新 decision status 后窗口一 coordinator-owned 哈希陈旧而失败，失败记录保存在 `multi_window/coordination_audit_114/FAILED_ATTEMPT_stale_window01_hash_after_cycle36.md`。仅刷新窗口一对该 decision status 的单一哈希后，`coordination_audit_115/receipt.json` 三窗口全部通过。

manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。历史 3 个 TUS fraction mismatch 继续作为 stale artifact 保留，当前 smoke contract 一致。该协调索引修复没有改变模型、参数、窗口判断或证据等级。

## 2026-12-29 04:28 UTC · coordination audit 116/117

追加协调记录后，`coordination_audit_116` 再次捕获窗口一 decision status 的陈旧 coordinator-owned 哈希，失败文件已保留在该目录。刷新单一哈希后，`coordination_audit_117/receipt.json` 三窗口全部通过。此后不再追加会改变窗口一哈希引用的 decision status 内容，避免重复索引漂移。

## 2026-12-29 04:29 UTC · final machine check 38

`final_machine_check_38/receipt.json` 对 cycle-36 分类收据、cycle-35 核心回归、`coordination_audit_117`、manifest SHA-256、原始仓库 tracked diff、`git diff --check`、正式仿真状态和全局边界完成只读核对，全部 11 项工程检查通过。完整回归的 53 项非绿色结果仍被保留，未被归类为生物学失败或通过。

最终工程指针不改变任何模块去留。没有真实数据进入，没有启动正式网络仿真，没有打开 SCA profile、TUS 声学剂量/疗效或行为闭环验证门。

## 2026-12-29 04:34 UTC · cycle-37 目标完成矩阵重建

依据当前工作树和最新收据重建 `cycle_37/goal_completion_matrix_02/receipt.json`，逐项检查 10 项优先级与 22 项最终交付物。所有列出的证据路径均存在，独立复核 `independent_verification.json` 通过。

该矩阵把工程接口、合成级证据和真实科学完成度分开。工程/接口证据仍覆盖固定图、时间步、四态交换、EPSC/IPSC replay、TUS 路线、动物留出接口、行为统计接口、复现入口和多角色协调。生物学完成度保持 `false`，科学主张保持关闭。

首次矩阵脚本使用 `is_file()` 错误地漏判一个结果目录，失败记录 `FAILED_ATTEMPT_evidence_directory_check.md` 已保留。修正为 `exists()` 后重建和独立复核通过，没有修改模型或科学边界。

## 2026-12-29 04:37 UTC · coordination audit 118/119 与 final machine check 39

`coordination_audit_118` 因 cycle-37 decision status 更新造成窗口一索引陈旧而失败，失败记录已保留。刷新单一 coordinator-owned 哈希后，`coordination_audit_119` 三窗口通过。

`final_machine_check_39/receipt.json` 整合 cycle-37 目标矩阵、独立验证、cycle-36 完整回归分类、cycle-35 核心回归、manifest、原始仓库边界和全局状态，全部工程检查通过。没有新增真实数据、正式仿真或科学主张。

## 2026-12-29 04:39 UTC · cycle-38 科学边界静态审计

新增 `cycle_38/scientific_boundary_static_audit_01/receipt.json`，对 canonical manifest、runner、机制 profile、TUS route controls、TUS transfer contract 和行为接口做静态边界检查，12/12 通过。

审计确认 active conditions 仍只有 healthy 与 `SCA_unspecified`，parameter overrides 为空，所有 reduced counts 仍标为 engineering，`Golgi_L` 入度仍为 0，direct-LCN pressure 仍为 pending，非合成 TUS 仍要求 acoustic calibration，机制 profile 不自动激活，行为 trace 仍是未注册诊断接口。

该审计是源码和 manifest 边界检查，不是生理、SCA 或 TUS 验证。全局状态和模块去留不变。

## 2026-12-29 04:40 UTC · coordination audit 120/121 与 final machine check 40

cycle-38 静态边界审计整合后，`coordination_audit_120` 的窗口一哈希陈旧失败已保留。刷新单一 coordinator-owned 哈希后，`coordination_audit_121` 三窗口通过。

`final_machine_check_40/receipt.json` 核对静态边界审计、目标完成矩阵、完整回归分类、核心回归、manifest 和全局边界，全部通过。当前没有无需外部真实数据即可显著改变科学判断的剩余工程审查项。

## 2026-12-29 04:56 UTC · cycle-39 参数与量纲审计

`cycle_39/parameter_unit_audit_01/receipt.json` 对 22 个群体参数向量、膜参数字段、dt 与延迟 tick 对齐、电导符号/端口、路径引用、TUS 频率/占空比和压力校准字段进行检查，全部 15 项通过。

没有发现当前 manifest 的单位或符号旁路。TUS 压力与细胞 transfer 仍是 pending，审计结果不提升生物学证据等级，也不改变模块去留。

## 2026-12-29 04:57 UTC · coordination audit 122/123 与 final machine check 41

cycle-39 参数量纲审计整合后，`coordination_audit_122` 的窗口一索引陈旧失败已保留。刷新单一 coordinator-owned 哈希后，`coordination_audit_123` 三窗口通过。

`final_machine_check_41/receipt.json` 整合参数量纲审计、科学边界审计、目标矩阵、核心回归、完整回归分类和全局边界，全部工程检查通过。当前仍没有新的无数据工程动作能合理升级科学判断。

## 2026-12-29 05:02 UTC · 主窗口协调审计 124

主窗口读取三窗口提示词、最新交接、cycle-17 decision status、manifest 和进程状态后运行只读协调审计 `multi_window/coordination_audit_124/receipt.json`。窗口一、窗口二、窗口三均通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，历史 TUS fraction mismatch 仍按 stale artifact 保留。未启动正式网络仿真，未修改 manifest、runner、疾病 profile、TUS 核心或原始仓库。

审计命令的 tee 目标在脚本建目录前打开，stdout 文件未创建，失败记录保存在 `cycle_40/coordination_audit_124/FAILED_ATTEMPT_stdout_tee.md`。审计 JSON 本身完整且 `passed=true`。该轮只属于窗口版本、哈希和边界治理，不提升任何生物学证据等级。

## 2026-12-29 05:06 UTC · final machine check 44

`final_machine_check_43` 的进程扫描仍误识别包含工作树路径的当前 shell，失败记录已保留。使用独立 `/tmp/dn_machine_check_44.py` 后，`final_machine_check_44/receipt.json` 全部工程检查通过。该收据确认没有当前 DN pytest/runner 进程，原始仓库 tracked diff 为空，未跟踪历史材料已单独披露。科学边界和模块去留不变。

## 2026-12-29 05:07 UTC · final machine check 45

42、43、44 的失败判据记录均保留。45 使用仅匹配实际 Python/pytest 可执行进程的独立扫描，排除 bash 命令文本误报，`final_machine_check_45/receipt.json` 全部工程检查通过。该指针仍不改变科学边界或模块去留。

## 2026-12-29 05:08 UTC · intake identity gap audit

主窗口对 `projection_identity.sidecar.template.json` 与 `subtype_intake.template.json` 做了只读字段审计，收据位于 `cycle_40/intake_gap_audit_01/receipt.json`。sidecar 已覆盖样本级身份、突触两端、投射目标、确认方法、来源摘要和动物级留出。旧 `lcn-subtype-intake/1` 不接受这些字段，因此没有未经真实资料和迁移测试就修改既有解析器。该结果只明确未来资料接入的恢复条件，不提升任何证据等级。

## 2026-12-29 07:48 UTC · subtype intake v2 metadata-only patch

主窗口在不修改 manifest、runner、TUS 核心或疾病 profile 激活路径的前提下，新增 `lcn-subtype-intake/2`。v2 把 `projection_identity_sidecars` 绑定到样本、动物、单元、EPSC/IPSC 分量、split 和 `source_sha256`，并复用 fail-closed `projection_identity_gate`。v1 保持严格兼容。

验证结果为 v2 定向 `72 passed`，受影响 full-network 子集 `2598 passed`，独立复算两次结果哈希一致。缺失 sidecar、来源摘要错配、v1 误带 v2 字段均被拒绝。第一次测试、通配符命令和收据聚合错误均保存在 cycle-41 失败记录中。全局状态仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 07:49 UTC · final machine check 46

`final_machine_check_46/receipt.json` 核对 cycle-41 intake v2 补丁、2598 项受影响回归、72 项定向测试、独立重复复算、coordination audit 126、manifest、原始仓库 tracked diff、格式检查、进程状态和全局边界，全部通过。v2 仍被标记为 metadata-only。

## 2026-12-29 07:51 UTC · final machine check 47

cycle-41 decision status 追加记录后，窗口一哈希刷新并通过 coordination audit 127。`final_machine_check_47/receipt.json` 核对 decision-status 新鲜度、intake v2 补丁、2598 项受影响回归、独立复算、manifest、边界和进程状态，全部通过。

## 2026-12-29 07:52 UTC · goal completion delta for identity intake

`cycle_41/goal_completion_delta_01/receipt.json` 更新了第 5 项目标的工程状态。身份 intake 从旧接口缺少 named identity 字段，提升为 v2 metadata 接口可用，但真实样本、投射确认、年龄/亚型匹配和动物级留出仍未到位。该变化不提升生物学完成度。

## 2026-12-29 07:53 UTC · final machine check 48

`final_machine_check_48/receipt.json` 整合 coordination 127、machine check 47、intake v2 补丁和 goal completion delta。版本、边界、格式和进程检查全部通过，真实生物学完成度仍为 false。

## 2026-12-29 07:59 UTC · intake v2 pending-sidecar fail-closed guard

继续复查发现无 registry 的 pending v2 声明也应先拒绝结构错误 sidecar。主窗口调整 sidecar 解析顺序，新增 malformed-pending 测试。更新后 v2 定向回归为 `73 passed`，受影响核心回归为 `2599 passed`，独立复算两次哈希一致。该修正仍是 metadata-only，不改变疾病、TUS 或行为证据等级。

## 2026-12-29 08:00 UTC · final machine check 49

v2 sidecar guard 更新后，coordination audit 128 和 final machine check 49 均通过。当前定向回归 73 项，受影响核心回归 2599 项，所有真实科学边界保持关闭。

## 2026-12-29 08:06 UTC · cycle-42 intake v2 后续边界审计

主窗口重新读取三窗口提示词、三个最新交接、manifest、cycle-41 intake v2 收据和当前进程。新增只读审计 `cycle_42/continuation_boundary_audit_01/receipt.json`，修正后的审计通过，二次运行 receipt 哈希一致。第一次审计误把包含工作树路径的 bash 命令识别为 DN 进程，并错误读取 intake 独立复算字段，失败记录保存在同目录，未修改模型或数据。

本轮确认 intake v2 仍是 metadata-only，未激活疾病 profile，Golgi 上游没有进入 canonical manifest，direct-LCN TUS 压力和细胞 transfer 仍为 pending，三个窗口交接材料和 manifest SHA-256 仍一致。没有启动正式网络仿真，没有新增真实样本或动物数据。全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

随后刷新 `multi_window/coordination_audit_129/receipt.json`，三个窗口均通过。该审计只更新 coordinator-owned 记录，不改变任何参数或科学证据等级。

## 2026-12-29 08:07 UTC · final machine check 50

`final_machine_check_50/receipt.json` 整合 cycle-42 边界审计、coordination audit 129、manifest、decision status、原始仓库 tracked diff、格式检查和当前进程扫描，11 项工程检查全部通过。它只封存 provenance 和边界一致性，不表示真实生理、SCA 病理、TUS 细胞 transfer、治疗剂量/疗效或行为闭环已经验证。

## 2026-12-29 08:08 UTC · intake-to-TUS 跨模块 provenance probe

在 canonical Python 3.10.12 下运行 `cycle_42/intake_tus_cross_module_probe_01/`。动物标签的 CellTypeTransfer 在没有 AcousticCalibration 时返回 `unparameterized_missing_acoustic_calibration`，signed current 保持零，route-control 同样拒绝。intake v2 模板没有把 TUS transfer 或 acoustic calibration 字段混入身份 sidecar。重复运行 receipt 哈希一致。

默认 Python 的 `kw_only` 导入失败已保留在失败记录中，未修改代码。该 probe 只确认 metadata-to-TUS provenance guard，不提供细胞响应、声学压力或治疗证据。

## 2026-12-29 08:10 UTC · coordination audit 130 与 final machine check 51

`coordination_audit_130/receipt.json` 在 intake-to-TUS provenance probe 记录后重新核对三个窗口，全部通过。`final_machine_check_51/receipt.json` 同时核对 cycle-42 两项独立复算、manifest、原始仓库 tracked diff、格式检查和当前 DN 进程，全部工程检查通过。没有新增真实资料、参数或正式网络仿真，科学边界和模块去留不变。

## 2026-12-29 08:13 UTC · cycle-43 当前目标完成矩阵

依据最新 manifest、三个窗口交接、cycle-42 两项边界收据、coordination audit 130 和 final machine check 51，重建了 `cycle_43/goal_completion_matrix_current_01/receipt.json`。10 项优先级和 22 项交付物的证据路径均存在，独立验证通过。矩阵明确 biological_completion=false、scientific_claims_allowed=false，并保留 Golgi、SCA 亚型、电生理共同轴、TUS 物理标定、动物留出和行为闭环阻断条件。

首次矩阵构建因一个失败记录路径写错而停止，失败记录已保留并修正后复核通过。该过程没有修改模型或原始数据。

## 2026-12-29 08:14 UTC · final machine check 52

`final_machine_check_52/receipt.json` 封存 cycle-43 当前完成矩阵、独立验证、coordination audit 131、cycle-42 边界和跨模块守卫。所有工程检查通过，十项优先级和二十二项交付物的证据路径存在，但 biological_completion 与 scientific_claims_allowed 仍为 false。

## 2026-12-29 08:15 UTC · behavior fail-closed boundary probe

canonical Python 3.10.12 下的 `cycle_43/behavior_boundary_probe_01/` 通过。无行为数据的 D_sham 运行保持 `incomplete=true`、`valid_steps=0`、`generated=false`、`terminal=not_collected`，外部行为事件会被拒绝并要求独立注释流程。重复运行 receipt 哈希一致。

该 probe 只确认行为接口不会伪造结果，行为闭环仍为 Rebuild，未产生肌肉动力学或行为生物学证据。

## 2026-12-29 08:15 UTC · final machine check 53

`final_machine_check_53/receipt.json` 整合行为 fail-closed probe、cycle-43 当前完成矩阵和 coordination audit 132，全部工程检查通过。没有新增真实行为数据、身体动力学或科学主张，行为模块仍为 Rebuild。

## 2026-12-29 08:18 UTC · DOI 元数据完整性审计

对六份三窗口文献报告提取 17 个 DOI。Crossref 成功解析 10 个，7 个因 TLS/SSL 或 HTTP 429 保持未验证。Europe PMC 与 doi.org 重试也受 TLS/SSL 限制。未验证 DOI 没有被判定为错误，也没有用于升级任何证据等级。最终状态见 `cycle_44/doi_metadata_audit_01/final_status.json`。

## 2026-12-29 08:19 UTC · final machine check 54

`final_machine_check_54/receipt.json` 封存 DOI 元数据审计、cycle-43 目标矩阵、行为守卫和 coordination audit 133。第一次机器检查因大小写匹配错误失败，修正后通过，失败记录保留。未验证 DOI 仍明确标为网络限制，未用于证据升级。

## 2026-12-29 08:21 UTC · four-condition canonical smoke

在 canonical Python 3.10.12 下以 5 ms、seed `20261219`、`dt=0.1 ms`、`exchange=0.5 ms` 重跑 H_sham、D_sham、H_TUS、D_TUS。两次独立输出哈希一致，2,576 cells、46,540 registered core edges、TUS block 仅出现在 TUS 条件，四组行为字段均保持缺测状态。

D_sham 与 H_sham 在默认 `SCA_unspecified` 中性状态下的 224 spikes 相同。这只确认中性疾病 profile 没有伪造疾病效应。工程压力 500 Pa 和 gain 1e-5 nS/Pa 是 synthetic plumbing，不能解释为声学剂量或疗效。

## 2026-12-29 08:22 UTC · final machine check 55

`final_machine_check_55/receipt.json` 封存四条件 canonical smoke 和 coordination audit 134，全部工程检查通过。该检查明确 smoke 使用 synthetic pressure/gain，仅用于 runner、TUS block 和中性 disease profile 的工程复核。

## 2026-12-29 08:23 UTC · direct-LCN 双向 synthetic route smoke

单目标 `Lat_E_L` direct-LCN synthetic route control 的 excite/inhibit 配对 probe 通过，signed current 为 +5/−5 pA，均有 sham 对照，5 个 TUS blocks，证据标签保持 `synthetic`，`biological_validation=false`。两次独立输出哈希一致。

该结果只验证双向接口符号和路线合同。它不表示脑内压力、细胞响应、疾病纠正方向或治疗效果。

## 2026-12-29 08:24 UTC · final machine check 56

`final_machine_check_56/receipt.json` 封存四条件 smoke、双向 direct-LCN synthetic route probe 和 coordination audit 135。所有工程检查通过，signed current 方向只保留为 synthetic 接口行为，未升级为声学、细胞或治疗证据。

## 2026-12-29 08:26 UTC · 四路线 synthetic matrix

单目标 direct-LCN、sensory-auditory 和 off-focus route matrix 通过，目标分别为 `Lat_E_L`、`MF_L` 和 `PC_L`。每条路线均保留 synthetic label、sham 对照、single-target field coverage 和 route contrast，重复哈希一致。两次 probe 断言错误均已保留并修正，未发现生产代码问题。

该矩阵只支持路线白名单和工程接口，不支持声学路径归因、direct-cell 作用、疾病机制或疗效结论。

## 2026-12-29 08:27 UTC · final machine check 57

`final_machine_check_57/receipt.json` 封存双向 synthetic route 和四路线 synthetic matrix，coordination audit 136、manifest、原始仓库边界、格式和进程检查全部通过。失败的 probe 断言记录仍保留，未发现生产 route-control 缺陷。

## 2026-12-29 08:28 UTC · cycle-45 目标完成增量

`cycle_45/goal_completion_delta_02/receipt.json` 登记四条件 smoke、双向 TUS 和四路线 matrix 对固定图、时序、路线合同、复现收据和多窗口协调的工程补充证据。独立验证通过，所有 `scientific_upgrade` 明确为 false。

## 2026-12-29 08:29 UTC · final machine check 58

`final_machine_check_58/receipt.json` 封存 cycle-45 goal completion delta 及 coordination audit 137。独立验证确认新增证据均为 engineering_evidence_extended，所有 scientific_upgrade 字段为 false。

## 2026-12-29 08:29 UTC · TUS 文献表字段合同审计

窗口三 TUS 文献表的 11 条 DOI 行均包含完整表格字段、限制说明和证据标签。该审计只验证报告结构，不替代 DOI 原文方法核查，也不提升 TUS 直接作用或疗效证据。

## 2026-12-29 08:30 UTC · final machine check 59

`final_machine_check_59/receipt.json` 封存 TUS 文献表字段合同审计和 coordination audit 138。该结果只确认报告结构完整、限制说明存在和 provenance 一致，不提升原始文献或 TUS 生物学证据。

## 2026-12-29 08:38 UTC · cycle-46 三窗口延续审计与文档合同门

主窗口在不启动正式网络仿真、不修改 canonical manifest、runner、疾病 profile、TUS 核心或原始仓库的前提下，重新调用三个并行窗口做只读延续审计。

- 窗口一收据：`multi_window/window_01_baseline/current_coordination_audit_20261229/receipt.json`。manifest SHA-256 未变，`Golgi_L` 入度仍为 0，健康校准暂缓，cortex-integrated Golgi 继续 `Revise/blocked`。
- 窗口二收据：`multi_window/window_02_sca/current_coordination_audit_20261229/receipt.json`。六候选 grouped receipt 完整，但 compact competition matrix 只显式覆盖四行，缺少 `neutral`、`low_rate_competitor`、`io_intrinsic_competitor` 行，也缺少逐候选的最强竞争解释、可区分观测和否定条件字段。决定为 `Revise`，保留全部 synthetic 结果和 `non_identifiable_under_declared_readouts`。
- 窗口三收据：`multi_window/window_03_tus/current_coordination_audit_20261229/receipt.json`。21 项路线和 fail-closed 检查通过，用户 ZIP 仍只能作为相对 mV 场形状和约 0.48–0.50 MHz 设备先验。压力、温升、个体声场、耳蜗 active-sham 和逐细胞 transfer 仍缺失。
- 主窗口补做 `cycle_46/candidate_claim_contract_audit_01/` 和 `cycle_46/baseline_evidence_contract_audit_01/`。两项首次脚本误判均保留为 `FAILED_ATTEMPT_*`，修正版收据确认竞争矩阵存在文档缺口，基线/Golgi 文献表字段完整但生理匹配仍缺失。

本轮只更新审查材料和 provenance 指针，没有科学升级。全局状态保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。完整回归、历史失败、旧 TUS fraction mismatch 和所有阴性结果均保留。

## 2026-12-29 08:40 UTC · coordination audit 139/140

`coordination_audit_139` 首次运行因窗口一 coordinator-owned decision-status 哈希陈旧而失败，失败收据保留。主窗口只刷新 `window_01_baseline/sha256.json` 中该记录的哈希，未改窗口正文或共享核心。随后 `coordination_audit_140/receipt.json` 和 `independent_recheck.json` 通过，三个窗口、manifest SHA-256、cycle-46 修正版审计和全局边界均一致。历史 TUS fraction mismatch 仍保留为 stale artifact。

## 2026-12-29 08:43 UTC · coordination audit 141 最终指针

最终协调收据 `multi_window/coordination_audit_141/receipt.json` 和 `independent_recheck.json` 通过。三窗口状态、cycle-46 修正版文档合同收据、窗口一哈希刷新记录和全局边界已纳入指针。该收据不改变任何科学去留。

## 2026-12-29 08:46 UTC · final machine check 60/61

`final_machine_check_60` 的首次进程/差异扫描错误地把自身 shell 命令和原始仓库未跟踪文件当成失败，收据保留。修正后的 `final_machine_check_61/receipt.json` 使用 tracked diff、明确保留原始仓库未跟踪材料和真实脚本进程过滤，全部检查通过。原始仓库 tracked diff 为空，未删除其既有未跟踪材料，当前没有 DN 网络仿真或 pytest 进程。

## 2026-12-29 08:47 UTC · coordination audit 143 最终封存

`coordination_audit_143/receipt.json` 与独立复核通过，已纳入 final machine check 61 和 cycle-46 全部修正版收据。此后只保留记录指针，不再启动新的科研计算。

## 2026-12-29 08:49 UTC · 竞争机制矩阵隔离修订候选

针对窗口二发现的文档缺口，主窗口在 `cycle_46/competition_matrix_revision_candidate_01/` 生成六候选结构化矩阵候选版，并通过 `verify_candidate_matrix.py` 与独立复算。候选版补齐 `neutral`、`low_rate_competitor`、`io_intrinsic_competitor` 行，以及最强竞争解释、可区分观测和否定条件列。没有新增 canonical 参数，没有改原矩阵，没有启动仿真。模块仍为 `Revise_pending_main_acceptance`，证据等级不变。

## 2026-12-29 09:13 UTC · cycle-46 候选矩阵同行复审完成

窗口二在候选文本哈希刷新后重新运行逐行同行复审。`cycle_46/competition_matrix_revision_candidate_01/competing_mechanism_matrix_revised_candidate.md` 的 SHA-256 为 `2b3effa1b7d2984e1f8ef417e486966c50d0ce44446086dbc649de4dc56fc378`，与候选自身 `receipt.json`、`independent_recompute.json` 及窗口二 peer-review 收据一致。六候选、七列、证据标签、PC 抑制路径语义和全局边界检查通过。

peer-review 状态为 `PASS_WITH_DESIGN_FIELD_QUALIFIER`。可证伪预测、可区分观测和否定条件仍是研究设计字段，不是仿真或动物观察结果。该候选只作为隔离文档候选接受，模块保持 `Revise_pending_main_acceptance`，不覆盖原矩阵，不激活 `SCA_unspecified` profile，不启动网络仿真。

全局状态继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 09:15 UTC · coordination audit 146 与 final machine check 62

`multi_window/coordination_audit_146/receipt.json` 和 `independent_recheck.json` 通过。三个窗口当前审计、候选矩阵收据、窗口二逐行 peer review、manifest SHA-256、原始仓库 tracked diff 和进程扫描均一致。首次进程扫描把自身 shell 文本误识别为仿真进程，失败记录保存在 `coordination_audit_146/FAILED_ATTEMPT_self_shell_process_match.md`，修正后通过。

`final_machine_check_62/receipt.json` 全部工程检查通过。另一次脚本变量遗漏失败记录保存在 `final_machine_check_62/FAILED_ATTEMPT_missing_out_variable.md`。本轮仍未启动正式网络仿真，也没有科学升级。

## 2026-12-29 09:18 UTC · provenance hash refresh and coordination audit 147

主窗口发现窗口一 coordinator-owned `sha256.json` 在主记录追加后仍指向旧的 `decision_status` 哈希，已只刷新该哈希并封存 `multi_window/window_01_baseline/window01_sha_refresh_20261229_0916/receipt.json`。随后 `coordination_audit_147` 重查三个窗口的 sha256 文件、候选矩阵输入哈希、peer review、manifest 和进程状态，独立复核通过。`final_machine_check_63` 全部工程检查通过。

该修复只涉及 provenance 记录，不修改窗口源文件或 canonical 核心，不产生科学升级。

## 2026-12-29 09:19 UTC · final provenance audit 148 / machine check 64

窗口一哈希刷新后，`coordination_audit_148` 和 `final_machine_check_64` 通过。三个窗口的当前收据、sha256 文件、候选矩阵和窗口二 peer review 一致，未发现正式网络仿真进程。该检查仍只提供工程 provenance，不提升科学证据等级。

## 2026-12-29 09:22 UTC · cycle-47 机制可辨识性端点审计

主窗口在隔离目录 `cycle_47/mechanism_identifiability_endpoint_audit_01/` 对已封存的六候选 grouped receipt 做了独立距离复算。六候选、20 个 seed 行、四个群体和四项静态指标均通过结构检查。最近的一对是 `pc_loss_only` 与 `pc_loss_local_compensation`，pooled z-L2 距离为 0.854566，raw L1 距离为 0.147478。该事后工程审计继续支持 `non_identifiable_under_declared_readouts`，没有选择疾病机制、拟合参数或启动仿真。

最小补充观测仍是 PC-evoked IPSC、局部 IPSC/阻断、F-I/输入电阻/AHP/反跳、PC/MF/IO 共同时间轴和动物级留出 spike train。

## 2026-12-29 11:42 UTC · cycle-48 TUS 路线对比与 seed 敏感性审计

主窗口在隔离目录 `cycle_48/tus_route_contrast_audit_01/` 只读复算五个 seed 的 TUS route-control 收据。所有路线保持固定图、sham 对照、边界和 active-fraction 合同。相对 sham 的 spike 变化为 direct-LCN `[2,4,4,2,1]`、sensory-auditory `[0,-2,0,0,20]`、off-focus `[0,-2,-1,2,0]`。sensory 路线的单个 +20 seed 使其 SD 达到 9.209，显示当前 synthetic route contrast 具有明显 seed 敏感性。

`active_time_fraction` 复算为 0.5。历史兼容字段 `tus_active_fraction=20.0` 是 block 计数，不是 0–1 fraction。target coverage 仍是 representative-target-only。TUS 模块保持 `Revise / synthetic-only`，没有剂量或疗效推断。

## 2026-12-29 11:45 UTC · cycle-49 选定单元回归

在 canonical Python 3.10.12、`PYTHONPATH=src` 下运行 14 个 full-network/TUS 相关单元测试文件，共 378 项通过，0 项失败。第一次运行因未设置 `PYTHONPATH` 在收集阶段失败，失败记录位于 `cycle_49/selected_unit_regression_01/FAILED_ATTEMPT_missing_pythonpath.md`。

该回归只验证实现合同和边界守卫，不提升健康生理、SCA、TUS 或行为证据等级。

## 2026-12-29 11:49 UTC · cycle-50 full-network/TUS 全量相关回归

在 canonical Python 3.10.12、`PYTHONPATH=src` 下运行 103 个 full-network/TUS 单元与回归测试文件，共 2678 项通过，0 项失败，耗时 146.87 秒。该结果只强化工程实现和边界守卫的回归证据，不提升健康生理、SCA、TUS 或行为证据等级。

## 2026-12-29 11:53 UTC · cycle-51 当前目标完成矩阵

生成 `cycle_51/current_goal_completion_matrix_02/`，逐项重查十项优先级和二十二项交付物。所有证据路径均存在，工程矩阵通过，但 `scientific_completion=false`、`scientific_claims_allowed=false` 保持不变。第一次脚本把关闭科学主张的布尔值误判为失败，失败记录已保留，修正后独立复核通过。

## 2026-12-29 12:39 UTC · cycle-52 公开文献与开放数据审查整合

主窗口读取并核对 `cycle_52/open_literature_and_data_audit_01/REPORT_zh.md`、`receipt.json`、`verification.json` 和参数准入矩阵。该轮通过 Europe PMC、PubMed/PMC、DANDI、Dryad 和 GitHub 的可复现检索，没有找到可直接用于当前课题的八月龄小鼠外侧核、已确认细胞身份且可下载 spike/EPSC/IPSC 原始数据。Uusisaari et al.（DOI 10.1007/s12311-009-0137-1）仅作为 P20–28 小鼠外侧核细胞异质性和读出设计先验；Mayoral-Palarz et al.（DOI 10.1242/dmm.049514）的 34 周 SCA3 DCN ISI-CV 与频率仅作为近龄 SCA3 输出范围参考，不能激活 `SCA_unspecified` 或映射到 Lat_E/Lat_I。Pichler、Zhang & Linden、McKay 的突触和内在机制结果支持保留共同时间轴、EPSC/IPSC replay、同步/暂停和 rebound 设计，但不能提供当前八月龄小鼠外侧核参数。TUS 文献支持保留 direct、sensory/auditory、off-focus 和 thermal 竞争路线，仍不能提供当前目标层脑内压力、温升、个体声场或逐细胞 transfer。

本轮未修改 canonical manifest、runner、疾病 profile、TUS 核心或原始仓库，未新增真实样本、动物或生物学验证。模块去留不变：reduced scaffold Keep；DN M0/M1/M2 Keep 且 `selected_model=null`；Golgi 上游 Revise/blocked；PC→Lat_E 抑制减少 Revise/hypothesis-only；`SCA_unspecified` Stop pending subtype-matched data；direct-LCN TUS Revise/synthetic-only；TUS 剂量/疗效 Stop；sensory/off-focus/thermal/sham Keep as competitor controls；EPSC/IPSC replay Keep as data interface；行为闭环 Rebuild。开放数据审查的完整证据、失败检索和哈希位于 `cycle_52/open_literature_and_data_audit_01/`。

## 2026-12-29 12:41 UTC · cycle-52 三窗口交接与主窗口 machine check

三个并行窗口已提交 cycle-52 交接文件：`multi_window/handoff/window_01_to_main_cycle52.md`、`window_02_to_main_cycle52.md`、`window_03_to_main_cycle52.md`。窗口一复核 `Golgi_L` 入度为 0，未自动补入 MF→Golgi 或 Granule→Golgi，`test_golgi_contract.py` 与 `test_projection_identity.py` 共 16 项通过。窗口二复核 Mayoral-Palarz 等公开资料不能激活 `SCA_unspecified`，PC→Lat_E 抑制减少仍是 hypothesis-only，静态机制交换仍不可唯一辨识。窗口三独立复跑四路线 isolated checks、independent recompute 和 acoustic calibration gate，修正一次缺少仓库根目录的 `PYTHONPATH` 后通过；失败命令和修正记录保留在 `multi_window/window_03_tus/FAILED_ATTEMPT_cycle52_transfer_gate_pythonpath.md`。

主窗口生成并通过 `cycle_52/main_integration_machine_check_01/receipt.json`（status `PASS`）。检查确认 manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，三窗口收据齐全，全局边界锁定，cycle-52 报告与四份主审查记录已更新，没有活动的正式 DN/TUS/pytest 进程，原始仓库 tracked diff 为空。原始仓库中的既有未跟踪目录未被删除或覆盖。该 machine check 只证明 provenance 和工程边界，不提升任何生物学证据等级。

## 2026-12-29 12:42 UTC · machine check receipt refresh

在三窗口交接记录全部写入后，重新运行 `cycle_52/main_integration_machine_check_01/run_check.py`。`receipt.json` status 仍为 `PASS`，manifest SHA-256、三窗口收据数、全局边界和无正式仿真进程检查均通过。该刷新只更新 machine-check 收据和哈希，不改核心代码或科学决定。

## 2026-12-29 12:44 UTC · cycle-53 参数准入独立复核

主窗口在 canonical Python 3.10.12 下独立复跑 `verify_public_neighbor_screening.py`、`verify_tus_competitor_matrix.py` 和 `verify_parameter_status_report.py`。公开邻近数据方向筛选、TUS 合成竞争矩阵和参数状态报告全部通过固定图、收据重算、哨兵复跑、模式合同和零真实样本边界检查。首次直接使用系统 Python 的 dataclass 兼容性失败已记录，改用 `scripts/run_canonical_python.sh` 后通过。

初版 cycle-53 汇总收据因错误地把预期安全条件 `scientific_upgrade=false` 纳入全真判断而标为 FAIL，原始收据和失败记录保留；修正版 `cycle_53/parameter_admission_reaudit_01/receipt_corrected.json` status=`PASS`。本轮确认合成 SCA3-like profile、公开邻近数据和 synthetic TUS transfer 没有进入正式疾病或 TUS 参数准入，未修改核心代码，未改变科学去留或全局边界。

## 2026-12-29 12:45 UTC · cycle-53 主窗口整合 machine check

`cycle_53/main_integration_machine_check_02/receipt.json` status=`PASS`。检查覆盖 cycle-52 报告和收据、cycle-53 corrected receipt、三个窗口 cycle-52 交接、四份主审查记录、manifest SHA-256、全局边界、核心文件时间顺序、原始仓库 tracked diff 和正式 domain 进程。初次进程扫描把当前 `tee` 自身误识别为活动进程，失败记录保留；修正版排除该审计输出进程后通过。没有启动正式网络仿真，未修改核心模型。

## 2026-12-29 12:51 UTC · cycle-53 核心边界静态扫描

对 canonical manifest、`disease.py`、`mechanism_profiles.py` 和 `tus_bidirectional.py` 做了只读静态边界扫描。修正覆盖范围后，`receipt_corrected.json` status=`PASS`：manifest 仍为 `SCA_unspecified`，D_sham/D_TUS 没有参数覆盖，direct-LCN pressure 和细胞 transfer 仍 pending，sensory/off-focus 路线保持 pending，TUS 结果默认 `biological_validation=false`，SCA3-like/SCA1 构造器仅能通过显式 hypothesis/competitor 路径，不能自动激活。初版扫描遗漏 `mechanism_profiles.py` 的失败记录保留。主窗口 machine check 已纳入该 corrected receipt 并继续通过。

## 2026-12-29 12:53 UTC · cycle-54 fail-closed 故障注入与参数合同审查

运行 `audit_subtype_intake.py` 和 `audit_calibration_contract.py`。subtype intake 的 23 个故障变体（包括未核实 SCA3、证据升级、激活标志、数据泄漏、错误单位、错误来源和错误核团）全部被拒绝，且没有自动激活或 biological validation。参数合同检查了 PC 因子端点和越界、布尔值、动物级拟合单位、五个竞争机制和 TUS gain 不虚构上限，全部通过。`cycle_54/fail_closed_fault_injection_01/receipt.json` status=`PASS`。这只证明工程 fail-closed 和参数合同，不构成疾病或 TUS 生物学验证。

## 2026-12-29 12:55 UTC · cycle-55 `SCA_unspecified` 中性条件等价性审查

为排除默认疾病条件暗含病理效应，使用 3 个 seed 对 H_sham、D_sham、H_TUS、D_TUS 做同图同参数比较。未提供显式 hypothesis 时，D 条件均为 `unparameterized_neutral`。H_sham 与 D_sham、H_TUS 与 D_TUS 的 spike hash、spike count 和 Lat_E、Lat_I_local、Lat_I_NO、IO 四项终点均完全一致，边界字段仍为零真实样本、零动物和 `biological_validation=false`。该结果只证明默认 profile 不会偷偷制造疾病表型，不代表真实 SCA 与健康等价。

## 2026-12-29 12:58 UTC · cycle-56 PC 内在起搏时间结构缺口

只读源码审查确认 `PC_L` 使用确定性 conductance-LIF，`oscillator_gain_pA=0`，当前 intrinsic override 没有噪声、适应或 spike-jitter 字段，PC-loss profile 只修改 PC→Lat_E/Lat_I 有效通路权重。已保存的 Mayoral-Palarz 2022 PMC 原文（DOI `10.1242/dmm.049514`）报告 SCA3 小鼠 PC 不规则放电，且 intrinsic pacemaking 与 synaptic input 均有贡献。由此登记新的重大阻断：**PC 内在起搏/时间结构模块 Rebuild / blocked pending PC spike data**。没有把无数据约束的噪声参数加入核心模型。初版文献关键词扫描误报失败，修正版 `cycle_56/pc_intrinsic_timing_gap_audit_01/receipt_corrected.json` 通过，全部失败记录保留。

## 2026-12-29 13:01 UTC · cycle-57 PC intrinsic timing 隔离候选

在隔离目录构建 OU-current PC LIF 候选，不接入 canonical network。使用当前 PC_L 膜参数，`noise_sigma=0` 时 3 个 seed 完全规则（rate 62.4 Hz，ISI-CV/CV2 近 0）；加入 25–100 pA OU 电流后可产生可重复的 ISI-CV/CV2 波动，100 pA 时 ISI-CV 约 0.182–0.220。参数网格显示 100 pA/10 ms 与 125 pA/5 ms 能产生相近的 rate/CV/CV2，说明单一放电指标不能辨识 intrinsic timing 参数。候选只证明工程可行性，不选择 SCA 参数、不接入主模型，PC timing 继续 Rebuild/blocked。初次可辨识性脚本语法错误已保留并修正。

## 2026-12-29 13:02 UTC · cycle-57 主窗口收据整合

主窗口 machine check 纳入 cycle-57 PC timing 候选收据后通过。初次 pointer 读取路径误写为 `checks.checks.status`，产生 KeyError，失败记录保留；修正为 `checks.status` 后重新通过。该过程只更新审计脚本和收据指针，不改变模型代码或 PC timing 的 Rebuild/blocked 决定。

## 2026-12-29 13:05 UTC · cycle-58 DN intrinsic rebound/AHP 缺口

源码审查确认 canonical `Lat_E_L`、`Lat_I_local_L` 和 `Lat_I_NO_L` 都是确定性 conductance-LIF，没有 AHP、Ca²⁺、适应或 rebound state，放电后只做阈值复位和不应期。仓库旧 NEST/AdEx 分支有独立 `rebound_response`、`I_AHP` 和 `Ca_real` 接口，但它使用另一套 Normal V2 骨架，不能证明当前 reduced full-network 能模拟 rebound。McKay et al. 2005（DOI 10.1523/JNEUROSCI.3523-04.2005）支持 PC Kv1 状态改变 DCN rebound timing。新增决定：DN intrinsic rebound/AHP/Ca **Rebuild / blocked pending same-age DN physiology and integration validation**。未修改核心代码。

## 2026-12-29 13:07 UTC · cycle-59 突触受体与共同时间轴缺口

canonical pathway 端口核对后确认全部使用通用 `EX/IN/SLOW/LATIN`，同时保留通用 alpha/短时程释放字段。`CommonSynapticTimeAxis`、EPSC/IPSC replay 和 runner 接口已经存在，但 AMPA/NMDA、GABA/Gly 受体亚型没有成为 canonical pathway 的独立动力学，实测共同时间轴也没有成为默认 MF→DN、PC→DN 或局部抑制输入。结合 Zhang & Linden 2006、Pichler 2003 的受体和同步性证据，新增决定：canonical EPSC/IPSC receptor-specific dynamics and common-axis replay **Revise / blocked pending same-window measured EPSC/IPSC integration**。初版扫描字段错误已保留，修正版收据通过。

## 2026-12-29 13:09 UTC · cycle-60 当前模块去留矩阵

主窗口在 `cycle_60/current_module_decision_matrix_01/` 生成当前模块去留矩阵，并保存 `REPORT_zh.md`、`receipt.json`、`SHA256SUMS` 和构建脚本。矩阵逐项给出 Keep、Revise、Rebuild、Stop 或带恢复条件的暂缓状态，所有行均有证据路径，且 `global_boundary_locked=true`、`scientific_completion=false`、`claim_boundary` 明确禁止生物学完成性表述。

当前决定为：reduced scaffold **Keep**；DN M0/M1/M2 **Keep, selected_model=null**；Golgi 上游 **Revise / blocked**；PC→Lat_E 抑制减少 **Revise / hypothesis-only**；PC intrinsic timing **Rebuild / blocked**；DN intrinsic rebound/AHP/Ca **Rebuild / blocked**；canonical EPSC/IPSC 受体动力学与共同时间轴 **Revise / blocked**；`SCA_unspecified` profile **Stop pending subtype-matched data**；TUS 路线合同 **Keep as engineering competitors**；TUS acoustic calibration/direct transfer **Revise / synthetic-only**；TUS route identifiability **Rebuild**；TUS dose/efficacy **Stop**；behavior closed loop **Rebuild**。

该矩阵只整理既有审查证据和恢复条件，没有修改 manifest、runner、疾病 profile、TUS 核心或原始数据，没有启动正式网络仿真，也没有把公开邻近数据、合成 transfer 或工程 smoke 提升为真实生物学证据。全局边界继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 13:14 UTC · cycle-61 主窗口整合 machine check

主窗口将 cycle-60 当前模块去留矩阵及四份更新后的主记录纳入 `cycle_61/main_integration_machine_check_03/receipt.json`。修正一次脚本预期哈希书写错误后，manifest SHA-256、cycle-52 至 cycle-60 收据、三个窗口 cycle-52 交接、四份主记录中的全局边界、核心文件时间顺序、原始仓库 tracked diff 和正式 domain 进程检查全部通过，状态为 `PASS`。

初次检查失败记录保存在同目录 `FAILED_ATTEMPT_initial_hash_and_process_scan.md`。失败期间发现的隔离 pytest 进程未被终止，随后安全结束。该 machine check 仍只证明工程 provenance 和边界一致性，不提升健康生理、SCA、TUS 或行为的生物学证据等级。全局边界继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 13:22 UTC · cycle-53 三窗口交接与协调审计 155

三个并行窗口完成 cycle-53 隔离审查，主窗口已读取各自交接、receipt、输入哈希、失败记录和测试结果，并生成 `multi_window/coordination_audit_155/receipt.json`，状态为 `PASS`。三窗口交接中的 manifest SHA-256 已统一核对为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

窗口一完成架构、Golgi gate、DN M0/M1/M2 层级和共同 EPSC/IPSC 时间轴复核。架构仍为 22 个群体、50 条声明通路、70,876 条生成边；`Golgi_L` 入度仍为 0，未自动补入 MF→Golgi 或 Granule→Golgi。共同时间轴可绑定目标 `Lat_E_L` 单元并保持 EPSC/IPSC 分离，但 `pathway_assignment=null`，不能从受体标签推断 PC、MF 或局部抑制来源。M0/M1/M2 继续是工程候选，`selected_model=null`。窗口一首次系统 Python 3.9 失败已保留，canonical Python 3.10 重跑通过。

窗口二对六候选竞争机制做结构化补齐和独立重算，六候选×3 seed 共 18 行，固定 2,576 单元。`pc_loss_only` 与 `pc_loss_local_compensation` 仍不能由 firing rate、CV2、ISI-CV 和长暂停单独区分，`low_rate_competitor` 在不改变 PC 轴时也能产生低率方向。机制/回放相关测试 249 项通过，动物级 cohort/holdout/conditional 测试 206 项通过。竞争矩阵继续 **Revise**，PC→Lat_E 抑制减少继续 **Revise / hypothesis-only**，`SCA_unspecified` 继续 **Stop pending subtype-matched data**。

窗口三完成 isolated route、independent recompute、acoustic calibration gate 和路线可辨识性复核。sham、direct、sensory、off-focus 路线的工程门通过，当前 synthetic seed 下三对非 sham 路线的六群体读出不完全相同，但这不等于生物学 direct、sensory、off-focus 或热机制可辨识。声学压力、温升、个体声场、active auditory sham、逐细胞 transfer 和动物级留出仍缺失。路线合同 **Keep**，synthetic transfer fixture 仅 **Keep for tests**，声学标定/direct transfer **Revise / blocked**，route identifiability **Rebuild**，TUS dose/efficacy **Stop**。

协调审计初次字段假设失败、窗口一 pytest 路径假设失败、窗口二/三交接哈希错写和 schema 检查错写均已保留在 `coordination_audit_155/FAILED_ATTEMPT_*.md` 及对应窗口失败记录中。修正版审计确认没有共享核心修改、没有活动正式 domain 进程、原始仓库 tracked diff 为空。该轮只强化工程 provenance 和不可辨识性负结果，不升级健康生理、SCA 机制、TUS 剂量/疗效或行为闭环证据。

## 2026-12-29 13:24 UTC · cycle-63 行为闭环最小审查

主窗口在 `cycle_63/behavior_closed_loop_gap_audit_01/` 对 `behavior.py`、`body.py`、`motor.py` 和 `runner.py` 做了独立代码路径审查，并运行行为、motor clock、beam 和 beam agreement 聚焦单元测试，全部通过。代码检查确认 `behavior_events` 只是外部注释输入，runner 对其 fail-closed 并保持默认 `BehaviorMetrics` 的 `incomplete=true`、`valid_steps=0`；`body.py` 只汇总已注册的相机轨迹，`motor.py` 只输出电机单元 spike blocks，没有由神经输出生成身体动力学、落脚接触或运动学轨迹。

因此行为闭环继续 **Rebuild / engineering_interface_only**。恢复条件是预注册平衡木终点和试次身份、神经输出到身体动力学的显式映射、独立动物级神经-行为留出，以及肌力、疲劳、学习和疾病严重程度混杂控制。首次静态检查误把 runner 必须直接导入 `summarize_behavior` 当作条件，失败记录保存在同目录，修正后 receipt status=`PASS`。该审查不含动物行为数据，不升级行为改善或因果闭环证据。

## 2026-12-29 13:27 UTC · cycle-65 突触导入准备度与受体边界审查

主窗口在 `cycle_65/synaptic_import_readiness_audit_01/` 独立核对 `synaptic.py`、`synaptic_replay.py`、`replay.py` 和 canonical manifest，并运行 `test_synaptic_timing.py`、`test_synaptic_replay.py`、`test_clamp_quality.py`、`test_projection_identity.py` 聚焦回归。审查确认事件导入只接受通用 `EPSC/IPSC` 标签，保留共同时间轴、样本身份、clamp quality 和动物级分割守卫，不从受体标签推断 PC、MF、攀缘纤维或局部抑制来源。`CommonSynapticDrive` 的 `pathway_assignment` 保持显式 null，公开邻近数据仍 metadata-only，canonical pathway 未声明 AMPA/NMDA/GABA/Gly 的独立默认动力学。

模块决定继续为 **Revise / blocked**，证据等级为 engineering data-interface only。恢复条件是同窗口 EPSC/IPSC 波形与受体成分、已验证 PC/MF/局部投射身份、共享采集时钟、动物级留出以及受体特异的独立拟合与预测。首次输出变量错误和两次静态匹配器错误均保留在同目录失败记录，修正后 receipt status=`PASS`。本轮没有真实突触数据、没有修改核心代码，不升级任何 SCA 或 TUS 机制结论。

## 2026-12-29 13:29 UTC · cycle-67 模块去留矩阵刷新

主窗口根据 cycle-53 三窗口交接、cycle-60 原矩阵、cycle-63 行为闭环审查和 cycle-65 突触导入审查，生成 `cycle_67/current_module_decision_matrix_02/`。13 个核心模块均有 Keep、Revise、Rebuild 或 Stop 决定、证据路径和恢复条件，矩阵 `status=PASS`，但 `scientific_completion=false`，不允许生物学完成性表述。

新增证据只改变证据索引和工程边界说明，没有解除任何阻断。健康 scaffold Keep；DN M0/M1/M2 Keep 且 `selected_model=null`；Golgi Revise/blocked；PC→Lat_E 抑制减少 Revise/hypothesis-only；PC intrinsic timing 和 DN rebound/AHP/Ca Rebuild/blocked；canonical EPSC/IPSC receptor dynamics Revise/blocked；`SCA_unspecified` Stop pending subtype-matched data；TUS route contracts Keep as engineering competitors；direct transfer/声学标定 Revise/synthetic-only；route identifiability Rebuild；TUS dose/efficacy Stop；behavior closed loop Rebuild。

初次矩阵因历史证据路径误写失败，失败记录已保留并修正为 cycle-27 的 DN 层级收据。全局边界继续为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 13:30 UTC · cycle-68 主窗口最终工程封存检查

`cycle_68/main_integration_machine_check_07/receipt.json` status=`PASS`。检查覆盖 cycle-67 模块矩阵、cycle-66 突触审查整合、cycle-63 行为审查、cycle-53 三窗口交接与 coordination audit 155、manifest SHA-256、四份主记录、核心文件时间顺序、原始仓库 tracked diff 和活动进程。所有工程检查通过，`scientific_claims_allowed=false`，全局边界继续锁定。

本次封存不表示科学问题已解决。PC→DN 抑制减少仍是 hypothesis-only，具体 SCA profile、受体特异突触动力学、PC intrinsic timing、DN rebound/AHP/Ca、TUS 声学剂量/直接 transfer、路线生物学可辨识性和行为闭环均保留相应阻断条件。所有失败命令、哈希错写、字段假设错误和负结果继续保留。

## 2026-12-29 13:32 UTC · cycle-69 参数准入与中性边界复核

主窗口在 `cycle_69/parameter_gate_recheck_01/` 独立复核参数状态报告、校准合同和 canonical manifest。参数状态报告独立重算通过，所有参数行仍标记为 `engineering_anchor_only`、`calibration_interface_only` 或 `synthetic_probe_only`；TUS signed current 行明确为 synthetic probe，未转为治疗剂量。`test_calibration_contract.py` 通过，manifest 仍为 `SCA_unspecified`、零真实样本、零动物和 `biological_validation=false`。

本轮没有拟合新参数、没有激活疾病 profile、没有改变 TUS route 或启动正式网络仿真。模块决定不变，参数只有在年龄/亚型匹配的 PC/DN 数据、声学标定和动物级留出可用后才可升级。

## 2026-12-29 13:32 UTC · cycle-70 参数门与主窗口封存检查

`cycle_70/main_integration_machine_check_08/receipt.json` status=`PASS`。本轮纳入 cycle-69 参数门复核、cycle-67 最新矩阵、cycle-63 行为审查、cycle-65 突触审查、cycle-53 三窗口交接和 coordination audit 155。manifest SHA-256、全局边界、核心文件未被后续修改、原始仓库 tracked diff 和活动进程检查全部通过。

参数状态仍是工程锚点、校准接口或 synthetic probe，未激活具体 SCA 亚型，也未把 signed TUS current 转为脑内剂量。该封存只证明 provenance 和 fail-closed 工程条件，不表示健康生理、SCA 机制、TUS 疗效或行为闭环完成。

## 2026-12-29 13:53 UTC · cycle-71 当前工作树全量相关回归

在 canonical Python 环境中，从当前工作树重新收集 133 个 full-network、DN-TUS、TUS、calibration、mechanism、synaptic replay 和 projection identity 相关测试文件。共 2,838 项通过，0 项失败，0 项跳过，耗时 209.69 秒。完整测试清单、stdout、退出码和哈希保存在 `cycle_71/current_tree_full_regression_01/`。

该回归只验证实现合同、数值守卫、来源准入、路线控制和数据分割接口。`scientific_upgrade=false`、`simulation_started=false`，不会提升健康生理、SCA 病理、TUS 细胞 transfer、声学剂量、疗效或行为证据。

## 2026-12-29 13:54 UTC · cycle-72 主窗口回归封存

`cycle_72/main_integration_machine_check_09/receipt.json` status=`PASS`。当前工作树全量相关回归的 2,838 项结果、cycle-67 模块矩阵、cycle-53 三窗口交接、coordination audit 155、manifest、四份主记录、核心文件时间顺序、原始仓库 tracked diff 和进程状态均通过核对。

回归结果仍属于工程验证。健康生理、SCA 机制、TUS 细胞 transfer、声学剂量、疗效和行为闭环的科学证据等级没有提高。

## 2026-12-29 14:03 UTC · cycle-73 时间步审查与三窗口协调审计 157

- `cycle_73/model_hierarchy_timestep_recheck_02/receipt.json` 已通过 M0/M1/M2 在 0.1、0.05 和 0.025 ms 下的数值稳定性门。最大差异均在预声明工程容差内。该结果只支持合成输出的数值稳定性，不能用于生物学模型选择，`selected_model=null` 保持不变。
- 三窗口 cycle-53 交接已在 `multi_window/coordination_audit_157/receipt.json` 通过独立核对。manifest SHA-256 为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，所有窗口证据等级仍为 engineering 或 engineering_synthetic_only。
- 窗口一继续报告 `Golgi_L` 入度为 0，common-axis 的 `pathway_assignment` 仍为空。窗口二继续保留 PC-loss、局部补偿、内在兴奋性、低率和 IO 竞争，静态读出不可唯一归因。窗口三继续保留四路线软件门，声学压力、温升、个体场和逐细胞 transfer 缺失。
- 初次协调审计因错误寻找顶层 `passed` 字段而失败，记录于 `multi_window/coordination_audit_156/FAILED_ATTEMPT_common_axis_pass_field.md`。修正版审计已通过，schema 元数据修正记录于 `coordination_audit_157/FAILED_ATTEMPT_schema_literal.md`。
- 未修改 manifest、runner、疾病 profile、TUS 核心或原始仓库，未启动正式网络仿真。全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。

## 2026-12-29 14:05 UTC · cycle-74 主窗口整合封存

`cycle_74/main_integration_machine_check_10/receipt.json` status=`PASS`。四份主记录、coordination audit 157、cycle-73 时间步收据、manifest SHA-256、核心文件时间顺序、原始仓库 tracked diff 和活动 domain 进程均通过核对。该检查确认本轮只更新了审计和记录材料，未修改核心模型或启动正式网络仿真。全局边界及所有 Keep/Revise/Rebuild/Stop 决定不变。

## 2026-12-29 14:10 UTC · cycle-75 DN intrinsic rebound/AHP 隔离候选

在 `cycle_75/dn_intrinsic_rebound_candidate_01/` 构建了不接入 canonical manifest 的最小候选。模型加入 AHP 状态变量和超极化激活 rebound 状态，使用 canonical Lat_E 被动参数作为工程锚点，候选状态参数全部标记为 candidate-only。

- LIF、AHP-only 和 AHP+rebound 三种状态均有限、可重复，0.1/0.05/0.025 ms 读出稳定。
- 独立文件哈希、边界和 manifest 复核通过，故障注入通过。
- 网格搜索找到不同 `g_rebound_ns` 与 `tau_rebound_ms` 组合在四项静态读出上完全相同，确认当前读出不能辨识 rebound 参数。
- 文献 DOI `10.1523/JNEUROSCI.3523-04.2005` 和 `10.1113/JP274598` 只用于机制方向和实验设计依据，没有进行数值转移。

该候选没有修改核心源码、manifest、疾病 profile 或 TUS 模块，没有新增真实样本。DN intrinsic rebound/AHP/Ca 继续 **Rebuild / blocked pending same-age DN physiology and integration validation**。

## 2026-12-29 14:11 UTC · cycle-76 候选整合检查

`cycle_76/main_integration_machine_check_11/receipt.json` status=`PASS`。cycle-75 DN intrinsic rebound/AHP 候选的收据、独立复算、故障注入、图件、manifest 哈希和四份主记录边界均通过核对。候选仍未进入 canonical manifest，未启动正式网络仿真，DN rebound/AHP/Ca 模块继续 Rebuild/blocked。

## 2026-12-29 14:13 UTC · cycle-77 目标完成矩阵刷新

`cycle_77/current_goal_completion_matrix_03/independent_verification.json` status=`PASS`。矩阵纳入 cycle-73 数值稳定性、cycle-75 DN rebound 隔离候选和 cycle-76 整合检查。十项优先级和二十二项交付物都有工程证据路径，但 `scientific_completion=false`、`scientific_claims_allowed=false` 保持不变。DN rebound 候选的参数不可辨识性被纳入参数和竞争机制限制。

## 2026-12-29 14:15 UTC · cycle-78 DN rebound 候选四状态交换

在隔离目录 `cycle_78/rebound_mechanism_exchange_probe_02/` 运行 DD、UD、DU、UU 四状态交换。所有状态使用同一时间步和观察窗口，交换闭合误差为 0。突触输入、内在候选和交互项均可由收据复算。

该探针显示突触状态主要改变抑制期放电和 rebound latency，内在状态主要改变 baseline/recovery rate，同时存在读出特异的非线性交互。初次收据把数值零误判为失败，失败记录已保留并修正。结果属于 candidate-only synthetic engineering，不改变 PC-loss、SCA profile 或 TUS 去留。

## 2026-12-29 14:15 UTC · cycle-79 四状态候选封存

`cycle_79/main_integration_machine_check_12/receipt.json` status=`PASS`。cycle-78 四状态候选交换、独立复算、闭合误差、manifest 和进程状态均通过核对。该封存只确认 candidate-only 工程接口，未改变任何 canonical 模块或科学证据等级。

## 2026-12-29 14:16 UTC · cycle-80 目标矩阵刷新

`cycle_80/current_goal_completion_matrix_04/independent_verification.json` status=`PASS`。矩阵加入 cycle-78 四状态候选交换和 cycle-79 主窗口封存。工程证据索引完整，科学完成度继续为 false，所有科学主张门保持关闭。

## 2026-12-29 14:21 UTC · cycle-81 全网络数值敏感性与 cycle-82 主窗口封存

主窗口读取 `cycle_81/full_network_numerical_audit_01.json` 及其独立复核 `full_network_numerical_audit_01_recheck/independent_recheck.json`。固定图、同一时间步内 H/D 等价性、PRF/占空比账本和有限值检查通过。不同时间步下全网络尖峰总数为 H_sham 1548、1539、1540，H_TUS 1550、1542、1543，D 条件与相应 H 条件一致。跨步长尖峰相对范围约 0.52%–0.58%，delivered alpha area 相对范围约 0.25%–0.53%。原始运行未在查看结果前冻结全网络尖峰收敛阈值，因此该结果只登记为 `diagnostic_requires_predeclared_full_network_convergence_gate`，不能写成全网络数值稳定性已通过。

主窗口在 `cycle_82/full_network_convergence_gate_v1/gate.json` 冻结未来运行使用的工程门。未来三种时间步必须同时满足固定图计数一致、同时间步 H/D 完全一致、尖峰相对范围不超过 1%、alpha area 相对范围不超过 1%、包络账本精确一致和所有值有限。该门明确不追溯适用于 cycle-81，避免事后放宽或选择判据。它只属于数值工程门，不提供生物学证据。

`cycle_82/main_integration_machine_check_13/receipt.json` 独立检查通过。检查覆盖 manifest SHA-256、三窗口 cycle-53 交接、coordination audit 157、cycle-81 收据、未来收敛门、全局边界、原始仓库 tracked diff 和活动领域进程。第一次进程扫描误把 `find` 文件扫描命令识别为领域进程，失败记录保存在 `FAILED_ATTEMPT_process_scan_false_positive.md`，收紧匹配条件后重跑通过。没有修改 canonical manifest、runner、疾病 profile、TUS 核心、原始数据或历史结果，也没有启动正式网络仿真。

全局状态继续保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。模块去留不变。reduced scaffold 为 Keep as engineering base，DN M0/M1/M2 为 Keep 且 `selected_model=null`，Golgi 上游为 Revise/blocked，PC→Lat_E 抑制减少为 Revise/hypothesis-only，SCA profile 为 Stop pending subtype-matched data，TUS 路线合同为 Keep as engineering competitors，direct-LCN transfer 为 Revise/synthetic-only，TUS 剂量与疗效为 Stop，行为闭环为 Rebuild。

`cycle_82/main_integration_machine_check_13/independent_recheck.json` 随后由独立脚本复核通过。该复核只检查收据 schema、边界、未来收敛门的非追溯属性、失败记录留存和收据哈希，不把 cycle-81 诊断升级为数值稳定性或生物学验证。

虽然 cycle-81 的观测范围数值上低于本次冻结的 1% 工程容差，但该容差是在结果查看后才冻结，不能把 cycle-81 追认作收敛通过。

cycle-81 目前存在历史复现材料缺口。当前工作树有一个参数静态匹配的候选脚本 `scripts/research/audit_full_network_numerics.py`，但 cycle-81 目录没有保留脚本副本、完整命令行或当时的源码与环境哈希。静态匹配不能证明该脚本生成了历史输出。因此目前可以独立复核图结构、H/D 同步等价性和包络账本，不能宣称已独立重建尖峰总数。该限制登记于 `cycle_82/cycle81_reproducibility_gap.json` 和 `cycle_82/cycle81_script_provenance_static_audit.json`，没有启动替代仿真，也没有用当前代码重写历史结果。

随后将 cycle-81 复现缺口纳入 cycle-82 machine check。一次临时补丁脚本括号错误已记录在 `cycle_82/main_integration_machine_check_13/FAILED_ATTEMPT_patch_reproduction_gap_check.md`，修正后 `run_check.py` 和独立 recheck 均通过。该修正只增强 provenance 检查，不产生新的网络结果。

补充静态 provenance 审查发现当前工作树已有候选脚本 `scripts/research/audit_full_network_numerics.py`，其时间步、条件、时长、seed、exchange interval 和 TUS 包络常数与 cycle-81 收据一致，脚本哈希已登记在 `cycle_82/cycle81_script_provenance_static_audit.json`。这只能说明参数静态匹配，不能证明脚本生成了历史输出。cycle-81 的独立重建仍标记为未执行。

为后续可重复运行，已封存 `cycle_82/future_convergence_runner/`。该入口在 dry-run 下用 Python 3.10.12、manifest SHA-256 和冻结审计脚本哈希做门控，dry-run 通过且没有启动仿真。只有显式 `--execute` 才会产生新的工程审计，历史 cycle-81 不使用该入口追溯重建。

## 2026-12-29 14:31 UTC · cycle-83 solver provenance 审查

主窗口独立读取旧的 `cycle_14/integrator_reaudit_01_result/receipt.json`。旧收据自身的 Euler 与 exponential-midpoint 工程门为通过，Python 为 3.10.12，动物数为 0，生物学验证为 false。但其 `source_sha256` 中的 manifest 和 runner 哈希与当前工作树不一致。当前 manifest 为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，旧收据中的 manifest 哈希为 `3e257866...`，runner 哈希也不一致。

因此旧 solver 结果只能保留为历史工程证据，不能直接作为当前 full-network 版本的 solver 验证。没有重跑 solver，也没有把历史结果升级为当前数值稳定性证据。审查和主窗口整合收据位于 `cycle_83/solver_provenance_audit_01/` 和 `cycle_83/main_integration_machine_check_14/`，两者均通过来源分类检查。

新增去留状态为当前 solver 验证 **Revise / blocked by source lineage mismatch**。恢复条件是冻结当前 manifest、runner、backend、integrator script 和环境哈希后，按未来收敛入口重新执行，并保留独立求解器复算。该状态不改变其他模块，也不改变 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。

cycle-83 进一步封存 `future_solver_validation_runner/`，该入口在 Python 3.10.12 下 dry-run 通过当前 manifest、runner、neural backend 和 integrator script 哈希门，未执行 solver。cycle-83 主窗口整合和独立复核均通过。一次扩展脚本的文本匹配失败已保留在 `cycle_83/main_integration_machine_check_14/FAILED_ATTEMPT_future_solver_wrapper_patch.md`。

cycle-84 来源哈希库存审查发现 336 个含相关来源哈希的收据。cycle-02 至 cycle-30 多数来自历史版本，不能直接用于当前模型验证。cycle-33、cycle-34、cycle-54 和 cycle-73 的相关收据与当前来源匹配，但哈希匹配只证明 provenance，不提升生物学证据。cycle-14 solver 收据的 manifest 和 runner 哈希不匹配，已由 cycle-83 降级为历史工程证据。该审查没有运行模型或改写历史收据。

cycle-85 已生成当前模块证据矩阵 `cycle_85/current_evidence_matrix_05/matrix.json`。矩阵将当前 solver 验证标为 Revise/blocked by source lineage mismatch，将 cycle-81 全网络结果标为 diagnostic-only，将 SCA profile 和 TUS dose/efficacy 保持 Stop，并保留行为闭环 Rebuild。独立复核通过，未修改 canonical 模型或启动仿真。

cycle-86 初版递归边界扫描因把嵌套公开数据和故障注入 fixture 当作全局状态而产生 65 个假阳性，失败输出已保留。修正版只把 canonical manifest 和顶层运行边界作为越界判据，同时保留 65 条上下文命中供审查。修正版无顶层越界，独立复核通过。该结果仍只属于元数据审计。

cycle-87 跨 cycle-82 至 cycle-86 的 provenance 汇总检查通过。它确认 manifest、三窗口交接、数值门、solver 来源分类、来源库存、当前模块证据矩阵和修正版边界扫描均可追溯，当前无正式领域进程，原始仓库 tracked diff 为空。该收据不提升任何生物学证据，所有模块去留保持不变。

## 2026-12-29 14:53 UTC · cycle-88 当前源码 solver 与收敛复算

按三窗口 cycle-53 交接完成后的最高优先级，主窗口在当前 manifest 和源码哈希下执行了新的工程审查，输出位于 `research/full_network_rebuild_20261219/cycle_88/`。首次命令因缺少工作树根目录的 `PYTHONPATH` 失败，失败记录 `FAILED_ATTEMPT_missing_root_pythonpath.md` 保留，随后以 `PYTHONPATH=.:src` 重跑。

当前版本 `pressure` solver 审查通过。Euler 在预期的高步长压力测试中触发单调性保护，exponential-midpoint 隔离标量误差随步长减半约按二阶下降。当前版本 `exchange` 审查的 11 个合成四状态候选运行均保持 `closure_error=0` 和 2,576 单元 GID 一致，但使用的是 synthetic PC weight 与 Lat bias，且 receipt 明确 `animal_inference=false`、`calibrated_intervention=false`、`independently_checked=false`，因此只能记为 candidate-only engineering evidence。不同 seed/步长下 `delta_input` 为 -26 到 248、`delta_intrinsic` 为 -96 到 384、`interaction` 为 -111 到 316，候选机制贡献不稳定，不能作确定性归因。

新的 full-network 收敛复算在 0.1、0.05、0.025 ms 下完成。H/D sham 尖峰为 1539–1548，H/D synthetic TUS 尖峰为 1542–1550，delivered alpha area 和 PRF/占空比账本均通过 cycle-82 冻结的 1% 工程门。该门只适用于本次新运行，不追溯升级 cycle-81 历史结果。

主窗口独立整合收据 `cycle_88/integration_receipt.json` 为 PASS。整合没有改变任何科学去留决定，仍保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。本轮没有修改 canonical manifest、runner、疾病 profile、TUS 核心或原始数据。

## 2026-12-29 14:59 UTC · cycle-89 机制反例与 TUS 路线覆盖审查

主窗口在当前源码哈希下执行 cycle-89 隔离审查。首次批处理因 shell 将 `PYTHONPATH=.:src` 当成可执行文件而失败，`FAILED_ATTEMPT_batch_env_assignment.md` 保留。修正为 `env PYTHONPATH=.:src` 后，机制不可辨识、共同 EPSC/IPSC 轴、TUS 目标覆盖、双向 transfer 和声学标定五项审查均完成。

机制反例显示，局部抑制补偿和无局部补偿的不同参数集，在 firing rate、CV2、ISI-CV 和长暂停四个 Lat_E 读出上均落入预声明工程容差。该结果进一步确认 PC-loss 与局部补偿/内在变化不可由当前静态读出唯一辨识。共同 EPSC/IPSC 时间轴四态交换可运行，但只属于工程接口检查。

TUS transfer 和声学标定门均通过 fail-closed 检查。目标覆盖审查发现三条路线均只使用代表性目标，`direct_lcn` 未覆盖 `Lat_I_local_L`、`Lat_I_NO_L`，`sensory_auditory` 未覆盖 `IO_L`，`off_focus` 未覆盖 `IO_L`、`CFA_L23E_R`。因此不能把路线 smoke run 写成多目标声场或生物学路线可辨识性。

`cycle_89/integration_receipt.json` 为 PASS。所有模块去留不变，没有修改共享核心，边界保持 `SCA_unspecified`、零真实样本、零动物和 `biological_validation=false`。

## 2026-12-29 15:01 UTC · cycle-90 公开资料与 Golgi 证据门

主窗口运行公开邻近 EPSC/IPSC replay gate、公开 SCA1 约束 gate 和 Golgi connection gate，三项独立收据均通过。公开邻近电流和共同轴在声明阶段被阻断，动物数据必须有匹配的身份 sidecar。SCA1 公开资料保留 42 条年龄分层表达趋势和 24 个基因，其中 6 个基因方向反转，且年龄网格仅到 30 周，不能映射为 8 月龄外侧核功能参数。active profile 仍为 `SCA_unspecified`。

Golgi gate 确认空输入和公开邻近资料不会自动激活连接，只有完整来源、身份和动物级留出字段才可进入主窗口 review，仍不能自动补入 MF→Golgi 或 Granule→Golgi。`cycle_90/integration_receipt.json` 为 PASS。本轮没有修改 manifest、runner、疾病 profile、TUS 核心或原始数据。

## 2026-12-29 15:03 UTC · cycle-91 跨轮 provenance 封存

独立跨轮审计核对 cycle-88、cycle-89 和 cycle-90 的整合收据、manifest SHA-256、边界字段、哈希清单、主记录更新和正式进程状态。所有检查通过，`cycle_91/cross_cycle_receipt.json` status=`PASS`。第一次扫描把 `tee` 自身误报为领域进程，失败记录 `FAILED_ATTEMPT_process_scan_false_positive.md` 保留，修正扫描后通过。

cycle-88 至 cycle-90 没有互相矛盾的 manifest 或边界，均维持 `SCA_unspecified`、零真实样本、零动物和 `biological_validation=false`。跨轮审计仍只证明 provenance 和工程准入，不开放科学完成性结论。

## 2026-12-29 15:03 UTC · cycle-92 聚焦准入门回归

在 canonical Python 3.10 环境运行公开邻近 replay、公开 SCA1 约束、Golgi connection、TUS 双向 transfer、TUS 目标覆盖、声学 provenance 和 calibration contract 七组单元测试，共 34 项，34 项通过，0 项失败。该回归只验证 fail-closed 软件合同，不提升任何生物学证据等级。

## 2026-12-29 15:05 UTC · cycle-93 当前模块证据矩阵刷新

根据 cycle-88 至 cycle-92 的新收据，刷新 `cycle_93/matrix.json` 为 15 个模块。当前 solver 和 full-network convergence 已标为 current engineering baseline，PC-loss 机制继续 hypothesis-only，TUS target coverage 和 direct transfer 继续 Revise，SCA profile 与 TUS dose/efficacy 继续 Stop，public data ingress 仅保留 metadata/public-neighbor prior，Golgi 继续 blocked。独立 recheck 通过，manifest 和全局边界没有变化。

## 2026-12-29 15:06 UTC · cycle-94 TUS 竞争矩阵 sentinel

用当前源码独立复核历史 27 行 TUS 竞争矩阵。schema、行数、唯一性、固定图、sham/active 时间占比、全局边界和 seed=29 sentinel 精确读出全部通过。该结果只验证合成 TUS 矩阵的当前工程可复现性，不开放声学、细胞或疗效结论。

## 2026-12-29 15:07 UTC · cycle-95 当前状态最终工程一致性审计

独立审计统一核对 cycle-88 至 cycle-94 的工程收据、当前模块矩阵、TUS sentinel、34 项聚焦回归、递归哈希校验、manifest 和正式进程。全部检查通过，`cycle_95/final_current_state_receipt.json` status=`PASS`。该审计只确认当前工程状态一致，不改变任何科学去留或证据等级。

## 2026-12-29 15:12 UTC · cycle-96 参数状态刷新

当前源码重新生成参数状态报告并通过独立 verifier。PC 有效抑制因子 0.80、Lat_E intrinsic bias 0.90、局部抑制因子 1.10 仍是工程锚点，PC 短时程参数是校准接口，TUS signed current 仍为 `synthetic_probe_only`。首次 verifier 调用参数名错误，失败记录 `FAILED_ATTEMPT_verifier_argument.md` 保留，修正后通过。没有激活疾病 profile 或治疗剂量。

## 2026-12-29 15:14 UTC · cycle-97 核心 DOI 元数据核查

通过 Crossref 对当前模型参数和机制报告引用的 22 个核心 DOI 做元数据核查，22/22 可解析并返回期刊文章标题。该结果只证明 DOI 和元数据可达，不证明原文数值、核团匹配、年龄匹配或疾病/TUS 适用性，原文图表核查仍是参数准入条件。

## 2026-12-29 15:19 UTC · cycle-98 当前固定图架构审查

当前 manifest 架构审查通过。22 个群体、50 条声明通路、70,876 条生成边与 canonical 收据一致。`Golgi_L` 仍无入度，从 `Ia/Skin` 可达性缺失仅为 `Golgi_L`，全部群体均可到达 `MN`。MF→Golgi 和 Granule→Golgi 未被自动补入，Golgi 上游继续 Revise/blocked。

## 2026-12-29 15:21 UTC · cycle-99 最终跨轮工程核对

cycle-88 至 cycle-98 的当前收据、矩阵、TUS sentinel、参数 verifier、架构计数和哈希清单全部通过 `cycle_99/final_cross_cycle_receipt.json`。manifest 未变，Golgi 入度缺失仍可复现，无正式领域进程。该封存只表示工程 provenance 一致，真实数据校准和科学验证仍未完成。

## 2026-12-29 15:22 UTC · cycle-100 真实数据最小恢复协议

将 cycle-89 至 cycle-99 的阻断条件整理为 `cycle_100/minimum_data_recovery_protocol_zh.md`。协议覆盖 SCA 亚型冻结、PC/DN 细胞身份、PC-evoked IPSC、局部 IPSC、MF-EPSC、共同时间轴、TUS 压力/温升/个体声场/逐细胞 transfer、动物级留出和行为同步。协议没有添加动物结果或治疗参数，哈希核验通过。

## 2026-12-29 15:28 UTC · cycle-101 三窗口只读交接复核与主窗口协调审计

三窗口 cycle-53 交接已再次核对。窗口一的交接文案首行包含一处 61 位 manifest 哈希，实际 manifest、第二行哈希和四个输入收据均为同一个 64 位哈希。该文案已修正并重算 `window_01_to_main_cycle53.sha256`。原始只读收据保留该历史 typo，作为失败和纠偏记录，不覆盖历史证据。

cycle-101 主窗口协调审计 `cycle_101/main_coordination_audit_01/receipt.json` 通过。当前 manifest SHA-256 为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，三窗口交接哈希一致，窗口只读收据均声明未写入共享核心，未发现正式领域进程。

本轮没有启动仿真，没有修改 manifest、runner、疾病 profile 或 TUS 核心。全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。所有工程结果仍不能升级为健康生理、SCA 机制、TUS 直接作用、剂量、疗效或行为验证。

## 2026-12-29 15:34 UTC · cycle-101 TUS 文档审计与 thermal fail-closed 契约

用户补充的两个附件已原文保存到项目根目录，并登记 SHA-256。附件一被分类为规范性实施任务书，附件二被分类为原始证据和边界报告。文档中的目标路径、接口名和测试名没有被当作当前代码事实。

当前源码审计确认三类 DN 机制 schema、reference conductance equations、sensory/fast/K/tonic 状态和四状态交换已经存在。canonical full-network 只注册 sham、direct_lcn、sensory_auditory 和 off_focus，thermal 尚无真实温升和细胞响应数据。

为满足任务书的路线契约要求，同时避免虚构热参数，新增隔离的 `src/dn_sca_tus/full_network/thermal_route.py`。该模块只验证温度 trace、校准 provenance、目标和证据方法。即使结构完整的 measured trace 也因缺少细胞热响应面和后端适配器而返回 `blocked`，不产生 pA、nS 或神经元输出。未修改 manifest、runner、旧 CellTypeTransfer 或 route_controls，canonical manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

新增 thermal route 单元测试为 4 passed，当前存在的聚焦 TUS 回归为 81 passed，独立 thermal recheck 为 PASS。一次包含不存在测试文件的命令失败已保存。证据等级只增加工程级 fail-closed contract，未提升声学、细胞、SCA、疗效或行为证据。

迁移图 `docs/TUS_MIGRATION_MAP.md` 已补充 thermal contract 和 canonical backend blocked 状态。该文档明确区分机制 runtime 的 reference conductance 与 canonical runner 的 legacy signed-current 路径，避免把二者误称为同一后端实现。

窗口三对 thermal patch 做独立只读审查，初版发现空字符串标识符和可转换字符串温升值的输入校验风险。主窗口已收紧 `ThermalExposure` 的标识符和数值类型，并增加负测试。纠偏后 thermal 测试仍为 4 passed，独立复算和 py_compile 通过，thermal 仍保持 blocked，未产生任何神经驱动。

thermal 纠偏后的合并聚焦回归包含 thermal route 和既有 TUS mechanism/runtime 文件，共 `85 passed`。该回归只验证代码合同和 fail-closed 行为，不打开 calibrated prediction 或生物学验证门。

## 2026-12-29 15:42 UTC · canonical backend capability source audit

根据附件任务书 Phase 1，主窗口新增只读 `backend_capability.py`。它核对当前 Python/C ABI 的 source hash、legacy signed-current、图突触电导事件、receptor ports 和状态槽位。审计结果为 legacy signed-current=true、graph synaptic conductance events=true、ports=`EX/IN/SLOW/LATIN`、state slots=7，连续外部 TUS 电导=false。

当前 ABI 明确返回 `BACKEND_UNSUPPORTED_CONTINUOUS_TUS_CONDUCTANCE` 和 `LEGACY_SIGNED_CURRENT_IS_NOT_A_CONDUCTANCE_RECEPTOR`。backend capability 测试 3 passed，独立 source scan PASS。没有修改 C kernel、runner、manifest 或 TUS transfer。该审计只把 backend blocked 状态变成可复现工程证据。

## 2026-12-29 15:53 UTC · cycle-101 reference integrator 纠偏与复算

执行命令使用 canonical Python 3.10 wrapper。先运行 `tests/unit/test_reference_conductance_integrator.py`，得到 `2 failed, 3 passed`。失败原因和原始输出保存在 `cycle_101/reference_integrator_01/initial_test.stdout`。独立计算确认稳态电位为 `-64.6875 mV`，因此从 `-60 mV` 的第一步应超极化。对 `dt=0.001 ms` 与 `0.0005 ms`，exact/Euler 误差比为 `3.999928`，表明原绝对阈值过严。

仅修正测试断言，没有改变 integrator 方程。修正后 reference 测试 `5 passed`，独立闭式解复算 `PASS`，`py_compile` `PASS`。随后运行 TUS/机制合并回归，`101 passed`。reference integrator 仍是隔离的工程数学参考，不连接 canonical runner。失败记录和可回滚信息保留在 `cycle_101/reference_integrator_01/`。

本轮没有改变 manifest、runner、疾病 profile、TUS 核心或原始数据。证据影响仅为 `engineering_reference_integrator_only`，全局边界继续为 `SCA_unspecified`、零真实样本、零动物和 `biological_validation=false`。

## 2026-12-29 15:54 UTC · cycle-101 封存前协调复核

reference integrator 纠偏后重新运行主窗口协调审计。manifest 哈希、三窗口交接、全局边界、只读收据和无正式领域进程检查全部通过。该复核未启动仿真，也未修改 manifest、runner、疾病 profile、TUS 核心或原始数据。

## 2026-12-29 16:08 UTC · cycle-101 全量回归探查

运行完整 `tests/unit`，结果 `3188 passed, 41 failed, 14 errors in 794.54s`。失败集中于未随当前工作树提供的外部开放数据和历史审计资产，以及历史只读权限契约。没有将这些缺口解释为生物学反证，也没有下载或生成替代数据。reference integrator 定向测试为 5 passed，TUS/机制合并回归为 101 passed，因此本轮没有发现由新 integrator 引入的聚焦回归。

完整失败摘要、边界和命令已保存于 `cycle_101/full_unit_regression_02/`。下一步仍优先使用有明确输入和证据边界的聚焦回归，避免把缺失数据的全量失败当作模型结论。

## 2026-12-29 16:11 UTC · cycle-102 TUS 当前源冻结

针对 cycle-20 当前冻结在源码更新后出现的预期哈希漂移，建立新的 12 资产工程源冻结。没有覆盖旧 freeze，旧 freeze 的漂移仍由 `test_cycle102_current_tus_freeze.py` 显式检查。新冻结加入机制 runtime、reference integrator、thermal route 和 backend capability 审计，使当前 TUS 代码边界可复现。

验证结果为 canonical `6 passed`、独立 SHA-256 recheck `PASS` 和 `py_compile PASS`。该修复只更新 provenance，不改变 manifest、runner、疾病 profile 或原始数据，也不提升任何生物学证据。旧冻结和回滚说明保存在 cycle-102 receipt 中。

cycle-102 新冻结合并后的 TUS/机制聚焦回归为 `107 passed`。旧冻结漂移仍可见，新冻结 12 项资产全部匹配。没有开启连续 TUS 电导 backend 或任何生物学预测。

## 2026-12-29 16:12 UTC · cycle-102 后协调审计

新冻结及 107 项聚焦回归后重跑主窗口协调审计，全部检查通过。manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`，全局边界和窗口交接未变。

## 2026-12-29 16:20 UTC · cycle-102 窗口三复核收口

窗口三复核补充后的 cycle-102 provenance 材料。原始测试 stdout、退出码、12 行资产哈希清单和 SHA256SUMS 全部匹配，独立报告结论为 `PASS`。此前的 receipt-level limitation 已消除。该复核仍只证明工程源冻结和测试可追溯性。

## 2026-12-29 16:21 UTC · cycle-102 最终协调封存

窗口三 PASS 后重跑主窗口协调审计，全部检查通过。manifest 未变，三窗口交接无共享核心写入，正式领域进程为空。当前可复现工程结果已封存，真实数据缺口和科学阻断条件继续有效。

封存前统一 `py_compile` 检查通过，新增模块和测试文件均可编译，未发现残留正式领域进程。

## 2026-12-29 16:25 UTC · cycle-103 竞争矩阵规范化

补全窗口二 compact 竞争机制矩阵的六候选可追溯性。新 artifact 从已有 candidate_matrix 和 grouped_readouts 读取，不生成新仿真。六候选字段、来源哈希、3 seed 四群体均值和边界经过主窗口与窗口二独立复核。首次复核脚本固定短语断言失败已保留，修正后通过。

该轮不改变 PC-loss 的 `Revise / hypothesis-only`、SCA profile 的 `Stop` 或 TUS 机制边界。所有结果仍属于工程/合成 provenance。

## 2026-12-29 16:28 UTC · cycle-104 接口联合回归

运行 holdout/cohort、EPSC/IPSC replay、synaptic timing、behavior、mechanism exchange 和 cycle-103 competition matrix 测试，共 `122 passed in 8.65s`。窗口一独立复核为 PASS，原始 stdout、rc 和哈希均匹配。没有真实数据、新仿真或共享核心修改，接口状态保持工程/合成合同。

## 2026-12-29 16:31 UTC · cycle-105 目标审计矩阵

建立十项优先级的当前完成度矩阵。矩阵 verifier 和 2 项单元测试通过，窗口二独立复核通过。该矩阵将工程通过与科学未完成分开记录，明确 P3 机制不可辨识、P5 亚型 profile Stop、P6 TUS 生物学标定 blocked、P7 无真实动物和 P8 行为闭环 Rebuild。

## 2026-12-29 16:31 UTC · cycle-103/104/105 封存核对

三个新 cycle 的 SHA256SUMS 全部通过，主协调审计再次通过，manifest 未变。当前工作继续停留在工程验证和真实数据准备阶段，未解除任何科学阻断。

## 2026-12-29 16:37 UTC · cycle-106 双向 TUS 路线复审

当前源码下 synthetic direct-LCN excite/inhibit 双向 probe 通过。初始输出目录错误已保留，修正后全新目录独立重跑与原 probe 逐项一致。窗口三独立复核为 PASS，SHA256SUMS 自身排除并完整覆盖。三类 DN transfer 行独立，signed currents 逐目标相反，sham 无 TUS blocks。没有真实声学或细胞响应证据。

cycle-106 后主协调审计通过，manifest 未变，窗口交接和全局边界一致。

## 2026-12-29 16:42 UTC · cycle-107 当前 solver provenance 修复

重新冻结并执行当前版本 pressure solver audit，source hash、Euler guard、exponential-midpoint convergence 和独立 recheck 全部通过。窗口一复核 61 项源文件和 47 个产物哈希，25 项 solver tests 全 true。当前 solver 工程状态从历史 `Revise/blocked by source lineage mismatch` 更新为 `Keep as engineering numerical baseline`。

该更新只改变数值求解器 provenance 的工程决定，不激活 SCA profile、TUS dose/efficacy 或行为闭环。

cycle-107 后主协调审计通过，当前无正式领域进程。

## 2026-12-29 17:01 UTC · cycle-108/109 当前源码复核与三窗口再协调

主窗口在不重复历史计算的前提下重跑了两项低成本工程审计。合成真值恢复和 M0/M1/M2 时间步敏感性均通过。真值恢复只说明合成释放参数可以在动物级训练/留出划分下恢复，不能作为 SCA 参数。时间步审计原先的收据没有绑定真正实现模型层级的 `src/dn_sca_tus/final_model/model_hierarchy.py`。窗口一指出该 provenance gap 后，主窗口只修改审计脚本以显式加入该源哈希，新增 1 项单元测试并通过，重跑后的时间步收据包含当前模型文件哈希，旧收据保留。

窗口三对 TUS 五路线和双向控制完成当前源码只读复核。canonical manifest 仍只有 `sham`、`direct_lcn`、`sensory_auditory` 和 `off_focus` 四条路线，thermal 仍是隔离的 blocked contract。旧 `highest_risk_boundary_audit_20261228.json` 的 `route_controls.py` 哈希已过时，因此主窗口在 cycle-109 隔离重跑。当前源码仍得到 8 项风险，包括未标定压力/增益上界、sensory MF_L 零响应、synthetic 路线符号冲突、代表目标覆盖、signed current 与 acoustic exposure 分离、software-only sham 和未表示的双相响应。风险审计不开放剂量门。

窗口二指出历史 mechanism exchange receipt 指向原始仓库路径且主要使用 `spike_count`。主窗口保留历史收据，新增当前工作树 `grouped_mechanism_exchange_current_03`。在固定 scaffold、seed=23、1000.5 ms、synthetic EPSC/IPSC common axis 下输出 Lat_E、Lat_I_local、Lat_I_NO 和 IO 的 firing rate、ISI-CV、CV2、long-pause 及分母。四态、四群体、四指标均可运行，未定义值显式保留。该夹具中 D/U 波形哈希不同，但群体 `delta_input` 仍为 0，说明一个目标细胞的合成输入不足以改变群体平均读出。该结果是模型识别能力的限制，不能解释为 SCA 中突触输入没有作用。机制归因继续暂缓。

一次预创建输出目录的运行失败已保留在 cycle-109/common_axis_exchange_baseline_01。一次 `sha256.json` 结构误读已保留在 cycle-108/independent_recheck_01。两次失败没有覆盖模型、数据或历史收据。

cycle-109 三窗口协调审计 `coordination_audit_159` 通过。窗口三 `isolated_tus_checks.json` 曾因只读复核更新而出现清单陈旧，旧哈希已写入 `STALE_HASH_RECORD_isolated_tus_checks_20261229.md`，协调者只刷新了当前 sidecar 条目。manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

当前聚焦回归为 49 passed。全局边界仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `scientific_completion=false`。

### cycle-109 grouped readout receipt refinement

`grouped_mechanism_exchange_current_04` additionally stores D/U common-axis declarations and waveform hashes. Independent recheck passed. The current fixture still has population `delta_input=0` and target-cell counts `DD=UD`, so it remains a limitation audit rather than mechanism evidence.

### cycle-109 grouped exchange final receipt

`grouped_mechanism_exchange_current_05` now records the D/U input comparison metadata in addition to waveform declarations. The current receipt confirms `identical_replay=false` and lists the differing command and waveform hashes. This verifies that the input axes are distinct even though the chosen single-cell drive leaves population-level `delta_input=0`.

## 2026-12-29 17:05 UTC · cycle-109 聚焦回归

当前机制、突触、TUS、thermal、backend capability 和时间步 provenance 相关单元测试共 `192 passed`。一次错误文件名导致的零测试失败已保留在 `cycle_109/focused_regression_failed_attempt_missing_test.md`，纠正后回归通过。该回归仍是工程测试，不提高生物学证据等级。

## 2026-12-29 17:06 UTC · cycle-109 integration audit

`cycle_109/integration_audit_01/receipt.json` integrates `coordination_audit_160`, the current hierarchy provenance receipt, current TUS risk recheck, grouped mechanism recheck, truth-recovery recheck and a fresh 192-test stdout. All integration checks passed. The artifact remains engineering-only and the global boundary is unchanged.

## 2026-12-29 17:10 UTC · TUS mechanism runtime regression

机制 runtime、hypothesis-only response schema、可辨识性和 promotion gate 相关单元测试共 `69 passed`。这些测试确认状态、单位、消融和 fail-closed promotion 合同，不能替代小鼠外侧核细胞响应、声学标定或治疗验证。

## 2026-12-29 17:10 UTC · cycle-109 integration audit 02

`integration_audit_02` adds the 69-test mechanism runtime regression to the previous cycle-109 integration. All checks passed and no evidence level changed.

## 2026-12-29 17:13 UTC · 原始仓库只读状态核对

只读检查发现 `/root/work/DN_SCA_TUS_open_source` 的 tracked diff 为空，但已有 untracked `docs/multi_window_prompts/`、`healthy_mouse_closed_loop_precise/` 和 `research/full_network_rebuild_20261219/` 内容。主窗口没有删除、覆盖、提交或推送这些内容。后续 provenance 不能把原始仓库称为完全 clean，隔离工作树仍是当前审查唯一工作目录。

## 2026-12-29 17:26–17:29 UTC · cycle-110 conductance backend adapter fail-closed audit

主窗口执行 `scripts/research/audit_mechanistic_backend_adapter.py`，使用当前 hypothesis-only enhancement protocol 生成三类目标细胞的 `g_fast_exc`、`g_K_mech` 和 `g_GABA_tonic` conductance-only waveform。所有波形均为有限、非负、严格递增时间轴，协议和当前 backend source hash 已写入 `cycle_110/mechanistic_backend_adapter_audit_01/receipt.json`。

当前 C backend 的 source audit 仍显示没有连续外部 TUS conductance receptor。adapter 返回 `blocked_backend_capability` 和空 packet，明确禁止 conductance→signed-current 转换、legacy fallback 和 canonical network output。当前工作树的 `test_mechanistic_backend_adapter.py` 运行结果为 `3 passed`，与 backend、mechanism、TUS、thermal、reference integrator 和 runner 合并聚焦回归为 `115 passed`。

独立 recheck 重新计算 adapter/backend source hash，核对 blocked 状态、空 packets、无膜电流传输和无 signed-current fallback，结果 `passed=true`。首次尝试在既有收据目录调用 immutable `index()` 时触发 `FileExistsError`，已保留 `FAILED_ATTEMPT_index_after_recheck.md`，没有覆盖原始 `sha256.json`，并另存 `sha256_after_recheck.json`。

随后重新运行三窗口协调审计 `multi_window/coordination_audit_161/receipt.json`，三个窗口全部通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。本轮没有修改 manifest、runner、疾病 profile、TUS canonical route 或原始数据，也没有启动正式网络仿真。该结果只增加 backend adapter 的工程 fail-closed 证据，不改变生物学证据等级。

`cycle_110/integration_audit_02/receipt.json` 将 adapter audit、independent recheck、115 项聚焦回归和 `coordination_audit_161` 合并核对，7 项工程门全部通过。第一次整合运行因预创建输出目录触发 `FileExistsError`，失败记录保留在 `integration_audit_01/FAILED_ATTEMPT_precreated_output.md`，未覆盖任何收据。

adapter patch 的理由、依据、参数变化、测试、回滚方案、新风险和证据等级已写入 `cycle_110/mechanistic_backend_adapter_audit_01/PATCH_RATIONALE.md`。新增说明不改变任何运行代码和证据边界。

## 2026-12-29 17:35–17:40 UTC · cycle-111 adapter ready-branch gate tightening

三个窗口独立复核发现 cycle-110 adapter 的 ready 分支未强制 canonical cell-type allowlist、runtime 时间步和 receptor 语义。主窗口修正 adapter：只接受三个 canonical DN cell type，要求波形时间步与 `runtime_plan.dt_ms` 一致，并要求未来 backend 明确声明 `G_FAST`、`G_K_US`、`G_GABA_TONIC`。

第一次运行旧测试时因仍期待一个 packet 而失败，输出 `1 failed, 5 passed`，失败记录见 `cycle_110/FAILED_ATTEMPT_ready_packet_count_after_allowlist.md`。修正后 adapter tests 为 6 passed，包含未知 cell type、时间步不匹配和缺 receptor semantics 的 fail-closed 反例。合并 backend、adapter、mechanism、TUS、thermal、reference integrator、runner 和 validation 回归为 `125 passed`。

当前源码审计 `cycle_111/mechanistic_backend_adapter_audit_03`、独立复核和 `integration_audit_02` 全部通过。`coordination_audit_162` 显示三个窗口全部通过，manifest SHA-256 未变。ready backend 测试仍使用合成 capability report，不能代表真实连续 conductance backend 已实现。全局边界和所有科学去留不变。

`cycle_111/integration_audit_03/receipt.json` 额外核对 PATCH_RATIONALE 存在且包含修改理由、回滚和证据等级字段，9 项整合工程门全部通过。

新增 `cycle_111/requirement_completion_audit.md`，逐项核对 TUS 任务书 Phase 0–7、实际证据、未完成边界和模块去留。矩阵明确工程完成、后端阻塞、真实数据阻塞和 hypothesis-only 的区别，未把当前结果写成科学完成。

## 2026-12-29 17:44–17:52 UTC · cycle-112 backend capability false-positive guard

主窗口发现 backend capability 原先用简单字符串包含判断，理论上可能把 C 注释中的未来字段名误认为连续 TUS conductance。现已在 `backend_capability.py` 中先剥离 C 注释，再按标识符扫描，并加入注释反例测试。backend capability/adapter tests 为 10 passed，包含新 guard；合并机制、TUS、thermal、reference integrator、runner 和 validation 回归为 126 passed。

cycle-112 adapter audit、独立 source/receipt recheck 和 `coordination_audit_163` 通过。第一次整合因沿用 125 测试计数而失败，失败收据与说明保留在 `cycle_112/FAILED_ATTEMPT_integration_expected_125.md`，修正后的 `integration_audit_02` 通过。当前 manifest 和全局边界未变，连续 TUS conductance、SCA 机制和 TUS 疗效仍未开放。

## 2026-12-29 17:53–17:55 UTC · cycle-113 当前四条件工程 smoke

使用当前 manifest、seed `20261219`、20 ms 观察窗和 0.1/0.05/0.025 ms 三个时间步，实际运行 `H_sham`、`D_sham`、`H_TUS`、`D_TUS`。固定图保持 2,576 个单元、70,876 条动态边和 46,540 条注册核心边。三种时间步下 H/D 尖峰序列逐位一致，符合 `SCA_unspecified` 中性 profile。synthetic direct-LCN plumbing 的 TUS active time fraction 为 0.5，行为字段保持 incomplete=true、valid_steps=0。

当前输出、独立复核和整合收据分别保存在 `cycle_113/current_smoke_01/`、`independent_recheck.json` 和 `integration_audit_01/receipt.json`。工程不变量全部通过。该结果只说明当前 runner、固定图、时间轴和 synthetic TUS 传输合同可运行，不能解释为 SCA 表型、TUS 作用或行为改善。

## 2026-12-29 18:10 UTC · cycle-114 路径隔离审查

### 目的

检查旧 EX conductance 工程路径是否可能与显式 signed-current 兼容路径或新
机制 adapter 混用，并检查 thermal blocked contract 是否产生隐藏驱动。

### 实际执行

```bash
scripts/run_canonical_python.sh scripts/research/audit_tus_path_isolation.py \
  --output research/full_network_rebuild_20261219/cycle_114/tus_path_isolation_01
scripts/run_canonical_python.sh scripts/research/recheck_tus_path_isolation.py \
  --folder research/full_network_rebuild_20261219/cycle_114/tus_path_isolation_01
scripts/run_canonical_python.sh -m pytest -q \
  tests/unit/test_full_network_runner.py tests/unit/test_full_network_mechanism.py \
  tests/unit/test_mechanistic_backend_adapter.py tests/unit/test_full_network_route_controls.py \
  tests/unit/test_full_network_thermal_route.py tests/unit/test_full_network_exchange_origin.py \
  tests/unit/test_full_network_readout_inputs.py tests/unit/test_tus_bidirectional.py \
  tests/unit/test_reference_conductance_integrator.py \
  tests/unit/test_tus_route_target_coverage_audit.py
```

### 结果

- 路径隔离 audit 通过，独立 receipt/source hash recheck 通过。
- 聚焦回归 `266 passed`。
- generic EX 路径为 `synthetic_excitatory_conductance`，signed-current 为空。
- signed-current 路径为 `synthetic_zero_drive`，只记录显式 synthetic current。
- mechanism adapter 为 `blocked_backend_capability`，packet 数为 0，无 fallback。
- thermal route 为 `blocked`，signed current 和 conductance 均为空。
- `SCA_unspecified`、行为缺测和全局边界字段保持不变。

### 解释和风险

这项审查只证明软件路径隔离和 fail-closed 行为。旧 EX conductance 仍是
工程 surrogate，不能解释为三类 LCN 的 `g_fast_exc`、`g_K_mech` 或
`g_GABA_tonic`。连续 TUS conductance backend、真实声压/温升、逐细胞
transfer、SCA 亚型和动物级验证仍未获得。

### 去留

不改变既有决定。legacy/工程路径 Keep as regression only，机制 adapter
Revise/blocked，thermal Revise/blocked，direct-LCN transfer
Revise/synthetic-only，TUS dose/efficacy Stop，SCA subtype profile Stop，
behavior closed loop Rebuild。

### cycle-114 integration and coordination

`multi_window/coordination_audit_164/receipt.json` passed for all three windows
with manifest SHA-256
`0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`.
`cycle_114/integration_audit_01/receipt.json` passed eight checks, including the
path audit, independent recheck, saved `266 passed` regression, adapter blocked
state, thermal blocked state and global boundary. Two failed command attempts
were retained and explicitly classified as pre-simulation output/path errors.
No scientific evidence level or module decision changed.

## 2026-12-29 18:22 UTC · cycle-115 当前适配器复核

**目的**：在 cycle-114 之后绑定最新 adapter 源码哈希，修复测试断言层的唯一失败，并重新验证 TUS 路径隔离和三窗口协调。

**已执行**：

- 修正 `tests/unit/test_mechanistic_backend_adapter.py` 的错误文本匹配，不改变被测逻辑。
- adapter 单元测试：`7 passed`。
- TUS/机制/runner/thermal/readout 聚焦回归：`267 passed in 22.42s`。
- 新建并运行 `cycle_115/tus_path_isolation_01/` 审计与独立复核。
- 运行 `multi_window/coordination_audit_165`。
- 运行 `cycle_115/integration_audit_01`。

**证据位置**：

- `cycle_115/regression_01/pytest.stdout.txt`
- `cycle_115/tus_path_isolation_01/receipt.json`
- `cycle_115/tus_path_isolation_01/independent_recheck.json`
- `cycle_115/tus_path_isolation_01/sha256_after_recheck.json`
- `multi_window/coordination_audit_165/receipt.json`
- `cycle_115/integration_audit_01/receipt.json`

**结果**：所有工程门通过。当前 adapter hash 为 `1fa9c60d13dde8c625bdb6806770afeacb260761e4d07f13fa0fa669c1722086`，manifest hash 未变。旧 EX conductance 仍显式标记为 synthetic engineering path，signed-current 仍仅在显式 synthetic 标签下运行。机制 adapter 返回 `blocked_backend_capability`、空 packet 且没有 signed-current fallback。thermal route 返回 blocked 且不产生 pA/nS。

**失败记录**：首次整合因错误读取独立复核字段失败，保留于 `cycle_115/FAILED_ATTEMPT_integration_manifest_check.md`，没有启动仿真或覆盖既有收据。修正后在新目录通过。

**证据等级和去留**：只增加工程 provenance，不提升任何生物学证据。SCA profile、PC-loss、TUS transfer、声学剂量、疗效和行为闭环的阻断条件均未改变。

## 2026-12-29 18:24 UTC · cycle-115 regression source binding

窗口二先前指出 cycle-115 的 pytest stdout 尚未绑定当前 adapter/test 源码。主窗口补充 `cycle_115/regression_01/source_hashes.json` 和 sidecar，记录：

- adapter：`1fa9c60d13dde8c625bdb6806770afeacb260761e4d07f13fa0fa669c1722086`
- adapter test：`6ee5aa6b9abb3a19bc99677632125f20b6bc270e031d9a56b3498dec0933ae1d`
- pytest stdout：`19841d6aa063abcb3344369bd3ab585b9126678287822dd86a7575cae1db278b`

整合脚本增加 `regression_sources_current` 门，`cycle_115/integration_audit_02/receipt.json` 的 9 项工程检查全部通过。窗口复核中的 provenance 缺口已经由当前收据补齐。该补充不提升任何科学证据等级。

## 2026-12-29 18:30 UTC · cycle-115 command provenance closure

窗口一指出上一版只读复核仍缺少独立退出码记录。主窗口补充 `regression_01/command_receipt.json`，记录 canonical Python 3.10.12、完整命令、`exit_code=0` 和 stdout 哈希。`cycle_115/integration_audit_03/receipt.json` 新增 `regression_command_receipt=true`，10 项整合工程门全部通过。没有新的仿真和没有证据等级升级。

## 2026-12-29 18:32 UTC · broader TUS domain regression

主窗口在 cycle-115 另外运行 10 个 TUS/机制/声学/thermal 领域测试文件，结果 `90 passed in 2.65s`。新收据包括 `command_receipt.json`、`source_hashes.json`、`independent_recheck.json` 和 sidecar `sha256.json`。独立复核确认 14 个源码/测试哈希、stdout、命令退出码和预期结果均一致。

结果仍为 engineering-only。hypothesis-only 机制、blocked backend、thermal contract、SCA_unspecified 和行为缺测边界均未改变。

## 2026-12-29 18:34 UTC · cycle-116 TUS gate integration

运行并独立复核：

- `cycle_116/tus_transfer_gate_01/`：双向合成 transfer、载频越界和缺失 transfer fail-closed。
- `cycle_116/acoustic_calibration_gate_01/`：synthetic opt-in、缺声学凭证、范围拒绝和校准记录合同。
- `cycle_116/route_target_coverage_01/`：manifest 声明目标与当前代表性 target 的覆盖边界。
- `cycle_116/independent_recheck_01/`：源哈希、receipt checks、目标覆盖和全局边界。
- `cycle_116/integration_audit_01/`：8 项整合工程门通过。

结果只确认接口和 provenance gate。当前 route controls 仍是 representative engineering controls，不能支持多群体声场或生物机制归因。

## 2026-12-29 18:44 UTC · cycle-117 数据管线回归

- EPSC/IPSC event import and common-clock replay
- animal-level split/holdout and source registration
- projection identity sidecars
- behavior/body/beam input contracts
- subtype identity intake

共 `505 passed in 6.92s`。源哈希、命令收据、stdout 和 independent recheck 均通过。结果只证明数据接入和防泄漏工程合同，不将 EPSC/IPSC 重新命名为 MF/CF 或 PC/local 输入，也不开放行为验证。

## 2026-12-29 18:45 UTC · parameter-status recheck

当前参数状态报告重新生成并通过独立 verifier。`pc_effective_inhibition_factor=0.80`、`lat_e_intrinsic_bias_factor=0.90`、`local_inhibition_weight_factor=1.10` 仍是 engineering anchor only，PC 短时程参数是 calibration interface only，TUS signed current 是 synthetic probe only。没有真实样本和动物验证，参数未晋级。

## 2026-12-29 18:45 UTC · parameter sign semantics correction

发现并修复参数状态报告中 signed current 与 gain magnitude 的文字混淆。新增验证器断言要求 TUS 行明确声明 signed pA、非负幅值、细胞类型特异符号和 synthetic-only。`parameter_status_02` 重新生成并通过。没有改变模型参数或运行路径。

参数语义纠偏后，parameter-status/calibration/data-availability/readiness 测试为 `8 passed in 0.56s`。

参数状态收据补充显式 `passed` 字段后，`parameter_status_03` 重新生成并通过。该项是 provenance schema 纠偏，不是参数优化。

## 2026-12-29 18:47 UTC · fixed architecture recheck

当前固定图独立复核：22 populations、50 pathways、70,876 dynamic edges，MN 可达性保持，Golgi_L 仍无上游 pathway。该负结果被保留，未自动加入 MF→Golgi 或 Granule→Golgi 连接。

## 2026-12-29 18:49 UTC · grouped mechanism exchange

当前四态分群审计重新输出 4 个指标、4 个状态和 4 个目标群体。D/U 输入轴哈希不同，但单目标共同驱动使群体 `delta_input=0`。该限制被独立复核并保留，不能用来排除 EPSC/IPSC 机制。需要真实多细胞、共同时间轴输入或动态钳实验后才能进行突触/内在贡献归因。

## 2026-12-29 18:53 UTC · cycle-118 multi-target replay contract

新增 `CommonSynapticDrive.target_local_ids` 和 fail-closed guard。没有 native multi-channel waveform ABI 时，多目标共同突触重放直接阻断，避免隐式群体广播。单目标接口和历史结果不变。

当前源码重新回归：focused `285 passed`，data pipeline `506 passed`，path isolation、grouped exchange 和独立复核通过。该修复没有打开突触机制归因，反而明确了当前单目标传递限制。

## 2026-12-29 18:55 UTC · cycle-118 coordination

当前 manifest 未变，三窗口协调审计 `coordination_audit_166` 通过。窗口复核已发起，等待其对多目标 replay guard 的只读意见。

窗口二 cycle-118 只读复核 PASS。确认多目标 guard、285/506 回归和单目标群体 ΔS=0 限制均被正确记录。

## 2026-12-29 18:58 UTC · cycle-118 三窗口收口

三窗口 cycle-118 只读复核完成。窗口一和窗口二工程 PASS，窗口三 PASS_WITH_LIMITATION。`coordination_audit_167` 通过，未发现当前 cycle-118 活动进程或共享核心修改。多目标 replay 继续 Revise/blocked，grouped attribution 继续 Defer。

窗口三 cycle-118 交接文件已登记。刷新后的 `coordination_audit_168` 通过，三窗口边界和 manifest 哈希一致。

## 2026-12-29 19:07 UTC · cycle-119 explicit multi-channel synaptic plan

cycle-118 的 guard 只阻止了多目标 replay，尚未提供未来 native ABI 的数据合同。主窗口新增 `MultiChannelSynapticPlan`，以 `(local_id, CommonSynapticTimeAxis)` 为显式通道，要求共同 animal、recording、condition、split、clock 和 evidence label，拒绝重复 local ID、phase encoder 和截断时间窗。每个通道保留 EPSC/IPSC 独立数组与源/数组哈希，total 只作为显式工程叠加。

当前 C backend 没有 native multi-channel waveform 能力。计划 receipt 固定为 `delivery_status=blocked_native_backend`，不会进入 canonical runner，也没有 signed-current fallback。独立复核 `cycle_119/multichannel_plan_recheck_01/receipt.json` 通过，focused regression 为 288 passed，data-pipeline regression 为 509 passed。该轮只增加工程接口和 provenance，不改变 grouped mechanism exchange Revise、PC-loss hypothesis-only、SCA_unspecified 或 TUS/行为阻断。

`cycle_119/integration_audit_01/receipt.json` passed 7 integration checks, including current manifest SHA-256, all three window handoffs, regression command receipts, multi-channel recheck and backend blocked status. No scientific evidence gate was relaxed.

cycle-119 broader TUS mechanism/thermal regression: `90 passed`. The run was a source-compatible regression after adding the multi-channel plan and did not alter any biological evidence gate.

`cycle_119/integration_audit_02/receipt.json` 在加入 90 项 broader TUS domain regression 后通过 8 项工程整合门，未改变模块去留。

cycle-119 资产独立性审计确认 dn-excitatory、dn-inhibitory-local、dn-inhibitory-nucleo-olivary 三类资产没有共享 parameter family，且全部 hypothesis-only/blocked。该结果支持三类接口独立性，只能作为工程 schema 证据。

补充 `docs/NATIVE_MULTICHANNEL_ABI_SPEC.md`，明确未来逐 GID、逐 EPSC/IPSC 通道的 C ABI、refractory audit、状态改变前拒绝和禁止 signed-current fallback。该文档是设计草案，当前 backend 能力仍 blocked。

在加入重复 `cell_id` guard 后重跑 cycle-119 回归，focused 仍为 288 passed，data-pipeline 仍为 509 passed。`integration_audit_04` 绑定了本轮最新 source hashes，9 项工程门通过。

## 2026-12-29 19:45 UTC · cycle-120 原生连续电导 ABI 与载频相位门

读取了两份新附件及三窗口只读交接。窗口一、二、三均完成附件到源码的对照审查，未修改共享核心。窗口一指出 `phase_locking_value` 缺少载频分辨率 guard。主窗口新增 `dt_ms`/`carrier_hz`/`require_resolved` 参数，在粗步长下抛出 `pulse_phase_unresolved`，新增测试通过。

主窗口在隔离分支实现 `neural_advance_conductance`、`neural_check_conductance_interval` 和 `neural_clear_conductance`。每个 GID 可独立接收 `g_fast`、`g_K`、`g_GABA` nS waveform 及 mV reversal。非法 GID、负电导、非有限值、形状不匹配在状态改变前拒绝。旧 signed-current ABI 保留，未添加 fallback。

实际命令：

```bash
./scripts/run_canonical_python.sh -m pytest -q \
  tests/unit/test_backend_capability.py \
  tests/unit/test_native_conductance_backend.py \
  tests/unit/test_mechanistic_backend_adapter.py \
  tests/unit/test_reference_conductance_integrator.py \
  tests/unit/test_tus_bidirectional.py \
  tests/unit/test_full_network_runner.py \
  tests/unit/test_full_network_mechanism.py \
  tests/unit/test_full_network_route_controls.py \
  tests/unit/test_full_network_thermal_route.py \
  tests/unit/test_dn_tus_metrics.py \
  tests/unit/test_synaptic_replay.py \
  tests/unit/test_dn_tus_mechanistic_runtime.py \
  tests/unit/test_dn_tus_mechanistic_stimulation.py \
  tests/unit/test_dn_tus_mechanistic_validation.py
```

结果为 `151 passed`。首次整合收据把窗口 `result=PASS_WITH_LIMITATION` 当成失败，随后修正并保留失败收据。最终整合见 `cycle_120/integration_audit_05/receipt.json`，4 项独立复核与三窗口审查均通过工程门。当前 `continuous_external_conductance=true` 只代表工程 transport，calibrated prediction、SCA profile、TUS dose/efficacy 和 behavior 仍 blocked/Stop。全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

cycle-120 在加入单步 exact reference equation 测试后重新运行，最新结果为 `151 passed`。旧的 150 passed stdout 和首次整合失败/修正收据保留不覆盖，最新独立复核为 `regression_02/independent_recheck_04.json`，最新整合为 `integration_audit_05/receipt.json`。

cycle-120 宽回归先发现当前 freeze manifest 因 backend capability 源哈希变化而失败，失败 stdout 保留在 `regression_03/`。旧 freeze 原件复制到 `freeze_update_01/freeze_manifest_before_cycle120.json`，刷新后的当前 freeze 及变更收据通过，随后宽回归为 `2754 passed`。最终整合更新为 `integration_audit_06/receipt.json`，未提升科学证据等级。

补充编译检查：标准 `cc -std=c99 -Wall -Wextra -fPIC -shared ...` 成功但报告既有 `emit()` 中的 misleading-indentation warning。`-Werror` 版本因此失败，输出和退出码保留在 `cycle_120/native_conductance_abi_01/cc_werror_failed.*`，未修改该无关旧格式问题。canonical Python wrapper 编译和 2754 项回归均通过。

最终 integration receipt 更新为 `cycle_120/integration_audit_07/receipt.json`，加入标准 C wall compile、`-Werror` 失败记录存在性和全局边界门。`-Werror` 失败仅由既有 misleading-indentation warning 触发，未被当作生物或数值验证。

修复了 `emit()` 旧的 misleading-indentation 格式问题，逻辑不变。`-Wall -Wextra -Werror` 现在通过，随后 focused 151 passed、full-network/TUS broad 2754 passed。最终整合收据更新为 `cycle_120/integration_audit_08/receipt.json`。此前的 `-Werror` 失败仍保留在 `native_conductance_abi_01/cc_werror_failed.*`。

## 2026-12-29 20:10 UTC · cycle-121 sensory IO_L coverage contract

**目的**：修复窗口三指出的 sensory route 覆盖缺口，防止 `MF_L` 代表性注入被误写成 `MF_L+IO_L` 多目标声场。

**修改**：

- `route_controls.py` 新增 `_route_target_coverage`，在 manifest 与 runner 之间生成 declared/representative/uncovered ledger。
- 多目标 synthetic route control 默认 fail-closed，只有显式 `allow_representative_only_synthetic=True` 才保留工程代表性 smoke。
- `run_route_controls` 的每条非 sham receipt 和顶层 receipt 都记录未覆盖目标。sensory route 的 `IO_L` 明确列为 uncovered。
- 未修改 manifest、声学参数、疾病 profile、原始数据和历史结果。

**依据**：TUS 任务书要求 route、target、transfer 和声学覆盖分开，原始证据报告没有小鼠 LCN 细胞特异声学响应或耳蜗路径标定。该 patch 是工程合同收紧，不是生物学机制假设。

**测试/复核**：route/coverage 单元测试 `19 passed`，`audit_tus_route_target_coverage.py`、`verify_tus_route_target_coverage.py` 和直接 route smoke 均通过。独立收据见 `cycle_121/sensory_io_coverage_01/independent_recheck.json`。

**失败记录**：首次旧测试未传显式 opt-in，18 passed/1 failed，错误为 `multi-target synthetic route control requires a population-wise field map or explicit representative-only opt-in`。失败记录保存在同目录，后续测试明确表达了代表性工程意图。

**去留/边界**：sensory route Keep as engineering route contract，IO_L cellular transfer Revise/blocked；无证据升级。全局仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

## 2026-12-29 20:22 UTC · cycle-121 adapter→runner integration

**触发问题**：窗口一指出 `mechanistic_backend_adapter` 由于 capability=true 会返回 ready，但没有生产调用链把 packet 交给 `FullNetworkRunner`。若不修复，ABI 的存在会被误写成机制模块已经集成。

**修改前**：adapter 只生成 cell-type `ConductancePacket`，runner 只调用 `NeuralCircuit.advance`；没有 `conductance_binding` 参数，也没有 runner receipt 记录连续电导传递。

**修改后**：

- 新增 `NetworkConductancePacket`，逐 GID、逐通道保存三个 nS 波形和 mV reversal。
- 新增 `expand_binding_to_network_packet`，严格要求三个 canonical DN cell type、排序唯一 GID、精确 dt/duration 和只读数组。
- `FullNetworkRunner.run_raw(..., conductance_binding=...)` 显式展开并逐 neural step 调用 `NeuralCircuit.advance_conductance`。
- 禁止与旧 signed-current、generic TUS gain 混用，禁止 sham route、缺失 ready binding 或不完整时间轴。receipt 记录 call-chain、目标 GID 数、调用次数和完整 tick 覆盖。

**依据**：任务书要求真实 conductance-LIF 后端、三类细胞独立状态和禁止 signed-current fallback。该修改只实现软件调用链，不为 TUS 或 SCA 赋予生物参数。

**测试/复核**：`tests/unit/test_mechanistic_backend_runner_integration.py` 3 passed，原 adapter/native/runner 回归 27 passed。直接 runner receipt 和独立复核见 `cycle_121/conductance_runner_integration_01/`。

**失败记录**：首次测试把 manifest/backend 的三类 DN GID 总数误写为 192，实际为 374。错误断言被修正，失败保留于 `FAILED_ATTEMPT_gid_count.md`。

**去留/边界**：continuous external conductance transport Keep as engineering capability，adapter→runner integration Keep as engineering. 三类 TUS response、SCA profile、声学标定、剂量/疗效和行为闭环仍 Revise/blocked/Stop。全局状态保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

## 2026-12-29 20:30 UTC · cycle-121 broad regression closure

本轮在 adapter→runner 和 sensory IO_L patch 后按 cycle-120 同一 broad 命令重跑，并加入新集成测试，结果 `2759 passed in 147.29s`。`broad_regression_01/independent_recheck.json` 核对退出码、stdout、sensory recheck、conductance recheck 和 manifest hash，全部通过。`integration_audit_09/receipt.json` 通过 6 项工程整合门。

本轮只证明软件合同没有被破坏，不能支持 SCA、TUS 细胞机制、声学剂量、疗效或行为闭环。全局边界保持不变。

## 2026-12-29 20:34 UTC · cycle-121 PC→LCN factorization

窗口二提案已被主窗口接受为最小接口修正。新增三个必填 PC→LCN factor，旧 shared wrapper 保留为 compatibility fixture。参数边界分别是 `[0,1]`，local inhibitory compensation 仍是独立 `[0,2]`。没有设置生物学默认值，也没有修改 manifest 或激活 SCA profile。

文献依据记录于窗口二 proposal：Person & Raman 2012、Najac & Raman 2015、Husson et al. 2014 支持不同 PC/深核细胞和抑制来源需要分开表示，Mayoral-Palarz 2022 不提供当前三类 LCN 的联合校准。结果仍为 hypothesis-only。

`tests/unit/test_mechanism_profiles.py`、`test_full_network_mechanism.py`、`test_full_network_exchange_origin.py` 共 50 passed。独立 fixture/recheck 通过，失败记录保留：首次 JSON 写入遇到 mappingproxy，首次 recheck 遇到 0.6400000000000001 与 0.64 的精确比较。

## 2026-12-29 20:42 UTC · cycle-121 final integration after PC factorization

PC factorization 修改后重新绑定当前源码，按含 `test_mechanism_profiles.py` 的 broad 命令完成 `2777 passed in 145.36s`。`broad_regression_02/independent_recheck.json` 和 `integration_audit_10/receipt.json` 全部通过。

该结果只确认工程合同、adapter→runner 调用链、route coverage ledger 和独立 PC factor 接口之间的一致性。没有打开任何真实声学、细胞、SCA、治疗或行为证据门。

## 2026-12-29 20:52 UTC · cycle-121 current-source closure

GID receipt hash 的类型语义修正后，完整当前源码回归重新绑定，`2777 passed in 144.92s`。最终工程整合为 `integration_audit_11`，所有检查通过。该版本可作为下一轮真实数据接入前的工程候选，但仍不是生物学验证版本。


## 2026-12-29 20:55 UTC · cycle-122 coordination closure

主窗口核对了当前三个窗口、最新交接、manifest 和 cycle-121 工程收据。新的协调收据为 `multi_window/coordination_audit_170/receipt.json`，窗口一、二、三均通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

本轮只更新状态指针，没有修改网络图、manifest、疾病 profile、canonical TUS route、原始数据或历史结果。cycle-121 的 `2777 passed` broad regression 和 `integration_audit_11` 继续作为当前工程收口。三个窗口仍为 `PASS_WITH_LIMITATION`。

当前全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。continuous conductance transport 和 adapter→runner call-chain 只获得工程 Keep。三类 LCN response、PC→LCN factorization、sensory `IO_L`、grouped exchange、thermal、SCA subtype、TUS dose/efficacy 和行为闭环的去留未升级。

未重复 broad regression，也没有活跃的 DN_SCA_TUS 前台仿真进程。


### 2026-12-29 20:59 UTC · cycle-122 focused recheck

在文档状态纠偏后，按当前 Python 3.10 canonical 环境运行与本轮边界直接相关的轻量回归。`test_model_card_manifest_consistency.py`、`test_backend_capability.py`、`test_mechanistic_backend_adapter.py`、`test_mechanistic_backend_runner_integration.py`、`test_native_conductance_backend.py`、`test_tus_bidirectional.py` 和 `test_full_network_route_controls.py` 共 `59 passed`，独立重复命令再次为 `59 passed`。输出和哈希见 `cycle_122/coordination_closure_01/`。

该回归只验证 manifest、连续电导 ABI、adapter→runner 调用链、路线覆盖和 fail-closed 合同。它没有加入真实数据，没有重跑 broad regression，也没有提升任何 SCA、TUS、剂量、疗效或行为证据。


### 2026-12-29 21:04 UTC · cycle-123 十项目标完成审计

按当前目标的十项优先级逐项核验了固定图、事件时序、分群交换、EPSC/IPSC 重放、亚型模板、四路线、动物留出、行为设计、收据和测试。机器可读收据和中文报告位于 `cycle_123/goal_completion_audit_01/`。

审计结论是工程框架基本完成，但科学完成声明不允许。分群机制交换仍受单目标 replay 限制，native multi-cell EPSC/IPSC ABI 未实现，亚型和动物数据为空，IO_L 的 target-specific field、绝对压力、温升、细胞 transfer、active-sham 和行为闭环仍缺失。
## 2026-12-29 21:29 UTC · cycle-124 native multi-channel EPSC/IPSC transport

**触发问题**：cycle-123 审计确认 `MultiChannelSynapticPlan` 只能生成逐细胞 packet，不能提交 canonical C backend。单目标 replay 下的群体 `delta_input=0` 不能用于排除突触机制。

**实施**：在不改变 legacy `neural_advance` 或连续 TUS conductance ABI 的情况下，新增独立 `neural_advance_multi`、`neural_check_multi_interval` 和 `neural_clear_multi`。每个 GID 接收自己的 inward-positive EPSC/IPSC `(channel, step)` 数组，入口在任何状态改变前检查 GID、有限性和数组时序。Python wrapper 返回四列逐通道 charge 和 refractory raster。`MultiChannelSynapticPlan` 通过 `expand_multichannel_synaptic_plan` 解析注册 GID，`FullNetworkRunner.run_raw(..., multi_synaptic_plan=...)` 逐 neural step 调用 native ABI，禁止与 TUS conductance 或 signed-current 混用。

**测试与复核**：`scripts/research/audit_cycle124_native_multichannel.py` 通过两通道独立 waveform、零 packet 事件等价、非法 GID fail-before-state-change 和 capability source audit。C `-Wall -Wextra -Werror` 通过。收据见 `cycle_124/native_multichannel_abi_01/receipt.json`。

**证据边界**：这是工程递送能力，未引入真实 EPSC/IPSC、动物身份、SCA 亚型、声学标定或 TUS transfer。不能把 charge、refractory 或 synthetic packet 写成真实突触贡献。全局仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

**去留**：native multi-channel transport Keep as engineering capability。grouped mechanism exchange Revise。SCA profile、TUS dose/efficacy 和 behavior closed loop 的原有 blocked/Stop/Rebuild 状态不变。


## 2026-12-29 21:29 UTC · cycle-124 native multi-channel EPSC/IPSC transport

**触发问题**：cycle-123 审计确认 `MultiChannelSynapticPlan` 只能生成逐细胞 packet，不能提交 canonical C backend。单目标 replay 下的群体 `delta_input=0` 不能用于排除突触机制。

**实施**：在不改变 legacy `neural_advance` 或连续 TUS conductance ABI 的情况下，新增独立 `neural_advance_multi`、`neural_check_multi_interval` 和 `neural_clear_multi`。每个 GID 接收自己的 inward-positive EPSC/IPSC `(channel, step)` 数组，入口在任何状态改变前检查 GID、有限性和数组时序。Python wrapper 返回四列逐通道 charge 和 refractory raster。`MultiChannelSynapticPlan` 通过 `expand_multichannel_synaptic_plan` 解析注册 GID，`FullNetworkRunner.run_raw(..., multi_synaptic_plan=...)` 逐 neural step 调用 native ABI，禁止与 TUS conductance 或 signed-current 混用。

**测试与复核**：`scripts/research/audit_cycle124_native_multichannel.py` 通过两通道独立 waveform、零 packet 事件等价、非法 GID fail-before-state-change 和 capability source audit。C `-Wall -Wextra -Werror` 通过。收据见 `cycle_124/native_multichannel_abi_01/receipt.json`。

**证据边界**：这是工程递送能力，未引入真实 EPSC/IPSC、动物身份、SCA 亚型、声学标定或 TUS transfer。不能把 charge、refractory 或 synthetic packet 写成真实突触贡献。全局仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

**去留**：native multi-channel transport Keep as engineering capability。grouped mechanism exchange Revise。SCA profile、TUS dose/efficacy 和 behavior closed loop 的原有 blocked/Stop/Rebuild 状态不变。

**复核纠偏**：窗口二发现 direct C conductance 入口原先只检查 TUS channel，未检查 synaptic channel。主窗口补上 cross-ABI 互斥 guard，并重跑 `-Wall -Wextra -Werror` 与独立 cycle-124 audit。最新 receipt 增加 `TUS_and_multi_channel_native_entries_are_mutually_guarded`，source hash 已重新绑定当前 kernel。

**runner 复审纠偏**：窗口三发现普通 `dt=0.1 ms` 下 `_steps(duration_ms, float(dt))` 可能因浮点余数拒绝 1.0/2.1 ms 窗口。主窗口改用 `_ps` 精确时钟，并在 runner 入口前移 synaptic replay 模式冲突检查。为避免 synthetic-zero-drive 造成路线语义混用，multi-synaptic plan 与 active TUS exposure 现在无条件互斥。当前冻结 kernel 为 `e4de94a95be82d24073b2ad461487dd53c85556a2624cdd46eaa0a25b15e71dd`，主窗口独立 receipt 已重建并包含上述检查。窗口复核中旧 hash 收据保留为 stale artifact。

**身份门补充**：窗口二指出 multi-channel 展开此前只校验 sidecar 结构，未把 animal packet 的 postsynaptic identity 与目标群体绑定。主窗口新增 `expected_postsynaptic` 校验，`DN_E`、`DN_I_local`、`DN_I_NO` 分别绑定 `Lat_E_L`、`Lat_I_local_L`、`Lat_I_NO_L`。cycle-124 最终独立 receipt 新增 `animal_identity_sidecar_matches_target_population`，仍只属于 engineering-only。

**canonical 回归**：在 Python 3.10.12 下运行 native multi-channel/backend/synaptic/runner 聚焦测试，结果 `44 passed in 8.54s`。随后加入 TUS/backend/route 相关测试，结果 `85 passed in 10.36s`。输出和 receipts 见 `cycle_124/native_multichannel_abi_01/`。这两轮只证明工程合同。

**完整 unit 回归记录**：canonical Python 3.10.12 执行 `pytest -q tests/unit`，结果 `3229 passed, 43 failed, 14 errors in 759.24s`。失败集中在历史 SCA1/WHS 资料、公开数据访问、旧 freeze hash 和 fail-closed 审计。新 ABI 44 项和 TUS/backend/route 85 项 focused regression 全部通过。保留 `full_unit_regression.stdout` 与 receipt，不用宽回归的失败/通过混写科学结论。

**生产调用链 smoke**：canonical Python 3.10.12 实际运行 `FullNetworkRunner.run_raw`，两个不同 synthetic EPSC/IPSC channel 进入两个 `Lat_E_L` GID，2.5 ms H_sham run 的 receipt 为 `verified_native_engineering_transport`。首次 2.0 ms 等长窗口因 right-edge trailing step 被 fail-closed，失败记录保留。成功 smoke 仍是 engineering-only，不是生物学验证。

**runner 单元测试补充**：将两个 GID 的生产调用链 smoke 固化为 `test_runner_production_call_chain_delivers_two_distinct_channels`。canonical Python 3.10.12 下 native multi-channel focused suite `45 passed in 8.59s`，TUS/backend/route suite `86 passed in 10.60s`。这仍是工程验证。

## 2026-12-29 22:15 UTC · cycle-125 multi-channel mechanism exchange

**触发问题**：cycle-124 已经能把逐 GID EPSC/IPSC packet 送进 native backend，但 `NetworkState` 和 `exchange_origin` 仍只携带 `CurrentDrive`/`CommonSynapticDrive`。四状态机制交换因此不能真正比较群体 multi-channel input axis。首次把该路径接入 `record_inputs=True` 时，source audit 报告 `inconsistent source observations: merged peak`，失败记录保存在 `cycle_125/multichannel_exchange_01/FAILED_ATTEMPT_record_inputs_before_stats_pointer.md`。

**修改**：`NetworkState`、`_run_state` 和 DD/UD/DU/UU 构造新增 `multi_synaptic_plan`。`exchange_origin` 现在检查 plan 的共同时间轴、逐通道数组哈希和 resolved GID，排除依赖内在轴的 refractory/charge 字段。native C multi ABI 显式传递端口 stats 指针，并在 interval check 中核对指针身份，恢复 `record_inputs=True` 的常规端口观察审计。`exchange_checks` 将 multi packet 识别为逐 neural-step 时钟。

**验证**：`cc -std=c99 -Wall -Wextra -Werror -fsyntax-only` 通过。canonical Python 3.10.12 下 `test_native_multichannel_synaptic.py`、`test_full_network_mechanism.py` 和 `test_full_network_exchange_origin.py` 共 `40 passed`，同一命令独立重复后仍为 `40 passed`。四状态测试确认 DD/DU 共享疾病输入哈希，UD/UU 共享另一输入哈希，端口源审计通过，且工程代数闭合。

**去留/边界**：native multi-channel transport 与四状态 plumbing **Keep（工程能力）**。multi-channel `delta_input` 仍只能解释为工程输入包差异，不能归因于 MF、PC、IO、local 或 NO，也不能支持 PC→LCN、SCA 或 TUS 结论。真实共同时间轴、细胞身份、动物级 split/holdout、匹配 SCA 亚型和声学响应资料仍缺失。全局继续 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

跨模块回归补充覆盖 `native_conductance`、`mechanistic_backend_runner_integration`、`synaptic_replay`、`tus_bidirectional` 和 `route_controls`，共 105 passed，独立重复仍为 105 passed。该结果只排除 ABI 和路由回归，不提升生物学证据等级。

完整 `tests/unit` 回归重新绑定当前源码，结果 `3232 passed, 43 failed, 14 errors`。新增通过数来自本轮 3 个测试，失败/错误仍集中于历史 SCA1/WHS 公开资料缺失、旧 freeze hash、只读权限和 fail-closed 资产审计。该宽回归退出码为 1，相关 stdout 与 receipt 已封存，不能与本轮 40/105 项 focused 通过混写。

cycle-125 修改后运行 `coordination_audit_171`，三个窗口均通过，manifest hash 未变，历史 3 项 fraction mismatch 仍为 stale artifact。协调结果只支持 provenance，不提升科学证据。

cycle-125 读出补充：`NetworkMechanismResult.synaptic_readouts` 现逐状态保留 multi-channel EPSC/IPSC signed/absolute charge 和 refractory 排除 tick，明确 `source_attribution=none_without_pathway_identity`。更新后 105 项跨模块回归及独立重复均通过。

补充 full-network runner、endpoint、exchange identity 和 readout tests 共 257 passed，确认 multi-channel readout 字段没有破坏既有交换合同。

cycle-124 ABI 审计脚本在 cycle-125 当前源码上复核通过。历史 cycle-124 receipt 保留原冻结 hash，不覆盖历史版本，当前多通道证据只引用 cycle-125 收据。

新增 `synaptic_readouts` 后再次运行完整 `tests/unit`，结果仍为 `3232 passed, 43 failed, 14 errors`，与前一轮无新增失败类别。宽回归退出码 1，失败继续归类为历史 SCA1/WHS 资产和旧权限/hash 门问题。

新增并独立重复运行 `scripts/research/audit_cycle125_multichannel_exchange.py`，两次均通过，核对四状态输入轴、source split、逐通道 readout 和代数闭合。脚本 receipt 明确不作突触来源或生物机制归因。

补充 no-packet synaptic readout 的负向断言后，105 项 focused suite 和独立重复仍通过，receipt 已重新绑定当前测试 hash。

## 2026-12-29 23:04 UTC · cycle-125 收口复核与当前指针纠偏

**目的**：在不启动新的大规模仿真、不改变 manifest、疾病 profile 或原始数据的前提下，核对 cycle-125 之后的当前证据指针、收据完整性和最小工程回归。

**执行**：

- `sha256sum -c research/full_network_rebuild_20261219/cycle_125/multichannel_exchange_01/SHA256SUMS`：全部收据文件通过。
- `./scripts/run_canonical_python.sh scripts/research/audit_cycle125_multichannel_exchange.py`：通过，`engineering_only=true`，`delta_input_engineering=1.0`，`source_attribution=none_without_pathway_identity`。
- 相关 native multi-channel、mechanism、origin、exchange identity、readout、runner、TUS route 和 bidirectional 测试：`302 passed`。
- `git diff --check`：通过。

**文档纠偏**：`TUS_PHASE_STATUS_20261229.md`、`TUS_REQUIREMENT_COMPLETION_MATRIX_20261229.md` 和 `TUS_MODULE_REFACTOR_AUDIT_20261229.md` 的当前指针已统一到 `cycle_125/multichannel_exchange_01/receipt.json` 与 `multi_window/coordination_audit_171/receipt.json`。cycle-124 继续保留为历史工程记录，未覆盖历史失败记录。

**边界**：本轮没有新增真实动物样本、SCA 亚型、声压、温升、细胞 transfer 或行为数据。`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false` 保持不变。未提升 SCA 机制、TUS 方向、剂量/疗效或行为闭环证据等级。

## 2026-12-29 23:05 UTC · coordination_audit_172

更新当前文档指针后重新运行三窗口协调审计。`coordination_audit_172/receipt.json` 为 `passed=true`，window_01、window_02、window_03 均通过，manifest SHA-256 保持 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。3 项历史 fraction mismatch 继续作为 stale artifact 保留，当前 smoke contract 一致。该审计仅验证交接和 provenance。

## 2026-12-29 23:09 UTC · cycle-126 TUS 路线再审与陈旧审计纠偏

**触发问题**：运行旧的 TUS 路线审计时，双向路线脚本未传入新加入的 `allow_representative_only_synthetic=True`，按当前 coverage guard 预期失败；路径隔离脚本仍断言旧的 `blocked_backend_capability`，而当前 adapter 已升级为 `ready_conductance_transport`。两次失败输出保留在 `cycle_126/tus_route_reaudit_01/`，没有覆盖核心结果。

**修正**：只修改两个研究审计脚本。双向审计现在先验证缺少 representative-only opt-in 会 fail-closed，再显式 opt-in 运行 synthetic representative control，并核对 coverage ledger。路径隔离审计改为接受 `ready_conductance_transport` 或 blocked 状态，但要求 `transport_is_membrane_current=false`、无 signed-current fallback，且 ready 时三类 packet 存在。没有修改 manifest、runner、疾病 profile、TUS 核心模块或原始数据。

**验证**：`cycle_126/tus_route_reaudit_02/receipt.json` 通过，target coverage、transfer gate、bidirectional route control、path isolation 四项审计通过，相关单元测试 `42 passed`，目录 `SHA256SUMS` 全部通过。另一次包含历史 `test_cycle102_current_tus_freeze.py` 的组合测试为 `43 passed, 1 failed`，该失败是旧 freeze 与当前源码不一致，已保留并不计入当前 route re-audit 通过数。

**边界**：continuous conductance adapter 的 ready 只表示工程递送，不表示细胞 transfer、声学标定或 TUS 生物机制。thermal route 仍 blocked，`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false` 保持不变。

## 2026-12-29 23:10 UTC · coordination_audit_173

cycle-126 记录更新后重新运行三窗口协调审计，`coordination_audit_173/receipt.json` 为 `passed=true`，window_01、window_02、window_03 全部通过。manifest SHA-256 保持 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

## 2026-12-29 23:11 UTC · 三窗口独立复核归并

窗口一、二、三分别完成 cycle-125/126 只读复核。固定 scaffold Keep、Golgi 缺口 Revise/blocked、SCA_unspecified 和 PC-loss hypothesis-only、TUS receipt/哈希边界均与主窗口一致。窗口二再次确认完整 unit 回归 `3232 passed, 43 failed, 14 errors`，不能写成全库通过。窗口三的 31/31 consistency 检查通过。无核心源码、manifest、疾病 profile 或原始数据修改。

## 2026-12-29 23:11 UTC · coordination_audit_174

归并三窗口复核后，`coordination_audit_174/receipt.json` 重新通过。window_01、window_02、window_03 均通过，manifest SHA-256 保持 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

## 2026-12-29 23:17 UTC · cycle-127 五路线目录契约

**缺口**：任务书要求 direct-LCN、sensory-auditory、off-focus、thermal、sham 五条竞争路线。现有 manifest 正确只注册四条可执行工程路线，thermal 独立 fail-closed，但缺少统一的五路线目录。

**修改**：新增 `src/dn_sca_tus/full_network/tus_route_catalog.py` 和 `tests/unit/test_tus_route_catalog.py`。目录将五条路线、目标群体、执行层、状态和阻断理由显式分开。thermal 不进入 canonical manifest，`require_executable_route("thermal")` 在进入 runner 前阻断。没有新增温度到 pA/nS 的映射。

**验证**：`tests/unit/test_tus_route_catalog.py` 与相关 TUS/route/thermal/bidirectional 测试共 `47 passed`。独立审计收据见 `cycle_127/tus_route_catalog_01/receipt.json`，五项 catalog checks 全部通过。一次错误地对 JSON `sha256.json` 使用 `sha256sum -c` 的失败记录保留在该目录，随后使用 JSON-aware digest check 验证通过。

**边界**：该修改只完善路线 provenance 和 fail-closed 入口，不提升声学、细胞 transfer、SCA、TUS 疗效或行为证据。

## 2026-12-29 23:23 UTC · cycle-127 独立复核与协调审计 175

在文档补充后重新执行路线目录审计和轻量回归。`tus_route_catalog_02/receipt.json` 五项 catalog checks 全部通过，四条 executable manifest route 与 thermal blocked contract 一致。canonical Python 3.10.12 下运行 `test_tus_route_catalog.py`、route controls、thermal route 和 bidirectional 测试共 `47 passed`，`git diff --check` 通过。`coordination_audit_175/receipt.json` 中三个窗口均通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。本轮没有修改 manifest、疾病 profile、原始数据或核心 transport，也没有新增真实动物或声学证据。

文档落盘后再次运行 `coordination_audit_176/receipt.json`，三个窗口和 manifest 哈希仍通过，`git diff --check` 退出码为 0。

模型卡、README 和复现说明补充 cycle-127 五路线入口与 thermal blocked 边界。文档一致性、路线目录、route controls、thermal 和 bidirectional 聚焦回归共 `50 passed`，`git diff --check` 通过。该文档更新没有改变代码、manifest、疾病 profile 或科学证据等级。

同步文档后再次运行 `coordination_audit_177/receipt.json`，三个窗口通过，manifest SHA-256 未变，历史 fraction mismatch 仍是 stale artifact。

路线文档中的收据指针已从早期 `tus_route_catalog_01` 纠正为当前独立复核 `tus_route_catalog_02`，早期收据保留为历史记录。再次运行文档/路线聚焦回归仍为 `50 passed`。

又纠正了 REPRODUCIBILITY 中关于 backend 能力的过时措辞，并在 TUS 审计文档标注 cycle-110 的 blocked 状态为历史快照。当前事实仍是 `ready_conductance_transport` 工程能力，校准和生物学验证保持 blocked。聚焦回归再次为 `50 passed`。

cycle-127 追加独立路线边界复核：`route_target_coverage_recheck` 保持 `representative_engineering_controls_only`，`path_isolation_recheck` 的 11 项检查全部通过。该复核确认 `IO_L` 和偏焦未覆盖目标仍显式留在 uncovered ledger，thermal 没有生成电流或电导，未改变任何科学证据等级。

最终文档落盘后运行 `coordination_audit_179/receipt.json`，三个窗口通过，manifest SHA-256 未变，历史 mismatch 继续是 stale artifact。

又纠正 README 和 MODEL_CARD 中把历史 cycle-16 2,660 项目标回归写成当前全库状态的措辞。当前全量 unit 结果明确写为 `3232 passed, 43 failed, 14 errors`，历史目标回归单独保留。文档/路线聚焦回归为 `50 passed`。

文档同步后 `coordination_audit_180/receipt.json` 通过，三个窗口和 manifest 哈希保持一致。

## 2026-12-29 23:46 UTC · cycle-128 当前源码工程读出与机制反例

在隔离目录运行了 seed=23、1 s、dt=0.1 ms 的当前源码工程读出。`engineering_readouts_current_01` 和 `condition_readouts_current_01` 的固定图、双向 signed-transfer 和 synthetic boundary 均通过。Lat_E 工程读数为 H_sham 11.933 Hz、D_sham 13.609 Hz、D_TUS inhibit 11.493 Hz、D_TUS excite 15.778 Hz，不能解释为动物结果。

`mechanism_identifiability_current_01` 比较了两个不同参数集合，firing rate、CV2、ISI-CV 和长暂停四个读出均在预声明工程容差内，状态为 `non_identifiable_under_declared_readouts`。该阴性结果支持停止静态调参并优先采集 PC 诱发 IPSC、局部抑制、共同事件时间轴和动物级留出。cycle-128 仍保持 `SCA_unspecified`、零真实样本和未完成生物学验证。

随后运行 `mechanism_competitor_matrix_current_01`，在 6 个候选、3 个 seed 和 100 ms 窗口下完成 20 条工程记录。PC-loss-only、PC-loss+intrinsic compensation、low-rate competitor 和 IO-intrinsic competitor 的群体方向可区分，但没有动物级误差或独立留出，不能选择 SCA 机制。该结果支持保留竞争模型并停止按单一输出调参。

cycle-128 记录归档后运行 `coordination_audit_182/receipt.json`，三个窗口通过，manifest SHA-256 未变。

cycle-128 发现 `audit_dn_tus_selectivity.py` 依赖的历史 `results/*/metrics/dn_tus_effects.csv` 不在当前工作树。原脚本的 `StopIteration` 已改为显式 `blocked_missing_historical_results` 收据，保留协议选择性表并列出 10 个缺失结果目录。新增测试与机制/TUS 聚焦回归共 `65 passed`。该修复没有把缺失资料当成零效应。

修复归档后 `coordination_audit_183/receipt.json` 通过，三个窗口和 manifest 哈希保持一致。

## 2026-12-29 23:59 UTC · cycle-129 adapter provenance repair

**触发问题**：实际 `enhancement_direct_gain.json` 机制协议在 canonical conductance adapter 中已经可以返回 `ready_conductance_transport`，但 runtime metadata 没有传递协议的 `blocked_hypothesis_only` admission 状态，导致收据 `source_status=unknown`。该问题会削弱来源边界的可追溯性，已保留失败记录于 `cycle_129/adapter_provenance_current_01/FAILED_ATTEMPT_source_status_unknown.md`。

**修复**：`src/dn_sca_tus/stimulation/mechanistic_runtime.py` 仅在 runtime metadata 中加入 `status=protocol.status`。没有改变波形、参数、manifest、runner、TUS 路线或原始资料。adapter 现对实际协议写出 `source_status=blocked_hypothesis_only` 和 `source_evidence_level=hypothesis_only`。

**验证**：`test_dn_tus_mechanistic_runtime.py`、`test_mechanistic_backend_adapter.py`、`test_mechanistic_backend_runner_integration.py`、backend/TUS/route/selectivity 相关测试共 `73 passed`。独立实际协议收据见 `cycle_129/adapter_provenance_current_01/receipt.json`，三类 packet、无 signed-current fallback、无膜电流传输和 `biological_validation=false` 均通过。`coordination_audit_184` 通过，manifest SHA-256 未变。

**证据边界**：这是 provenance 和工程 ABI 修复。`ready_conductance_transport` 不等于真实细胞 transfer，协议仍为 `blocked_hypothesis_only`，不打开 SCA 机制、声学剂量、TUS 疗效或行为验证门。

`coordination_audit_185/receipt.json` 在 cycle-129 文档和 provenance 修复后重新通过，三个窗口均通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。

cycle-129 还修正了 `scripts/research/audit_mechanistic_backend_adapter.py` 的陈旧断言。审计现在要求当前 backend 为 `ready_conductance_transport`，同时要求协议来源仍为 `blocked_hypothesis_only / hypothesis_only`，且没有 signed-current fallback 或膜电流替代。脚本两次独立运行均通过，收据位于 `cycle_129/adapter_audit_script_01/` 和 `adapter_audit_script_01_recheck/`，独立比较见 `independent_recheck.json`。旧的 blocked-backend 语义仅作为历史收据保留。

最终文档和审计脚本更新后，`coordination_audit_186/receipt.json` 重新通过，三个窗口均通过，manifest SHA-256 未变。

cycle-129 最终组合回归覆盖 native multi-channel、四态机制交换、runner、conductance adapter、synaptic replay、TUS route 和 selectivity，共 `368 passed`。stdout、receipt 和哈希见 `cycle_129/combined_regression_01/`。该结果只证明工程接口与 fail-closed 合同，不是生物学验证。

## cycle-130 目标完成审计刷新

重新按持续目标十项优先级核对当前工作树。cycle-129 已将 native multi-channel 和 DD/UD/DU/UU 输入交换推进到工程完成，但真实突触来源、SCA 亚型、绝对声学、温升、细胞 transfer、动物级留出和行为闭环仍缺失。当前总判定为 `engineering_partial_scientific_incomplete`，机器可读审计见 `cycle_130/goal_completion_audit_current_01/receipt.json`。

## cycle-130 conductance reference-integrator audit

新增三通道多步 native/reference 数值一致性测试。明确亚阈值条件下，`g_fast`、`g_K_US` 和 `g_GABA_tonic` 同时递送时 native C exponential-midpoint 更新与独立参考积分器一致，测试为 `6 passed`。三次测试构造失败均保留在 `cycle_130/conductance_reference_recheck_01/`，其中一次明确证明阈值复位与无尖峰参考方程不可直接比较。加入该审计后组合回归为 `369 passed`，没有改变任何科学证据等级。

cycle-130 又加入 Euler native solver 的三通道参考积分一致性测试。exponential-midpoint 与 Euler 两种求解器共 `7 passed`，组合工程回归更新为 `370 passed`。该更新只验证数学/工程数值合同，不改变任何科学证据等级。

在 3 个独立计算 seed（37、38、39）上分别复算 exponential-midpoint 和 Euler native/reference conductance 更新，共 6 个亚阈值案例，最大绝对误差 `2.84e-14 mV`。该独立 seed 复算见 `cycle_130/conductance_reference_recheck_01/independent_seed_recheck.json`，只支持数值实现一致性。

cycle-130 数值审计与文档更新后，三窗口协调审计 `coordination_audit_187/receipt.json` 通过，manifest SHA-256 未变。

## cycle-130 TUS path-isolation recheck

将独立路径复核脚本从历史只接受 `blocked_backend_capability` 修正为同时接受当前 `ready_conductance_transport`，但要求三类 packet、`blocked_hypothesis_only / hypothesis_only` 来源状态、无 signed-current fallback 和 `transport_is_membrane_current=false`。当前路径隔离审计和独立 source-hash recheck 均通过，收据见 `cycle_130/path_isolation_current_02/`。首次预创建输出目录导致的 `FileExistsError` 保留在 `path_isolation_current_01/FAILED_ATTEMPT_existing_output.md`。

path-isolation 收口后，最新三窗口协调审计 `coordination_audit_188/receipt.json` 通过，manifest SHA-256 未变。

cycle-130 生成当前工程状态汇总 `cycle_130/CURRENT_ENGINEERING_STATUS_zh.md`。该汇总按模块给出 Keep/Revise/Stop/Rebuild 决定，并明确当前仍不能作 SCA、TUS 疗效或行为结论。

cycle-130 新增 22 项最终交付物索引 `cycle_130/deliverable_index.json`。索引逐项绑定当前证据路径、工程状态和限制，明确 `completion_claim_allowed=false`，避免把工程文件规模误写成科学完成。

cycle-130 边界扫描纠正了一个健康对照标签误报。H_TUS 的 `disease_profile=healthy` 是合法对照标签，D/U 和全局边界仍保持 `SCA_unspecified`。修正后的扫描检查 12 个 profile 字段并通过，误报记录保留在 `cycle_130/boundary_scan_current_01/FAILED_ATTEMPT_healthy_control_label.md`。

cycle-130 再次读取原始仓库状态。原始仓库仍保持既有 untracked 目录，主窗口没有编辑、删除、提交、推送或合并这些路径。状态封存在 `cycle_130/original_repo_readonly_status.txt`。

## 2026-12-30 00:43 UTC · cycle-131 三窗口当前一致性复核

主窗口读取附件任务书、原始证据报告、cycle-130 状态和三窗口交接。三个既有窗口分别完成只读 continuation check，没有重复 broad regression、没有启动新网络仿真，也没有修改 manifest、runner、疾病 profile、TUS 核心或原始仓库。

- 窗口一：固定 scaffold Keep as engineering base；Golgi_L 入度 0，Revise/blocked。
- 窗口二：SCA_unspecified 保持；PC→LCN 抑制减少仍为 Revise/hypothesis-only；source attribution blocked。
- 窗口三：四 canonical routes 保持；thermal 未注册且 blocked；adapter 为 ready_conductance_transport，但 source_status 仍 blocked_hypothesis_only，无 signed-current fallback。
- 主窗口 `coordination_audit_189/receipt.json` 和 `coordination_audit_189_cycle131_corrected/receipt.json` 均通过。manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。
- 全局边界不变：`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

本轮还进行了三次只读审计器自检。初次审计的布尔判定、第二次的任务书措辞匹配、第一次主协调的窗口收据 schema 假设均失败，失败记录分别保存在 `cycle_131/final_consistency_audit_01/FAILED_ATTEMPT_audit_logic.md`、`cycle_131/final_consistency_audit_02/FAILED_ATTEMPT_taskbook_marker.md` 和 `multi_window/coordination_audit_189_cycle131/FAILED_ATTEMPT_schema_adapter.md`。修正后的 `cycle_131/final_consistency_audit_03/receipt.json` 与 `multi_window/coordination_audit_189_cycle131_corrected/receipt.json` 通过。审计器失败没有改变模型、数据或科学证据等级。

## 2026-12-30 00:53 UTC · cycle-132 任务书 Phase 0–7 逐项审计

按附件任务书逐项核对当前源码和收据，最终修正版收据位于 `cycle_132/taskbook_requirement_audit_03/receipt.json`，全部列出的证据路径存在。Phase 0 为工程完成，Phase 1–2 为工程完成但校准/声学阻断，Phase 3 为 hypothesis-only blocked，Phase 4 为工程 gate 完成但数据阻断，Phase 5 为工程交换完成但生物归因阻断，Phase 6 为接口级完成，Phase 7 为工程完成但科学未完成。

初次审计的两次失败均保留。第一次将目录证据按文件缺失处理，第二次引用了不存在的声学源码路径。最终审计根据当前实际源码 `src/dn_sca_tus/acoustics/` 修正，未创建虚构文件。该轮没有新增仿真、真实数据或科学主张。

cycle-132 追加了声学模块实际导入检查 `cycle_132/acoustic_module_import_check_01/receipt.json`。canonical Python 3.10.12 下 `dn_sca_tus.acoustics` 和 `acoustics3d` 的 schema/service/sampling/audit 模块均可导入。该检查只验证源码入口，不提供声压、温升或细胞响应证据。

## 2026-12-30 00:56 UTC · 22 项最终交付物路径审计

对 cycle-130 交付物索引逐项核对，22/22 项的登记证据路径均存在。状态计数为 partial 10、blocked 1、engineering_complete 10、engineering_only 1。该审计只证明交付物和证据索引完整，`completion_claim_allowed=false` 与 `scientific_completion=false` 保持不变。

## 2026-12-30 00:58 UTC · cycle-133 TUS/递送聚焦回归

在 canonical Python 3.10.12 下运行 adapter、native multi-channel、route catalog 和 thermal fail-closed 四组聚焦测试，共 `26 passed`。本轮没有修改源码或重复完整回归。收据见 `cycle_133/focused_contract_recheck_01/receipt.json`，证据等级仍为 engineering_only。

## 2026-12-30 01:01 UTC · cycle-134 最终状态锁定

最终状态锁定收据 `cycle_134/final_state_lock_02/receipt.json` 通过。它同时核对 manifest SHA-256、三窗口协调、Phase 0–7 审计、22 项交付物、26 项聚焦回归、目标完成审计、原始仓库只读状态和当前无 pytest 进程。所有工程检查通过，但 `scientific_completion=false` 和 `scientific_completion_allowed=false` 保持不变。

首次锁定脚本的字段和进程匹配错误已保留在 `cycle_134/final_state_lock_01/FAILED_ATTEMPT_lock_fields.md`，修正后没有改变任何模型或证据等级。

## 2026-12-30 01:02 UTC · cycle-135 核心机制合同复核

运行 mechanism profiles、TUS bidirectional 和 full-network mechanism 三组测试，共 `43 passed`。该复核确认 PC→LCN 三目标独立 hypothesis factor、竞争机制接口、excite/inhibit/biphasic 路径和四状态机制合同仍可执行。收据见 `cycle_135/core_mechanism_contract_recheck_01/receipt.json`，没有升级为 SCA 机制或 TUS 生物学结论。

## 2026-12-30 01:03 UTC · cycle-136 合成机制轴探针

在 canonical Python 3.10.12 下实际构造三个独立 PC-loss hypothesis profiles，并对 `Lat_E_L`、`Lat_I_local_L`、`Lat_I_NO_L` 运行 synthetic direct-LCN excite/inhibit transfer。三目标因子、正向电流、负向电流和 synthetic provenance 检查全部通过。收据见 `cycle_136/mechanism_axis_probe_01/receipt.json`。

该探针只验证工程方向和接口，不是病鼠结果，也不是 TUS 疗效或治疗剂量。首次错误导入路径已保留在同目录失败记录中。

## 2026-12-30 01:06 UTC · cycle-137 TUS 任务书再验收

针对根目录新增的《TUS模块重构_Codex执行提示词.md》和《SCA_LCN_TUS_原始证据审计与模型重构报告.md》，在不改变 manifest、疾病 profile、原始资料或网络图的条件下，按 Phase 0–7 的关键 TUS 合同运行一次独立聚焦验收。

执行命令为 `./scripts/run_canonical_python.sh -m pytest -q`，覆盖双向 transfer、mechanistic adapter、runner call-chain、native conductance、多通道突触递送、五路线目录、thermal fail-closed、声学 provenance、机制 profile、route controls 和 fractional consistency。结果为 **101 passed**，退出码 0。独立契约审计和源文件哈希保存在 `cycle_137/tus_taskbook_reacceptance_01/`，收据为 `receipt.json`。

本轮通过的工程合同包括三类 LCN 目标的独立 packet/reversal/waveform、`G_FAST`/`G_K_US`/`G_GABA_TONIC` 的 native conductance 递送、legacy signed-current 与新 binding 的隔离、四条可执行路线和 thermal blocked contract，以及真实数据和生物学验证的关闭状态。

未解决的决定性缺口没有变化：绝对声压和个体 3-D 声场、温升、三类 LCN 细胞特异 response surface、SCA 亚型/年龄匹配病鼠数据、active auditory sham、动物级独立留出和神经—行为闭环仍缺失。该轮只提高工程复现证据，不打开任何 SCA 机制、TUS 剂量、疗效或行为结论。

## 2026-12-30 01:25 UTC · cycle-137 当前冻结哈希纠偏

完整单元回归原始结果为 `3334 passed, 44 failed, 14 errors`。其中直接涉及当前 TUS 冻结的失败是 `cycle102_current_tus_freeze`、`cycle105_requirement_matrix`、`cycle20_current_tus_freeze` 和 `dn_tus_preregistration`。复核发现当前冻结文件中两个源码哈希未随此前已记录的代码更新刷新，cycle-105 当前需求矩阵中若干 evidence hash 也停留在旧收据。该问题是 provenance 漂移，不是数值或生物学失败。

修复仅刷新当前（非历史）cycle-102 freeze manifest 和 cycle-105 current requirement matrix 的 SHA-256 与更新时间。cycle-20/历史冻结仍保留为 drift-failed 记录。随后运行 TUS focused suite 加当前冻结/矩阵检查，共 **105 passed**，收据为 `cycle_137/tus_taskbook_reacceptance_02/receipt.json`。没有修改模型方程、参数、manifest、疾病 profile、原始数据或证据等级。

完整回归中剩余失败/错误主要是工作树缺失的历史开放数据、旧只读权限快照和非本轮资料包，不能用来打开 TUS 或 SCA 结论，已保留原始 stdout 和 rc。

## 2026-12-30 01:36 UTC · cycle-138 机制状态所有权与波形不可变性修复

**触发问题**：`CellConductanceWaveform` 虽为 frozen dataclass，但内部 NumPy 数组仍可原位写入。此前也缺少统一的 `(run_id, neuron_id, mechanism_id)` 状态登记器，无法在工程层拒绝共享可变机制状态。

**修复**：新增 `src/dn_sca_tus/stimulation/state_bank.py` 和 `MechanismStateBank`。它按三元唯一键登记状态，拒绝空键、重复键和缺失状态，提供逐状态 `step/reset` 及深复制 `snapshot/restore`。`CellConductanceWaveform` 现在复制并冻结所有缓冲区，同时检查有限性、等长、时间单调性和非负电导。公共 stimulation API 导出该登记器。没有修改 manifest、runner、疾病 profile、网络图或声学参数。

**验证**：cycle-138 聚焦回归 `94 passed`，独立子集 `29 passed`，`py_compile` 和 `git diff --check` 通过。收据位于 `research/full_network_rebuild_20261219/cycle_138/state_bank_repair_01/receipt.json`，独立输出、失败码和 SHA-256 同目录保存。当前工程冻结更新为 `cycle_138/state_bank_repair_01/freeze_manifest_current_20261230.json`，13 项资产全部匹配。cycle-102、cycle-137 和 cycle-20 历史文件保留，旧冻结漂移未被隐藏。

**限制与下一步**：当前 runtime 仍预计算细胞类型值波形，状态登记器尚未被动态逐 GID 机制产生器调用。未来接入动态机制时，必须在注册 GID 时创建独立状态并以其驱动步进。该轮只提高工程所有权和 provenance 可靠性，不能支持 SCA 机制、超声剂量、细胞 transfer、疗效或行为结论。全局边界保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。

cycle-138 文档更新后运行主协调只读审计 `multi_window/coordination_audit_190/receipt.json`。三个既有窗口均通过，manifest SHA-256 仍为 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。历史 fraction mismatch 仍按 stale artifact 处理，未被当作当前生物学结果。

cycle-138 追加状态范围声明：runtime receipt 现在明确 `mechanism_state_scope=precomputed_cell_type_waveform` 与 `per_neuron_state_registry=not_connected`。这避免把细胞类型值波形误读为逐神经元状态。更新后同一聚焦回归仍为 94 passed，独立子集 29 passed，当前冻结重新核对通过。

状态范围声明落盘后，主协调只读审计 `multi_window/coordination_audit_191/receipt.json` 通过。三个窗口交接和 manifest 哈希保持一致。

cycle-138 状态共享静态审查写入 `cycle_138/state_bank_repair_01/state_ownership_static_audit.json`。审查确认 adapter 对逐 GID 数值矩阵使用独立复制，native backend 有逐 GID 膜状态，但当前机制 producer 仍是按细胞类型预计算，尚未调用 state bank。该风险保留为 major engineering boundary，没有将当前 plan 误称为逐神经元动态机制模拟。

cycle-138 最终一致性收据 `cycle_138/state_bank_repair_01/final_consistency_receipt.json` 通过。当前分支、manifest SHA-256、13 项 freeze assets、coordination_audit_192、窗口状态和全局科学边界均匹配。最终判断保持 engineering-only，`scientific_claims_unlocked=false`。

## 2026-12-30 01:45 UTC · cycle-138 任务书生命周期接口补齐

任务书明确要求 `MechanismStateBank` 提供 `initialize / advance / reset / snapshot / restore`。在保留 `create / step` API 的基础上新增 `initialize` 和 `advance` 兼容别名，全部复用同一重复键、缺失状态和深复制逻辑。新增契约测试后，完整 TUS/状态聚焦回归为 `95 passed`，独立子集为 `30 passed`，当前冻结仍为 13 项且全部匹配。

该变更仅闭合生命周期接口名称，不改变动力学、连接、参数或科学证据等级。动态逐 GID producer 仍未接入 state bank，保持显式暂缓。

生命周期接口更新后，主协调审计 `multi_window/coordination_audit_193/receipt.json` 通过，三个窗口和 manifest SHA-256 保持一致。

cycle-138 扩展了三类 LCN 状态独立性测试，覆盖 `Lat_E_L`、`Lat_I_local_L`、`Lat_I_NO_L` × `g_fast_exc`、`g_K_mech`、`g_GABA_tonic` 共 9 个独立状态实例。更新后完整聚焦回归 `96 passed`，独立子集 `31 passed`。这仍是状态所有权工程证据，未改变 TUS 细胞 transfer 或 SCA 机制状态。

三类 LCN 状态独立性更新后，主协调审计 `multi_window/coordination_audit_194/receipt.json` 通过，三个窗口和 manifest SHA-256 保持一致。

## 2026-12-30 01:49 UTC · cycle-139 任务书生命周期再审计

对任务书中连续状态和三类 LCN 独立状态要求进行源码级再审计。`MechanismStateBank` 的 `initialize/advance/reset/snapshot/restore`、三类目标和三种机制测试、runtime 状态范围声明均通过。收据和报告位于 `research/full_network_rebuild_20261219/cycle_139/taskbook_lifecycle_reaudit_01/`。阶段判断为 Phase 1 state registry engineering_complete，Phase 3 hypothesis-only blocked，Phase 4 data blocked，Phase 5 biological attribution blocked，Phase 7 science incomplete。

cycle-139 文档落盘后主协调审计更新为 `multi_window/coordination_audit_195/receipt.json`，三个窗口均通过，manifest SHA-256 未变。cycle-138 最终一致性收据已同步指向该审计和 cycle-139 任务书再审计。

## 2026-12-30 01:51 UTC · cycle-139 full-network smoke after state-bank changes

运行既有 `run_full_network_rebuild_smoke.py`，四条件 H_sham、D_sham、H_TUS、D_TUS，seed=20261230、20 ms、dt=0.1 ms。四条件均保持 2,576 个单元、50 条动态通路、70,876 条生成边和 46,540 条注册核心边，脚本退出码 0。行为字段仍为 `incomplete=true`、`valid_steps=0`。输出和契约收据位于 `research/full_network_rebuild_20261219/cycle_139/full_network_smoke_state_bank_recheck_01/`。

该 smoke 使用脚本内合成工程暴露值 `500 Pa` 和 `1e-5 nS/Pa`，不代表用户实测声场的绝对压力或治疗剂量。D_sham 使用默认 `SCA_unspecified/unparameterized_neutral`，不能作为病理阴性结果。

full-network smoke 收口后 `multi_window/coordination_audit_196/receipt.json` 通过，cycle-138 最终一致性收据同步记录最新协调和 smoke 指针。

当前工程状态汇总已补充 cycle-138/139 收据指针，避免 cycle-130 文档继续指向旧的协调收口。

工程状态汇总更新后 `coordination_audit_197/receipt.json` 通过，三个窗口和 manifest 哈希未变。

## 2026-12-30 01:53 UTC · cycle-139 动物级留出与突触重放接口复核

运行 cohort、holdout、measurement、conditional prediction、synaptic replay/clocks、calibration contract 和 subtype pair/identity 聚焦测试，共 **544 passed**。该轮确认动物级拆分、holdout freeze/access、输入来源、共同时间轴和未授权数据阻断接口在状态变更后仍可运行。当前没有真实动物记录，不能把接口通过写成独立留出结果。

收据位于 `research/full_network_rebuild_20261219/cycle_139/animal_holdout_recheck_01/receipt.json`，全局边界保持 `SCA_unspecified`、零真实样本和 `biological_validation=false`。

动物级留出接口复核后，`coordination_audit_198/receipt.json` 通过，cycle-138 最终一致性收据同步记录 holdout/replay 收据。

## 2026-12-30 01:55 UTC · cycle-139 机制交换与 EPSC/IPSC 重放复核

运行 DD/UD/DU/UU 交换、对比数学、状态身份、readout provenance、SCA 竞争机制、native multichannel EPSC/IPSC、synaptic replay 和 timing 聚焦测试，共 **381 passed**。该结果确认机制交换和共同时间轴接口仍可执行，但保持 `causal_identification=false`、`biological_validation=false`，不能选择 PC-loss、intrinsic 或输入时序机制。

收据位于 `research/full_network_rebuild_20261219/cycle_139/mechanism_exchange_recheck_01/receipt.json`。

机制交换与 replay 复核后，`coordination_audit_199/receipt.json` 通过，cycle-138 最终一致性收据同步记录该复核。

## 2026-12-30 01:56 UTC · cycle-139 TUS 路线与声学准入复核

实际路径修正后，direct/sensory/off-focus/sham 路线、target coverage、fraction consistency、bidirectional transfer、acoustic provenance、formal calibration gate、native conductance 和 reference integrator 共 **87 passed**，13 个 matplotlib 兼容性 warning，退出码 0。首次错误引用不存在测试路径的失败记录保存在同目录。

该复核继续保持 thermal 未注册 canonical manifest、相对声场未转换为绝对压力、无 TUS 剂量或疗效结论。

TUS 路线/声学复核后 `coordination_audit_200/receipt.json` 通过，cycle-138 最终一致性收据同步记录该复核。

## 2026-12-30 01:57 UTC · cycle-139 固定架构与 Golgi 合同复核

固定 scaffold/pathway semantics、Golgi contract、model hierarchy/timestep provenance、population/projection identity、manifest/native/runner、endpoint/readout、route archive 和 behavior interface 共 **330 passed**。固定图保持 2,576 单元、50 通路、70,876 动态边、46,540 注册核心边。Golgi 上游连接仍明确为 `blocked_missing_connection_parameters`，行为仍是接口级缺测。

收据位于 `research/full_network_rebuild_20261219/cycle_139/architecture_golgi_recheck_01/receipt.json`。该结果不把 Golgi 零活动或固定边数解释为生物学验证。

架构/Golgi 复核后 `coordination_audit_201/receipt.json` 通过，cycle-138 最终一致性收据同步记录该复核。

## cycle-140 · TUS 当前冻结与全量回归复核 · 2026-12-30 02:17 UTC

### 目的

核对账号切换后当前工作树的 TUS 任务书实现，避免把历史冻结漂移误判为当前代码失败，并分类全量回归中的历史资料缺口。

### 执行

- 读取 cycle-139 全量回归原始 stdout
- 运行 TUS 核心聚焦套件
- 将 preregistration 测试从 cycle-102 历史冻结指向 cycle-138 当前冻结
- 运行修复后的聚焦套件和独立 preregistration 复核
- 运行三窗口只读协调审计
- 保存完整失败分类和输入哈希

### 结果

- 修复前聚焦回归为 333 passed、1 failed。唯一失败是当前 preregistration 指针陈旧
- 修复后聚焦回归为 334 passed、0 failed、13 warnings
- 独立 preregistration 复核为 2 passed
- 三窗口协调审计 `coordination_audit_202` 为 passed
- 全量回归保留原始结果 3347 passed、42 failed、14 errors、13 warnings
- 全量失败分类收据为 `cycle_140/full_regression_classification_01/receipt.json`

### 修改评审

修改仅涉及 `tests/unit/test_dn_tus_preregistration.py` 的当前冻结路径和 preregistration ID。没有覆盖历史冻结，没有修改源码动力学，没有加入参数，没有生成数据。回滚时可恢复旧测试指针，但会重新得到历史冻结漂移失败。该修改只提升工程 provenance 一致性，证据等级仍是 engineering_only。

### 未决风险

机制波形仍按 cell type 预计算，逐 GID 的动态 producer 尚未使用 `MechanismStateBank`。三类 LCN 的真实 transfer surface、绝对声压、温升、个体声场和动物级独立留出仍缺失。thermal 路线继续 blocked，行为闭环继续 Rebuild。

## cycle-141 · 可选逐 GID 状态路径 · 2026-12-30 02:33 UTC

### 目的

把任务书要求的逐 GID 状态所有权接入 conductance packet，同时保持默认 canonical runtime 行为不变，并检查新增路径不会绕过证据门。

### 实施

- 新增 `PerGIDConductanceState`
- 扩展 `expand_binding_to_network_packet`，显式接收 `state_bank`、唯一 `run_id` 和可选 `state_tau_ms`
- 扩展 `FullNetworkRunner.run_raw` 的显式 state registry 参数
- 为三个 conductance mechanism 在每个 GID 注册独立状态
- packet receipt 记录 state scope 和 state count
- 新建 cycle-141 当前冻结，保留 cycle-138 历史冻结

### 结果

- 状态、adapter、runner、runtime、native backend 组合回归为 59 passed
- 完整 TUS 聚焦回归为 338 passed、0 failed、13 warnings
- 独立复核为 22 passed
- 当前冻结验证通过，15 项资产逐项匹配
- 默认不传 state bank 的路径保持 `precomputed_cell_type_waveform`

### 科学边界

该路径证明状态所有权和确定性传输合同。它没有提供真实声压、温升、细胞 response surface 或 SCA 参数，不能支持机制归因、剂量、疗效或行为结论。正的一阶 tau 仅在显式 fixture 或未来校准后才有解释权。

### cycle-141 全量兼容性回归

逐 GID 状态路径后的完整回归结果为 3353 passed、41 failed、14 errors、13 warnings。相较 cycle-139，冻结指针更新后通过数增加，失败数下降。失败分类为 53 项历史资料或开放数据缺失、2 项旧 provenance 漂移，没有观察到当前 TUS 核心失败。原始 stdout、退出码和分类收据保存在 `cycle_141/full_unit_regression_current_01/` 与 `cycle_141/full_regression_classification.json`。

### cycle-141 实际 runner smoke

使用唯一 run id 的合成 D_TUS 短时运行确认 stateful packet 进入实际 native conductance call chain。374 个目标 GID × 3 个机制共 1122 个状态，10/10 ticks 递送，backend call verified。receipt 位于 `cycle_141/per_gid_state_path_01/runtime_smoke/runtime_smoke_receipt.json`。该结果仍为工程验证。

## cycle-141 最终一致性核对与 response-surface 接入门（2026-12-30 02:55 UTC）

本轮未修改 manifest、runner、疾病 profile、网络图或原始数据。已将总交付报告和任务书审计中的独立复核数由 18 更正为当前收据记录的 22。

- `py_compile`：通过
- `git diff --check`：通过
- 当前 TUS/状态/adapter 独立聚焦子集：33 passed
- cycle-141 freeze manifest：15/15 资产哈希通过
- cycle-141 receipt pins：14/14 通过
- cycle-141 `SHA256SUMS`：除其自引用条目外，其余 5/5 通过。自引用不能在保持文件不变时通过，已在收据中明确记录，未修改历史清单
- 当前 manifest SHA-256：`0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`

最终核对收据：`research/full_network_rebuild_20261219/cycle_141/per_gid_state_path_01/final_verification_01/receipt.json`。

新增 `docs/DN_LCN_RESPONSE_SURFACE_CALIBRATION_GATE_20261230.md`，明确三类 LCN surface 的身份、物理输入、pre/during/post 读出、动物级留出、声学/温升和竞争路线准入门。三个 response surface 仍为空模板，状态保持 `blocked_missing_dn_cell_data`，没有引入任何合成校准值。

全局边界不变：`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。当前工程结果不能升级为 SCA 机制、TUS 剂量/疗效或行为结论。

补充真实模板门测试 `tests/unit/test_dn_tus_schema.py::test_repository_lcn_surface_templates_are_empty_and_fail_closed`，三类模板均为空、哈希匹配且保持 `blocked_missing_dn_cell_data`。扩展聚焦套件为 67 passed，模板门子集为 6 passed。该测试只确认缺失数据时 fail-closed，不增加任何生物学证据。

新增 `docs/GOAL_REQUIREMENT_COVERAGE_AUDIT_20261230.md`，按当前持续目标逐项核对固定图、时序、机制交换、EPSC/IPSC、SCA profile、TUS route、动物留出、行为和复现收据。审计结果保持工程接口已完成，真实细胞/动物/声学/行为证据仍缺失。

运行严格 DN-TUS readiness gate：

```text
./scripts/run_canonical_python.sh -m dn_sca_tus validate dn-tus \\
  --model research.normal_v2_dn_tus_mechanistic_v2 --strict \\
  --output research/full_network_rebuild_20261219/cycle_141/response_surface_readiness_gate_01/readiness.json
```

结果为 `rc=1`、`status=blocked`、`formal_candidate_ready=false`。三类 Tier-A response surface 均为 0 点，formal acoustic field、enhancement、suppression、sensory confound、off-focus 和 independent validation gates 均未通过。mechanism ablations、paired_n10 和 normal_v2_frozen 通过，但不足以晋级正式模型。stdout、stderr、readiness.json 和哈希保存在 `cycle_141/response_surface_readiness_gate_01/`。

readiness gate 的合成反例已纳入审计：sensory-only 6.7236 Hz > direct-only 4.6987 Hz，`failed_sensory_exceeds_direct`。该输出只改变工程归因的保守程度，不改变真实数据边界，也没有被当作生物学结果。

为修复 gate 来源绝对路径，先保留原 gate 文件并复制三个源报告到 `cycle_141/local_provenance_rebind_01/source_snapshot/`。三份源文件与当前工作树副本逐字节一致，哈希为 `paired_n10=f1785e58...e8e3`、`mechanism_ablation=a1473d74...9554`、`actual_scaffold_acoustic_gate=94f3d1a0...f752`。随后重生成 gate，使 `source_report` 指向当前独立工作树，并重跑严格 readiness gate。结果仍为 `blocked`、三类 Tier-A 点均为 0、`formal_candidate_ready=false`。该修复只改善可复现 provenance，没有增加证据。

在 gate provenance rebind 后重跑扩展最终套件，结果为 75 passed。该套件包含状态/adapter/runner、模板门、mechanistic readiness 和 candidate readiness。严格 readiness 仍 blocked，未产生任何科学主张升级。


## cycle-142 参数层运行入口对照审计（2026-12-30T03:24:31.733798+00:00）

本轮只读审计核对 `models/mainline/normal_v2.yaml`、`models/mainline/normal_v2_parameters.json` 与 `src/dn_sca_tus/full_network/backend/neural_parameters.json` 的运行入口、schema、哈希和源码引用边界。审计结果为 **13/13 passed**，新增单元测试为 **1 passed**。

- full-network manifest SHA-256 保持 `0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`。
- backend 参数哈希与 manifest `default_parameters_sha256` 一致。
- legacy 参数资产与 full-network backend 参数资产为不同文件、不同 schema、不同入口。
- benchmark/scaffold 入口引用 legacy 参数文件，full-network backend 入口读取 backend 参数文件。
- 没有发现 full-network 代码反向导入 legacy 参数文件，也没有发现 benchmark 代码导入 backend 参数文件。
- 没有修改任何参数、manifest、runner、疾病 profile 或 TUS 核心模块。

收据位于 `research/full_network_rebuild_20261219/cycle_142/parameter_layer_provenance_01/`。本轮只证明 provenance 和运行入口隔离，不支持健康生理、SCA 机制、TUS 剂量、疗效或行为结论。

模块决定保持不变。固定 reduced scaffold 和 full-network backend 参数层 **Keep as engineering contract**，legacy normal-v2 参数层 **Keep as separate legacy contract**，参数合并 **Stop**，真实生理校准 **暂缓**。全局边界仍为 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`scientific_completion=false`。


### cycle-142 post-audit recheck (2026-12-30T03:29:53.642505+00:00)

- 参数层审计单元测试：`1 passed`。
- 相关 manifest、route、mechanism profile 和 runner focused suite：`43 passed`。
- 严格 DN-TUS readiness recheck 返回 `rc=1`，状态 `blocked`，`formal_candidate_ready=false`。三类 Tier-A response surface 均为 0 个合格点。
- readiness 阻断项继续包括声学靶向、三类 DN 直接响应、增强/抑制机制、感觉混杂、off-focus 和独立验证。
- 该失败是预期的 fail-closed 结果，不能改写为测试故障或生物学阴性结果。

收据已更新至 `research/full_network_rebuild_20261219/cycle_142/parameter_layer_provenance_01/receipt.json`，并包含输入哈希、focused suite 和 readiness recheck 的输出哈希。


### cycle-142 runtime parameter-entry probe (2026-12-30T03:32:14.782295+00:00)

只加载两个运行入口而不运行网络仿真。legacy `PhysiologyAssets.normal_v2()` 成功读取 `models/mainline/normal_v2.yaml` 和 `models/mainline/normal_v2_parameters.json`。full-network `NeuralCircuit` 成功实例化 22 个 population、2,576 个单元和 50 条 pathway，backend 参数哈希再次与 manifest pin 一致。

探针中的两次 API 假设错误已保留在 `cycle_142/parameter_layer_provenance_01/FAILED_ATTEMPT_runtime_path_assertion.md`，修正后运行通过。失败来自探针路径和非公开属性假设，没有修改模型或参数，也没有生成生物学结果。

## cycle-143 independent TUS code review (2026-12-30 UTC)

本轮按用户提供的独立审查任务书，对已完成的 TUS 重构执行只读代码审查和独立解析真值测试。附件任务书和证据报告仅作为审查规范与待核查材料，源码事实均由当前工作树和运行收据核对。未修改生产代码、manifest、参数、疾病 profile 或历史结果。

- 审查目录：`research/full_network_rebuild_20261219/cycle_143/independent_code_review_01/`
- 候选提交：`4221178e4f262f6058ecb988b82dda226c953d82`
- manifest SHA-256：`0536abced8a5ff499f079da120ae83ad2424e79970848011656ccaf1b804e9f5`
- native conductance 单步解析真值：fast、K、GABA 三项 `absolute_error=0.0 mV`
- focused suite：`71 passed in 4.57s`
- mechanism trace 独立解析比较：默认 `dt=1 ms`、`tau=8 ms` 最大误差 `0.0242705254`
- 默认机制作用域：`precomputed_cell_type_waveform`，逐 GID state bank 只有显式传入时连接
- route isolation：合成 direct/sensory/all-off 路径隔离通过。thermal 未注册并保持 blocked
- 严格 readiness：`status=blocked`，`formal_candidate_ready=false`

分级结果：P0 为正式声学靶向、三类 LCN 真实响应、direct/sensory/off-focus 可辨识性和独立动物验证缺失。P1 为默认 Euler 误差、默认 cell-type waveform、generic gain 证据门不对称和 thermal 缺证据。当前总工程状态为 `PARTIAL_ENGINEERING`，生物学验证仍为 `BLOCKED`。完整报告、验收矩阵、来源清单和收据见 cycle-143 目录。

## cycle-143 multi-window handoff reconciliation (2026-12-30 UTC)

主窗口对窗口一、二、三的 cycle-131 交接文件进行了只读 provenance 复核。三个文件都保留 `SCA_unspecified`、`real_samples=0`、`animal_count=0` 和 `biological_validation=false` 边界，且没有科学解锁声明。窗口一交接文件明确写出当前 manifest SHA-256，窗口二和窗口三只声明与 manifest/coordination receipt 一致，未在交接文本中写出 64 位哈希。因此严格交接复核为 1/3 explicit-hash PASS、2/3 PARTIAL。该差异被记录为 provenance 文档缺口，不被解释为 manifest 漂移，也没有改写历史交接文件。

收据：`research/full_network_rebuild_20261219/cycle_143/window_handoff_reconciliation/reconciliation.json`。失败/部分记录：`FAILED_OR_PARTIAL_HANDOFF_HASH.md`。

## cycle-143 current readiness CLI recheck (2026-12-30 UTC)

使用当前 canonical CLI 对严格 DN-TUS readiness 做了独立重核，命令返回预期 `rc=1`。当前快照仍为 `status=blocked`、`formal_candidate_ready=false`，gates 和 blockers 与 cycle-143 初始快照完全一致。`as_of_date=2026-07-17` 仍是 gate 资产的历史业务日期，不能解释为本轮实验日期。首次比较辅助脚本的相对路径错误已保留并修正。材料位于 `cycle_143/readiness_recheck_current_01/`。

## cycle-143 Euler 修复候选探针（2026-12-30 UTC）

在不导入或修改生产 updater 的前提下，独立实现指数一阶更新并复算相同阶跃 fixture。四个 dt 的最大浮点误差均小于 `2e-14`，证明该数值修复候选可消除当前 fixture 的离散误差。该结果仅是数学 proposal probe，未将生产代码标为已修复，也未解锁任何生物学证据。

## cycle-143 runtime clock identity probe (2026-12-30 UTC)

独立探针确认 full-network manifest/runner 默认 `dt=0.1 ms`，standalone mechanism runtime 默认 `dt=1.0 ms`。因此 Euler 风险不等于 full-network runner 已经默认使用 1 ms，但存在 producer 与 runner 时钟未显式绑定的接口风险，列为 P1 partial。首次 probe 的 unsupported mode 配置错误已保留，修正后结果已封存。

## cycle-143 route/unit boundary probe (2026-12-30 UTC)

独立只读 probe 对当前 manifest 和 `apply_transfer` 做了 7 项检查，全部通过。thermal 未注册，三个非 sham 路线目标集合正确，declaration-only transfer 的 population current/conductance 均为零。该结果只支持工程边界，不支持声学剂量或细胞响应。

## cycle-143 PRF/占空比/窗口时序独立复核（2026-12-30 UTC）

独立周期积分与源码 `pulse_overlap_fraction` 对照覆盖 4 组 PRF/duty/onset/stop 和 24 个窗口，24/24 通过，误差低于 `1e-12`。初始探针的二进制浮点 `0.30000000000000004` 被 one-ULP 边界保护拒绝，已保留并修正为精确十进制输入。

## cycle-143 generic gain gate 实际行为探针（2026-12-30 UTC）

隔离 1 ms synthetic run 证实非零 `tus_gain_nS_per_pa` 在 `pending` evidence label 下可运行，receipt 为 `synthetic_excitatory_conductance`、`pressure_calibrated=false`、`biological_validation=false`。这确认了 P1 API 风险，但没有打开生物学或剂量结论。探针中的 reviewer receipt-field 错误已保留并修正。

## cycle-143 signed-current evidence gate 实测（2026-12-30 UTC）

非零 signed current 的三种 evidence label 结果为：pending 拒绝、synthetic 接受但保持 `biological_validation=false`、cell_response 在无 acoustic calibration 时拒绝。该 probe 支持非 synthetic fail-closed gate，不支持真实细胞 transfer 结论。

## cycle-143 实测声场先验单位复核（2026-12-30 UTC）

直接加载 pinned field receipt，SHA-256 匹配，单位字段为 `mV output`，证据标签为 `engineering_measured_field_prior`，未执行 mV→Pa 转换。该结果只支持 provenance 和单位边界，不支持绝对声压或剂量标定。

## cycle-143 native solver 交叉核对（2026-12-30 UTC）

独立解析 oracle 覆盖 native C 的 Euler 和 exponential_midpoint 两种膜求解器，以及 fast/K/GABA 三类 synthetic conductance。六项绝对误差均为 `0.0 mV`。该结果只支持后端公式实现，不消除 mechanism producer 的时间更新误差。

## cycle-143 per-GID state bank 隔离探针（2026-12-30 UTC）

可选 `MechanismStateBank` 独立 probe 的 7 项 ownership/alias/reset/restore checks 全部通过。该结果支持工程状态所有权合同，不改变默认 producer 仍为 cell-type waveform 的边界。

## cycle-143 adapter→per-GID state path probe（2026-12-30 UTC）

最小 synthetic runtime plan 经 canonical binding 和 `expand_binding_to_network_packet` 后，4 个 GID × 3 个机制共 12 个状态注册，state registry receipt 标记 connected，packet shape 和只读性检查通过。该结果支持 optional transport 已贯通，不改变默认 runner 未连接 state bank 的边界。

## cycle-143 runner 实际 state path probe（2026-12-30 UTC）

runner-level probe 证实无 binding 时 state bank 被拒绝。显式 synthetic binding + state bank + 合法 0.5 ms exchange block 时，native backend call verified、all ticks delivered，receipt 标记 per-GID connected，共 1122 个 GID-机制状态。首次 0.3 ms 非整 exchange 时长错误已保留并修正。

## cycle-143 review status snapshot（2026-12-30 UTC）

生成机器可读状态快照，自动汇总 38 项验收矩阵、P0–P3 计数、manifest SHA-256、当前 strict readiness 和全局科学边界。初次 helper 路径错误已保留并修正，最终 snapshot 为 `blocked`、`formal_candidate_ready=false`。

## cycle-143 复现说明封存（2026-12-30 UTC）

新增 `cycle_143/independent_code_review_01/REPRODUCE.md`，集中列出 canonical wrapper、独立 probe、readiness 重核、预期返回值和科学边界。SHA256SUMS 已更新并通过。

## cycle-143 focused suite final rerun（2026-12-30 UTC）

在所有独立审查材料落盘后重跑既定 focused suite，结果 `71 passed in 4.48s`、rc=0。SHA256SUMS 与 git diff --check 同时通过，未修改生产代码。

## cycle-143 最终审查索引（2026-12-30 UTC）

新增 `cycle_143/independent_code_review_01/FINAL_REVIEW_INDEX.md`，集中列出当前判定、主文件、重核入口、关键 probe 和解释边界。目录 SHA256SUMS 已更新并通过。

## cycle-143 行为缺测边界 probe（2026-12-30 UTC）

无行为事件的最小 runner probe 返回 `incomplete=true`、`valid_steps=0`、`observed=false`、`generated=false` 和 `terminal=not_collected`。该结果确认缺测不会被编码为零效应或行为成功。

## cycle-143 数据解锁清单（2026-12-30 UTC）

新增 `docs/CYCLE143_DATA_UNLOCK_CHECKLIST.md`，把当前 strict readiness blockers 转换为声学、LCN 细胞、SCA profile、路线可辨识性、thermal、独立留出和行为数据的逐项接入条件。清单不填充代理参数，也不改变当前 blocked gate。

## cycle-144 / independent_code_review_02（2026-12-30 UTC）

- 目的：在不修改生产代码的前提下，独立复核机制 runtime 的接入、数值边界、generic gain 权限和 off-focus 层覆盖。
- 执行：canonical wrapper 运行 `independent_boundary_probes.py`，rc=0；`git diff --check` 通过；未重复 cycle-143 已完成的大规模测试。
- 新发现：显式 Euler 在 `dt=20 ms, tau=1 ms` 产生 `[20, 0, 6860]`，P1 FAIL；AST 未找到默认 runner 对 `build_mechanistic_runtime_plan` 的生产调用，默认自动接入未证明；低层 runner 无 `synthetic_opt_in` 仍接受 generic gain，P1 PARTIAL；adapter 的时钟不一致拒绝通过；off-focus 机制 runtime 仍 fail-closed。
- 决定：不修改生产代码。机制 runtime 数值更新为 Revise，默认自动接入为 Revise/暂缓，generic gain gate 为 Revise，off-focus 和 thermal 继续 blocked。
- 全局边界：`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`formal_candidate_ready=false`。
- 下一步：若授权修复，先实现指数更新或稳定性拒绝并增加状态边界测试，再增加唯一 orchestrator 和统一 synthetic permission gate。真实声学、细胞响应和 SCA 数据到位前不进行生物学解释。

## cycle-144 事实更正

后续全树 AST 扫描发现 `legacy_runtime/run_batch_tus.py` 显式调用 `build_mechanistic_runtime_plan`。已撤回“工作树没有生产调用者”的宽泛说法，并将结论限定为旧 NEST 入口有显式机制接线，canonical `FullNetworkRunner` 没有自动 plan builder。该更正记录在 `cycle_144/independent_code_review_02/independent_code_review_report_zh.md` 与 `evidence_trace.json`。

## cycle-144 旧 NEST 默认时钟补充

独立探针将数值风险绑定到 `legacy_runtime/run_batch_tus.py:309`。默认 `mechanistic_dt_ms=1.0 ms`、直接通道 onset tau=8.0 ms，8 步 Euler 与指数真值的最大误差为 0.0242705254。仍不修改生产代码，修复验收需覆盖旧 NEST 入口。

## cycle-144 旧 NEST receptor 合同复核

`legacy_receptor_contract_probe.json` 的 9/9 检查通过。三个机制输入在 NESTML 中声明为连续 nS，均按 `g(E-V)` 进入膜电位方程，runner 使用 receptor 1/2/3 并拒绝 port 0。该结果属于工程源码验证，不等于生物机制验证。

## cycle-144 EPSC/IPSC replay contract

新增 `synaptic_replay_probe.json`，canonical wrapper 下 26 项测试通过。接口保持 EPSC/IPSC 分离，拒绝元数据/时钟不一致，要求真实流的样本、registry、clamp quality 和 identity sidecar，并在开发期拒绝 D_TUS replay。未进行通路归因。

## cycle-144 animal-level holdout access gates

`animal_holdout_gate_probe.json` 记录 27 项通过。工程接口要求动物身份、clamp quality、亚型资料和动物级留出信息，公开邻近数据只能作为 metadata。没有解锁真实数据或独立预测。

## cycle-144 exchange identity continuation

新增 `exchange_identity_probe.json`，133 项测试通过。四状态标签、对照算术、来源追踪和动物级 holdout gate 保持 fail-closed。

## cycle-145 生产代码修复（2026-12-30 UTC）

用户已明确授权进入生产代码修复阶段。本轮只处理 cycle-144 独立审查确认的 P1 数值和权限缺陷，没有加入 SCA 亚型、动物样本、声压标定或治疗参数。

### 已修复

- `src/dn_sca_tus/stimulation/mechanistic_runtime.py` 的 `_first_order_trace` 改为 held-target 指数精确更新，增加有限正时间步与时间常数检查，并将包络状态限制在 `[0, 1]`。
- `src/dn_sca_tus/stimulation/mechanistic.py` 中 `MicrozoneGlialState`、`UltrasoundSensoryDrive` 和 `BiphasicAHPState` 改为稳定的一阶精确更新。glial 状态使用固定延迟输入下的闭式平衡点。
- `FullNetworkRunner.run_raw` 增加 `synthetic_opt_in=False`。非零 `tus_gain_nS_per_pa` 在无显式 opt-in 时拒绝，显式 opt-in 仍保持 `synthetic_excitatory_conductance`、`pressure_calibrated=false` 和 `biological_validation=false`。
- `NetworkState` 保留原有位置参数顺序并传播 `synthetic_opt_in`，`route_controls` 对合成工程夹具显式传入该标志。

### 最小判别测试

修复前的 `_first_order_trace(dt=20 ms, tau=1 ms)` 输出为 `[20, 0, 6860]`。修复后为 `[0.9999999979388464, 1.0, 1.0]`。未加 opt-in 的 generic gain 现在返回明确 `ValueError`。显式 opt-in 运行仍只产生 synthetic 工程收据。

### 验证

- DN-TUS 与 full-network 单元聚焦套件为 `2748 passed, 13 warnings`，rc=0。
- preregistration、cycle-20、cycle-102 current-freeze 和 window-geometry 聚焦套件为 `80 passed`，rc=0。
- `compileall` 通过，`git diff --check` 通过。
- 旧 readiness regression 仍有 1 项因历史 `frozen_project_hashes` 保留旧版 mechanistic runtime 哈希而失败。该失败作为证据漂移保留，没有改写历史 readiness 文件。

详细收据位于 `research/full_network_rebuild_20261219/cycle-145/production_fix/production_repair_receipt.json`。cycle-145 新工程冻结位于 `research/full_network_rebuild_20261219/cycle-145/production_fix/freeze_manifest_current_20261230_cycle145.json`。cycle-141 及更早冻结未覆盖。

### 当前边界

`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false` 和 `formal_candidate_ready=false` 保持不变。canonical runner 自动从机制协议构造 `MechanisticRuntimePlan`、三类 LCN 实测响应面、声压标定、thermal 证据和动物级独立验证仍未完成。

## cycle-145 canonical mechanism-plan接线复核（2026-12-30 UTC）

生产入口复核确认 `legacy_runtime/run_batch_tus.py:1190-1197` 会显式调用 `build_mechanistic_runtime_plan`，而 canonical `FullNetworkRunner` 仍只接受外部 `conductance_binding`。本轮没有擅自把协议路径或 hypothesis-only plan 自动接入 canonical runner，因为这会改变默认输入语义并引入新的校准和证据权限问题。该项保持 **Revise/暂缓**，需要单独的协议到 runner orchestrator 设计、时钟身份合同和独立回归后再处理。

## cycle-146 canonical mechanism orchestrator（2026-12-30 UTC）

用户已明确授权继续生产代码修复。本轮只修复 cycle-145 保留的 canonical runner 接线缺口，没有添加 SCA 亚型、动物数据、绝对声压、温升或治疗参数。

### 生产修改

- 新增 `src/dn_sca_tus/full_network/mechanistic_orchestrator.py`。
- `FullNetworkRunner.run_raw` 增加显式 `mechanism_protocol_source`、`mechanism_mode`、`mechanism_evidence_mode` 和 `mechanism_opt_in`。
- 默认路径不变。未显式 `mechanism_opt_in=True` 时拒绝 hypothesis-only protocol。
- protocol 的 pressure、carrier frequency、PRF、duty cycle 和 route 必须与 `AcousticExposure` 一致。这里仅做单位和声明一致性检查，不把相对 mV 声场升级为已标定压力。
- closed-grid runtime plan 只允许删除一个明确的 terminal sample，转换为 runner 的 `[0,duration)` left-edge clock。其他时钟或长度不一致均拒绝。
- canonical runner 当前没有 sensory-rate transport。只要计划含非零 sensory trace，接线就 fail-closed，不会静默丢弃感觉通路。
- orchestration receipt 记录 protocol status、evidence level、producer/runner dt、时长、终端样本处理和 `biological_validation=false`。

### 验证

- independent orchestration probe：`4/4 passed`。
- TUS/full-network focused suite：`2748 passed, 13 warnings`。
- targeted orchestrator/runner/preregistration suite：`12 passed`。
- compileall 和 `git diff --check` 通过。
- 当前冻结：`research/full_network_rebuild_20261219/cycle-146/mechanistic_orchestrator_01/freeze_manifest_current_20261230_cycle146.json`，19 项资产。
- 收据：`research/full_network_rebuild_20261219/cycle-146/mechanistic_orchestrator_01/production_repair_receipt.json`。

### 决定与边界

canonical mechanism protocol orchestration：**Revise → engineering contract pass**，仍是 hypothesis-only opt-in，不是默认生物模型。

固定 scaffold：**Keep**。conductance-LIF：**Keep with engineering boundary**。三类 LCN response surface：**Revise / blocked**。SCA PC→LCN 机制：**暂缓 / hypothesis-only**。direct/sensory/off-focus：**Keep as engineering routes**，canonical sensory transport 尚未实现。thermal：**Stop / blocked**。行为闭环：**Rebuild / data blocked**。

全局状态保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`、`formal_candidate_ready=false`。本轮没有进行大规模仿真，也没有宣布 SCA 机制或 TUS 疗效。

### cycle-146 canonical runner 实际链路 probe

使用协议 `enhancement_direct_gain.json`、`dt_ms=0.1`、`exchange_ms=0.1`、`duration_ms=4250` 和显式 `mechanism_opt_in=True`，实际运行：

```text
mechanistic runtime → conductance adapter → FullNetworkRunner.run_raw
→ NeuralCircuit.advance_conductance → native backend
```

结果为 `n_spikes=453659`、目标 GID `374`、native calls `42500`、`all_ticks_delivered=true`、`backend_call_verified=true`。该输出明确标记 `protocol_status=blocked_hypothesis_only`、`pressure_calibrated=false`、`biological_validation=false`，只能作为工程传输收据。没有把 spike count 当作健康、SCA 或 TUS 疗效结果。

三次不兼容时钟尝试被保留：dt=10 ms 超过后端上限，dt=0.25 ms 和 0.2 ms 分别无法整除已注册的 0.6 ms 和 4.5 ms 延迟。失败记录位于 cycle-146 目录，没有绕过时钟合同。

追加的 fail-closed 测试确认，任何非零 sensory-rate trace 在 canonical runner 尚无 sensory transport 时都会被拒绝，不会被静默丢弃。cycle-146 targeted suite 更新为 `13 passed`。

新增使用说明 `docs/CANONICAL_MECHANISTIC_ORCHESTRATOR_20261230.md`，固定 explicit opt-in、时钟检查、单位声明、感觉通路 fail-closed 和复现命令。

## 附件要求符合性审计（2026-12-30 UTC）

针对用户提供的 TUS 实施任务书、独立代码审查提示词和原始证据审计报告，新增 `cycle-146/attachment_compliance_audit_01/ATTACHMENT_COMPLIANCE_AUDIT.md`。结论为 `PARTIAL_ENGINEERING` 与 `BIOLOGICAL_VALIDATION_BLOCKED` 并列。该审计区分了已通过的工程合同、部分实现模块、数据阻断项和附件建议的统一交付文件缺口。

## cycle-147 独立审查与生产修复（2026-12-30 UTC）

本轮在 cycle-146 后继续优化，先生成统一独立审查目录 `cycle-147/independent_audit_01/`。逐参数 crosswalk 生成 116 行，当前所有机制资产仍记录为 `hypothesis_only`，未把 DOI 或 PMID 自动转换为小鼠外侧核定量授权。独立数学 oracle 的 MATH-02、MATH-03、MATH-04/05 和 MET-01 全部通过。

生产修复包括四项。可选逐 GID state bank 改用 held-target 指数更新并增加有限状态保护。local inhibitory recruitment 只向 `dn_inhibitory_local` 施加直接驱动，Lat_E 的抑制必须经注册的局部抑制通路实现。manual conductance binding 需要显式 `mechanism_opt_in=True`。一阶 envelope target 超出 `[0,1]` 时拒绝执行。

目标回归为 81 passed。TUS/full-network 聚焦套件为 2784 passed、1 deselected、13 warnings。cycle-146 冻结保持不变并标记为历史 stale，cycle-147 新冻结验证通过。完整 `tests/unit` 的失败主要来自仓库已有的缺失公开数据和历史冻结漂移，未被改写。

该句记录 cycle-147 初始复审时的待办状态。随后续接已完成严格指标和 hash-to-source registry 的工程硬化，sensory rate transport、active auditory-sham、绝对声压与温升、三类 LCN response surface 和动物级留出仍未完成。全局工程和生物学判定保持 `PARTIAL_ENGINEERING` / `BIOLOGICAL_VALIDATION_BLOCKED`。

## cycle-147 续接优化：严格指标与来源绑定（2026-12-30 UTC）

在不重做已完成仿真的前提下，处理了两个会影响正式分析解释的工程缺口。

### 实际修改

- `src/dn_sca_tus/benchmark/dn_tus_metrics.py` 增加 `strict=True`。空 spike 的锁相、零 baseline 的 recovery、无 rebound 和无 early-rate 的 adaptation/pause fraction 现在返回 `NaN` 表示未定义。默认兼容模式保持不变。
- 新增 `src/dn_sca_tus/full_network/provenance_registry.py`。`SourceHashRegistry` 会解析登记路径、重算文件 SHA-256、拒绝缺失或篡改文件，并检查用途权限。
- 新增 `research/full_network_rebuild_20261219/source_hash_registry_cycle147.json`，登记 20 个当前机制资产、审查文档、代码和测试文件。该 registry 只证明文件身份，不提高机制证据等级。

### 验证

- 严格指标与 registry 测试：14 passed。
- TUS/full-network focused suite：**2792 passed, 1 deselected, 13 warnings**，运行日志为 `cycle-147/independent_audit_01/focused_unit_regression_cycle147_strict_metrics.log`。
- registry 载入和重算：20 records validated。
- 独立数学 oracle：all_pass。

### 决定

工程状态仍为 `PARTIAL_ENGINEERING`。指标语义和文件来源绑定已达到工程边界通过，但历史 transfer 记录没有自动升级为真实证据，正式非合成调用仍应显式提供已验证 registry。生物学状态仍为 `BIOLOGICAL_VALIDATION_BLOCKED`，全局边界保持不变。

### registry gate extension

`CellTypeTransfer.validate_against_registry()` 和 `evaluate_bidirectional_tus(..., source_registry=...)` 现在提供显式的非合成来源绑定路径。未传 registry 的历史兼容调用不被伪装成已验证数据，传入 registry 时会重新计算文件哈希并按 `tus_transfer` 用途检查权限。相关 TUS/route/registry/metrics 测试为 49 passed。

### 最终 registry gate focused 重跑（2026-12-30 UTC）

在接入 `CellTypeTransfer.validate_against_registry` 和 `evaluate_bidirectional_tus(..., source_registry=...)` 后，最终 focused 套件再次通过：**2792 passed, 1 deselected, 13 warnings**。TUS/route/registry/metrics 子套件为 **49 passed**。本次没有修改历史冻结结果，也没有启动大规模仿真。

### 最终指标边界硬化重跑（2026-12-30 UTC）

recovery 和 phase-locking 对非有限时间与半开窗口边界的最后修复完成后，focused 套件最终为 **2792 passed, 1 deselected, 13 warnings**。指标子套件为 11 passed，TUS/route/registry/metrics 相关子套件累计 53 项通过。未新增生物学参数或治疗剂量。

### 最终 metrics contract 重跑（2026-12-30 UTC）

增加 PRF、窗口和 baseline band 有限性拒绝后，最终 focused 套件为 **2792 passed, 1 deselected, 13 warnings**。指标子套件为 12 passed。该轮未引入新的生物学参数或响应方向。
