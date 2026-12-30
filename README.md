# DN-SCA-TUS Model

独立、可审计的齿状核 SCA/TUS 计算模型发布候选。模型固定表述为：

> SWC-informed spatial/connectivity scaffold with NEST enhanced-EGLIF electrophysiology and single-cell-calibrated SONIC/NICE surrogate stimulation.

## 项目导航

本仓库用于内部协作。代码和核心输入随 Git 克隆提供，大型研究数据和历史仿真记录按原路径从私密附件恢复。

| 查找内容 | 入口 |
| --- | --- |
| 从四个条件入口追踪到 BSB/NEST、H5 和指标 | [项目运行逻辑](docs/project-workflow.md) |
| 核心资产、研究数据分组、按需恢复 | [数据索引与下载](data/README.md) |
| 按模型、种子和实际状态查找历史运行 | [历史运行索引](data/run-index.tsv) |
| 最近的模型修订和研究验收 | [阶段索引](research/modeling_revision_status.json) · [正常生理 G2](research/normal_physiology_v2/README.md) |
| 外侧核最终单细胞框架与无动物数据验证 | [执行计划](docs/FINAL_FRAMEWORK_EXECUTION_PLAN.md) · [验证计划](docs/open_data_validation_plan.md) · [开源数据来源](data/final_model/public_source_cards.json) |
| 服务器自动推送周期、日志和恢复 | [服务器同步说明](docs/server-sync.md) |

## 当前独立重构分支

`codex/full-network-rebuild-20261219` 的 canonical model 是
`sca_lcn_tus_full_network`。它包含 22 个 reduced populations、2,576 个工程
单元、50 条动态通路、70,876 条生成边、20 条注册核心通路和 46,540 条注册
核心边。群体数量是工程缩减计数，不是生物学细胞数，manifest 明确保持
`biological_validation=false`。

固定条件为 `H_sham`、`H_TUS`、`D_sham` 和 `D_TUS`。疾病条件保持
`SCA_unspecified`，四个条件均为 `engineering_only`。超声压力、PRF、占空比、
温升和细胞类型 transfer function 尚未标定，合成路线需要显式
`synthetic_opt_in=True`。当前分支没有真实动物样本，不能据此宣称 SCA 病理、
超声疗效、机制因果或行为改善。

历史 cycle_16 目标清单的兼容性收据仍为 **2,660 项通过，0 失败，0 错误**，收据为
`research/full_network_rebuild_20261219/cycle_17/cycle16_targeted_regression_receipt.json`。
当前源码的完整 `tests/unit` 回归为 **3,232 passed, 43 failed, 14 errors**，失败集中在历史 SCA1/WHS 资产、旧 freeze hash 和 fail-closed 审计。两类结果必须分开报告，不能把历史目标清单通过写成当前全库通过。
其中新增的共同 EPSC/IPSC 访问门故障注入确保手工构造对象不能绕过 condition、split、来源和
D_TUS 开发访问限制。该收据与双向 TUS、共同时间轴和机制反例收据均属于工程或合成证据。

当前架构、连接和结果边界见 [当前模型架构](docs/current_model_architecture.md)，
固定网络规范见 [完整重构规范](docs/FINAL_FULL_NETWORK_REBUILD_SPEC.md)，模型卡见
[`MODEL_CARD.md`](MODEL_CARD.md)。本独立重构目录中的工程收据和审查材料位于
`research/full_network_rebuild_20261219/`。

最新 Golgi 动态探针显示当前 `Golgi_L` 入度为 0，基线中没有 Golgi 尖峰，
因此 `Golgi→Granule` 只是无源输出边。MF→Golgi 和 Granule→Golgi 尚未补入，
该模块标记为 `Revise, blocked`，等待连接规则和同条件数据约束。
Golgi 的最小补测和重构验收门见
[`golgi_reconstruction_minimum_plan.md`](research/full_network_rebuild_20261219/cycle_17/golgi_reconstruction_minimum_plan.md)。
TUS 双向调控的最小可辨识实验矩阵和准入条件见
[`tus_bidirectional_minimum_plan.md`](research/full_network_rebuild_20261219/cycle_17/tus_bidirectional_minimum_plan.md)。

当前 M0/M1/M2 校准层、SCA 竞争机制和 TUS 双向路线见
[模型层级与校准门](docs/MODEL_HIERARCHY_AND_CALIBRATION.md) 和
[`cycle_16` 优化状态](research/full_network_rebuild_20261219/cycle_16/model_optimization_status_20261228.md)。
原始文献核查见 [`SCA-PC-DN`](research/full_network_rebuild_20261219/cycle_16/sca_pc_dn_literature_review.md)
和 [`TUS 双向`](research/full_network_rebuild_20261219/cycle_16/tus_bidirectional_literature_review.md)。
cycle_17 的合成群体读出、动物级留出反例、ClampQuality 质量门和参数证据准入矩阵见
[`cycle_17`](research/full_network_rebuild_20261219/cycle_17/)，其中图表明确标注为 engineering/synthetic。

公开邻近方向的多 seed 工程筛选见
[`public_neighbor_direction_screening_01`](research/full_network_rebuild_20261219/cycle_17/public_neighbor_direction_screening_01/)。
该筛选只检查低率/规律性方向能否由不同候选参数产生，不承担 SCA3 拟合或 Lat_E 生物学映射。

PC-loss、内在驱动和联合候选的多群体比较见
[`competing_mechanisms_01`](research/full_network_rebuild_20261219/cycle_17/competing_mechanisms_01/)。
该结果用于保留竞争机制和规划 PC-evoked IPSC、局部 IPSC 及 F-I 的最低验证，不是病理结论。

三类候选上的 direct-LCN 双向 TUS 配对矩阵见
[`tus_competitor_matrix_01`](research/full_network_rebuild_20261219/cycle_17/tus_competitor_matrix_01/)。
它只验证 synthetic signed-transfer 的工程方向，不能作为声压、细胞响应或疗效证据。

开源 PC→DN source-silencing 的只读桥接审计见
[`open_data_pc_dn_bridge_01`](research/full_network_rebuild_20261219/cycle_17/open_data_pc_dn_bridge_01/)。
它只作为正常 PC→DN 抑制方向和总体率因果的先验，不进入 SCA 或 TUS 参数拟合。

共同输入控制的开源桥接审计见
[`open_data_pc_dn_common_input_bridge_01`](research/full_network_rebuild_20261219/cycle_17/open_data_pc_dn_common_input_bridge_01/)。
它要求 PC/MF 时序分析保留时间移位和拓扑负对照。

正常小脑核抑制性细胞身份的边界桥接见
[`open_data_dn_inhibitory_identity_bridge_01`](research/full_network_rebuild_20261219/cycle_17/open_data_dn_inhibitory_identity_bridge_01/)。
该资料支持保留 Lat_I_local 与 Lat_I_NO 的分离，不支持直接赋予投射或功能身份。
当前 Keep/Revise/Stop 决策矩阵见
[`cycle_17/decision_status_20261228.md`](research/full_network_rebuild_20261219/cycle_17/decision_status_20261228.md)。

正常 PC–DCN 短潜伏期证据的只读桥接见
[`open_data_normal_pc_dcn_bridge_01`](research/full_network_rebuild_20261219/cycle_17/open_data_normal_pc_dcn_bridge_01/)。
该审计核对了正常麻醉大鼠的 PC–DCN 负向方向和 0–5 ms 时间窗口，并确认当前 PC→Lat_E 边的符号与
2 ms 延迟位于该窗口内。它只提供正常线路先验，不能校准八月龄小鼠、SCA 或 TUS 参数。

## 历史主线状态（保留用于回归）

- 四状态主线：Normal、SCA-like、Healthy+TUS、SCA+TUS calibrated overlay。
- DN25–DN26：stim-only 与 DN_I 重建候选。
- DN27–DN30：DN direct TUS proxy，仅用于假说生成。
- DN31–DN59：真实机制准入链；无真实输入时必须 blocked，真实机制 accepted 数为 0。
- 本目录是内部 `v1.0.0-rc1`；由于项目许可证、Purkinje 形态和部分第三方代码许可未解决，尚不可作为公开 release。
- 2026-10-11 的研究索引记录 G1 工程检查通过，G2 正常生理验证仍待独立留出数据，疾病亚型尚待选择。
- 2026-07-11 内部 RC 已通过独立 Conda 解包、38 项测试、四状态真实 `n=1` clean-room、分析和 strict validation；Docker 权威环境与公开许可门仍未完成。

## 十分钟上手

在这台 ARM64 服务器上，先在仓库根目录执行 `source scripts/activate_arm64_env.sh`。在新主机上先安装运行环境并选择匹配架构的 NEST 模块。[环境安装](REPRODUCIBILITY.md) · [端到端示例](docs/project-workflow.md)

```bash
export DNSCA_PACKAGE_ROOT="$PWD"
export PYTHONPATH="$PWD/src"
export HDF5_USE_FILE_LOCKING=FALSE

python -m dn_sca_tus models
python -m dn_sca_tus assets verify
python -m dn_sca_tus doctor
python -m dn_sca_tus run --condition normal --dry-run --output-dir runs
```

安装后可使用 `dnsca` 替代 `python -m dn_sca_tus`。

当前超声调控的模型路线、参数链、运行步骤和对照边界见 `docs/tus_modulation_workflow.md`。

当前五路线目录见
[`tus_route_catalog.py`](src/dn_sca_tus/full_network/tus_route_catalog.py)，其中
`sham`、`direct_lcn`、`sensory_auditory` 和 `off_focus` 是 manifest 中的工程路线，
`thermal` 只保留为独立的 blocked contract，不进入 runner。最新目录审计收据为
[`tus_route_catalog_02`](research/full_network_rebuild_20261219/cycle_127/tus_route_catalog_02/receipt.json)。
该收据和 47 项聚焦测试只证明路线 provenance 与 fail-closed 行为，不证明声学标定、SCA 机制或 TUS 疗效。

深部齿状核 k-Wave 声场、三类DN独立响应、双向协议和candidate晋级状态见 `docs/dn_tus_candidate_workflow.md`。截至 2026-07-16，该链路工程接口已建立，但真实解剖输入和三类DN直接超声电生理仍缺失，因此candidate保持未注册。

2026-07-24 已冻结真实机制预注册起点，并新增 fail-closed 的
`evidence-pack v2` 导入与 DN54 桥接。接口只验证真实数据合同、原始
trace、动物级 split、许可证和 hash，不会把模板或 proxy 计作真实证据：

```bash
dnsca research verify-dn-tus-freeze \
  --manifest research/dn_tus_preregistration_20260724/freeze_manifest.json
dnsca research import-dn-tus-data \
  --manifest /path/to/real_manifest.json \
  --output-dir research/imported/<pack_id>
```

真实 `n=1` 运行需要 NEST 3.9.0、BSB 7.3.1、BSB-NEST 7.3.1，以及通过 `scripts/build_nest_module.py` 构建的 `cerebmodule.so`：

```bash
dnsca run --condition normal --n-runs 1 --seed-base 26040800 --output-dir runs
dnsca analyze --run-dir runs/<run_id>
dnsca validate --run-dir runs/<run_id> --strict
```

DN59 只接受真实 runner 或 validated high-fidelity 输出：

```bash
dnsca extension run dn59 \
  --input real_runner_raw_output.csv \
  --output-dir runs/dn59
```

## 目录边界

- `src/`：模型 API 与 CLI。
- `legacy_runtime/`：保持已验证仿真行为的私有后端，不作为推荐编程接口。
- `assets/`：由 hash 清单锁定的 scaffold、形态、标定和小型参考证据。
- `models/`：版本化模型配置和证据等级。
- `dist/`：内部离线包；不纳入源码仓库。

完整边界见 `MODEL_CARD.md`、`DATA_CARD.md`、`LIMITATIONS.md` 与 `THIRD_PARTY.yml`。

## 2026-12-29 当前审查状态

当前模型仍是工程重构版本。cycle-82 至 cycle-87 的整合审查通过 provenance 和边界检查，未打开任何生物学验证门。全网络收敛入口、当前 solver 入口和模块证据矩阵分别见
`research/full_network_rebuild_20261219/cycle_82/future_convergence_runner/`、
`cycle_83/future_solver_validation_runner/` 和
`cycle_85/current_evidence_matrix_05/`。

旧 solver 收据因 manifest 和 runner 来源哈希不匹配，只保留为历史工程证据。当前全局状态继续为
`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`，不得据此宣称 SCA 机制、TUS 剂量或疗效已经验证。
