# 窗口一健康基线、皮层架构与连接完整性审计

## 审计边界

本审计只在窗口一目录写入结果，并只读主工作树的固定源码与 manifest。当前全局状态保持 `SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`。所有数值都是 reduced-network engineering smoke 或软件合同检查，不能写成健康动物生理验证。

主窗口输入已读取并记录为以下快照。`cycle_15/decision_status_20261228.md` 将 cortex-integrated baseline 标为 Revise，`cycle_17/decision_status_20261228.md` 将 Golgi 环路标为 `Revise, blocked`。顶层 `final_audit.md` 和 `optimization_log.md` 均保持“工程证据与生物学验证分离”的边界。

## 入口、进程与复现

- manifest: `/root/work/DN_SCA_TUS_full_network_rebuild/src/dn_sca_tus/full_network/manifest_v2.json`，输入哈希见 `architecture_probe_receipt.json`。
- 运行入口：`dn_sca_tus.full_network.FullNetworkRunner.run_raw`，只读使用 `mode=MP`、`membrane_solver=exponential_midpoint`、`exchange_ms=0.5 ms`。
- Python：`/root/.cache/dn-sca-tus-arm64/bin/python3.10`，命令保存在 `run_command.txt`。
- 进程快照保存在 `process_snapshot.txt`。窗口一脚本运行结束时没有残留的 `run_window01_audit.py` 进程。主机仍有窗口二审计与其他项目进程，它们未被本窗口操作。
- 独立复算：`independent_recalculation.json` 重新加载 8 个事件文件并按固定 GID roster 重算群体计数，8/8 通过。
- 软件合同复核：`unit_test_smoke.log` 记录 `test_full_network_contract.py` 与 `test_full_network_source_ports.py` 共 51 项通过。该测试只验证接口和来源统计，不增加生物学证据。

## 固定图摘要

| 项目 | 值 |
|---|---:|
| model_id | `sca_lcn_tus_full_network` |
| version | `0.2.0-engineering` |
| seed | `20261219` |
| dt_ms | `0.1` |
| registered_core_edges | `46540` |
| registered_core_pathways | `20` |
| dynamic_backend_edges | `70876` |
| dynamic_backend_pathways | `50` |
| disease_profile | `SCA_unspecified` |
| real_samples | `0` |
| animal_count | `0` |
| biological_validation | `False` |

## 目标群体入度、出度和动态状态

入度和出度以 native graph 的实际地址边计数。平均入度/出度可由总边数除以群体 count 得到。动态列来自 200 ms H_sham/D_sham 的 native source-port observer，按受体端聚合。受体端聚合不能把共享 EX/IN 端口的贡献唯一归因到某一条通路。

| 群体 | 单元数 | 入边 | 出边 | 入通路数 | 出通路数 | 200 ms H_sham 尖峰 | 200 ms H_sham 端口动态 |
|---|---:|---:|---:|---:|---:|---:|---|
| Granule_L | 1000 | 12000 | 2880 | 2 | 3 | 10539 | EX bins=9377, IN bins=0, SLOW bins=0 |
| Golgi_L | 50 | 0 | 4000 | 0 | 1 | 0 | EX bins=0, IN bins=0, SLOW bins=0 |
| MF_L | 100 | 600 | 23595 | 2 | 6 | 125 | EX bins=543, IN bins=0, SLOW bins=0 |
| PC_L | 360 | 18720 | 16465 | 5 | 3 | 4661 | EX bins=26986, IN bins=41999, SLOW bins=0 |
| Lat_I_NO_L | 112 | 7907 | 672 | 5 | 1 | 577 | EX bins=2311, IN bins=44620, SLOW bins=0 |
| Basket_L | 36 | 360 | 1800 | 1 | 1 | 443 | EX bins=3677, IN bins=0, SLOW bins=0 |
| Lat_E_L | 225 | 21067 | 9087 | 6 | 4 | 133 | EX bins=530, IN bins=113691, SLOW bins=469 |
| Stellate_L | 36 | 360 | 1800 | 1 | 1 | 437 | EX bins=3644, IN bins=0, SLOW bins=0 |
| IO_L | 112 | 1120 | 3654 | 2 | 5 | 30 | EX bins=0, IN bins=3386, SLOW bins=0 |
| Lat_I_local_L | 37 | 3486 | 1835 | 5 | 3 | 51 | EX bins=1228, IN bins=14819, SLOW bins=0 |

### 逐通路参数（目标群体相关）

| 通路 | 源→靶 | 边数 | 极性 | 延迟 ms | 峰值 nS | 端口 | 地址来源 |
|---|---|---:|---|---:|---:|---|---|
| mossy_fibers_to_purkinje | MF_L→PC_L | 12600 | excitatory | 4.5 | 0.5 | EX | registered_BSB_scaffold |
| mossy_fibers_to_dn_excitatory_glutamatergic | MF_L→Lat_E_L | 1125 | excitatory | 1.5 | 1.5 | EX | registered_BSB_scaffold |
| mossy_fibers_to_dn_excitatory_glutamatergic_slow | MF_L→Lat_E_L | 1125 | excitatory | 1.5 | 1.5 | SLOW | registered_BSB_scaffold |
| purkinje_to_dn_excitatory_glutamatergic | PC_L→Lat_E_L | 11250 | inhibitory | 2 | 0.8 | IN | registered_BSB_scaffold |
| dn_inhibitory_local_to_excitatory | Lat_I_local_L→Lat_E_L | 1267 | inhibitory | 2 | 0.05 | IN | registered_BSB_scaffold |
| dn_excitatory_to_inhibitory_local | Lat_E_L→Lat_I_local_L | 1681 | excitatory | 2 | 0.3 | EX | registered_BSB_scaffold |
| io_to_purkinje | IO_L→PC_L | 360 | excitatory | 4 | 30 | EX | registered_BSB_scaffold |
| dn_inhibitory_nucleo_olivary_to_io | Lat_I_NO_L→IO_L | 672 | inhibitory | 3 | 0.045 | IN | registered_BSB_scaffold |
| purkinje_to_dn_inhibitory_nucleo_olivary | PC_L→Lat_I_NO_L | 3920 | inhibitory | 3.5 | 0.15 | IN | registered_BSB_scaffold |
| dn_excitatory_to_inhibitory_nucleo_olivary | Lat_E_L→Lat_I_NO_L | 2588 | excitatory | 2 | 0.2 | EX | registered_BSB_scaffold |
| dn_inhibitory_local_to_local | Lat_I_local_L→Lat_I_local_L | 177 | inhibitory | 2 | 0.5 | IN | registered_BSB_scaffold |
| dn_inhibitory_local_to_nucleo_olivary | Lat_I_local_L→Lat_I_NO_L | 391 | inhibitory | 2 | 0.1 | IN | registered_BSB_scaffold |
| dn_rim_excitatory_to_excitatory | Lat_E_L→Lat_E_L | 4050 | excitatory | 1.5 | 0.4 | EX | registered_BSB_scaffold |
| io_to_dn_excitatory_glutamatergic | IO_L→Lat_E_L | 2250 | excitatory | 4 | 0.4 | EX | registered_BSB_scaffold |
| io_to_dn_inhibitory_local | IO_L→Lat_I_local_L | 148 | excitatory | 4 | 0.4 | EX | registered_BSB_scaffold |
| io_to_dn_inhibitory_nucleo_olivary | IO_L→Lat_I_NO_L | 448 | excitatory | 4 | 0.4 | EX | registered_BSB_scaffold |
| mossy_fibers_to_dn_inhibitory_local | MF_L→Lat_I_local_L | 185 | excitatory | 1.5 | 1 | EX | registered_BSB_scaffold |
| mossy_fibers_to_dn_inhibitory_nucleo_olivary | MF_L→Lat_I_NO_L | 560 | excitatory | 1.5 | 0.5 | EX | registered_BSB_scaffold |
| purkinje_to_dn_inhibitory_local | PC_L→Lat_I_local_L | 1295 | inhibitory | 3 | 0.02 | IN | registered_BSB_scaffold |
| olivary_to_olivary_registered | IO_L→IO_L | 448 | inactive | 2 | 0 | EX | registered_BSB_scaffold |
| Ia_to_MF | Ia→MF_L | 400 | excitatory | 7 | 0.22 | EX | synthetic_fixed_indegree |
| Skin_to_MF | Skin→MF_L | 200 | excitatory | 6 | 0.38 | EX | synthetic_fixed_indegree |
| Lat_to_VL | Lat_E_L→VL_R | 768 | excitatory | 3 | 1 | LATIN | synthetic_fixed_indegree |
| MF_to_Granule | MF_L→Granule_L | 8000 | excitatory | 2 | 0.5 | EX | synthetic_fixed_indegree |
| Golgi_to_Granule | Golgi_L→Granule_L | 4000 | inhibitory | 2 | 0.2 | IN | synthetic_fixed_indegree |
| Granule_to_PC | Granule_L→PC_L | 2160 | excitatory | 2 | 0.5 | EX | synthetic_fixed_indegree |
| Granule_to_Basket | Granule_L→Basket_L | 360 | excitatory | 2 | 0.3 | EX | synthetic_fixed_indegree |
| Granule_to_Stellate | Granule_L→Stellate_L | 360 | excitatory | 2 | 0.3 | EX | synthetic_fixed_indegree |
| Basket_to_PC | Basket_L→PC_L | 1800 | inhibitory | 2 | 0.1 | IN | synthetic_fixed_indegree |
| Stellate_to_PC | Stellate_L→PC_L | 1800 | inhibitory | 2 | 0.1 | IN | synthetic_fixed_indegree |

## Golgi_L 结构缺口

native graph 明确得到 `Golgi_L` 入度 0、出度 4,000。当前只有 `Golgi_L→Granule_L` 抑制边（共 4,000 条地址边，Granule 平均每个单元 4 条入边），没有 `MF_L→Golgi_L` 或 `Granule_L→Golgi_L`。因此 Golgi 只能靠人工/外部电流激活，不能作为当前健康颗粒层的动态门控环。

四个 200 ms H/D smoke 组合在 `Golgi_L` 均为 0 尖峰，且 H_sham 与中性 D_sham 的全群事件和 Golgi 结果逐组合一致。这是当前中性工程条件的负结果，不能解释为动物 Golgi 静默。

文献边界已经按主窗口资料核对。Nakanishi 2009（DOI 10.1016/j.neuroscience.2009.01.028）和 Geminiani et al. 2019（DOI 10.3389/fncom.2019.00035）支持 Golgi 细胞、颗粒细胞及颗粒层门控的连接类别。Ankri et al. 2015（DOI 10.7554/eLife.06262）提示核团抑制输入也可调节 Golgi 活动。当前工作区没有与本项目物种、年龄、小叶、记录温度和记录模式逐字段对齐的 MF→Golgi/Granule→Golgi 原始连接概率、诱发波形、权重和时延。上述 DOI 不能直接填入当前模型参数。

通过条件是同物种/同年龄范围/同小叶的 Golgi 身份确认、MF→Golgi 和 Granule→Golgi 的诱发 EPSC 峰值/电荷/失败率/连接概率/延迟、Golgi 自发 spike/F-I/被动参数以及动物级留出复核同时达标。任一来源无法区分、只能人工直流驱动或没有留出约束，都维持 blocked。

## 健康 baseline smoke 结果

实跑组合为 seed 23、29 × dt 0.1、0.05 ms × H_sham、D_sham，共 8 个 200 ms 运行，全部返回 canonical backend。D_sham 只作为 `SCA_unspecified` 中性工程负对照。

| 条件 | seed | dt ms | 总尖峰 | Golgi | Granule | PC | Lat_E | Lat_I_local | Lat_I_NO | IO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H_sham | 23 | 0.1 | 18169 | 0 | 10539 | 4661 | 133 | 51 | 577 | 30 |
| D_sham | 23 | 0.1 | 18169 | 0 | 10539 | 4661 | 133 | 51 | 577 | 30 |
| H_sham | 23 | 0.05 | 18177 | 0 | 10552 | 4668 | 131 | 51 | 577 | 30 |
| D_sham | 23 | 0.05 | 18177 | 0 | 10552 | 4668 | 131 | 51 | 577 | 30 |
| H_sham | 29 | 0.1 | 18181 | 0 | 10759 | 4658 | 130 | 54 | 589 | 44 |
| D_sham | 29 | 0.1 | 18181 | 0 | 10759 | 4658 | 130 | 54 | 589 | 44 |
| H_sham | 29 | 0.05 | 18203 | 0 | 10783 | 4669 | 130 | 54 | 589 | 44 |
| D_sham | 29 | 0.05 | 18203 | 0 | 10783 | 4669 | 130 | 54 | 589 | 44 |

### 事件指标、F-I、被动参数和反跳

`physiology_readout_receipt.json` 保留每群体的 firing rate、ISI-CV、CV2、长暂停比例及有效分母。静默或不足 3 个尖峰的指标保留为 `null`，没有填零。EPSC/IPSC 统计来自工程端口的 EX/IN/SLOW 正事件 bins、峰值和面积汇总，`measured_EPSC_IPSC=false`。

F-I、有效输入电阻、膜时间常数和反跳是在固定图内给首个目标单元施加合成直流的 embedded engineering probe。Golgi、Lat_E 和 PC 的 F-I 曲线已运行 0–200 pA。Golgi 在 0/50 pA 不放电，在 100/150/200 pA 分别出现 11/20/27 个尖峰（300 ms）。Golgi 的有效输入电阻探针约 123.94 MΩ，时间常数拟合未得到可接受的单指数，反跳为 0。PC 反跳探针得到 13 个事件，Lat_E 反跳为 0。Lat_E 的被动差分为负，说明网络耦合与脉冲状态污染该 probe，不能当作 patch-clamp 输入电阻。

这些结果只证明当前工程单元可以被数值电流驱动，以及某些读出在固定网络内可计算。它们没有物种、年龄、核团细胞身份、温度、记录模式或动物分母，因此不能升级为健康生理验证。

## 时间步、随机种子、初始条件与失败保存

- 时间步：0.1 与 0.05 ms 均完成 200 ms H/D smoke。差异应按每个群体和指标在收据中查看，不能把一次短窗相同计数当作收敛证明。
- 随机种子：23 与 29 固定结构 seed=20261219，保留单元初态/偏置随机化的工程差异。它们不是动物重复。
- 初始条件：当前运行使用 native 默认随机初始膜电位。`Golgi_L` 仍无入度，初态改变无法制造图上上游连接。专门的初始条件敏感性尚未具备可比较的生理目标，因此不做优化选择。
- 失败/阴性：请求的 M3 当前源码未实现，记录在 `physiology_readout_receipt.json` 的 `M3.status=not_implemented_in_current_source`。`Golgi_L` 0 入度、0 动态尖峰、Lat_E 负输入电阻拟合、Golgi tau 未定义和全局生物学门未打开均保留为阴性结果。没有把失败结果删除或改写为成功。

## M0/M1/M2/M3 比较

当前源码的 `final_model.model_hierarchy` 只有 M0_null、M1_LIF 和 M2_AdEx。M0 是外部参考指标的零条件效应模型，M1 是导电型 LIF，M2 是导电型 AdEx。它们使用相同合成事件轴、导纳单位、时间步、观察窗和 seed=23。没有独立观测目标，因此只做描述，不选择模型，也不能估计参数可辨识性。M3 在当前 source tree 不存在，不能凭空补写。

| 模型 | 预测能力 | 参数可辨识性 | 数值稳定性 | 当前决策 |
|---|---|---|---|---|
| M0_null | 只重复参考向量，不响应事件条件 | 无法由当前数据辨识 | 不是动态求解器 | 保留为零条件效应参考 |
| M1_LIF | 在本合成事件轴下 0 Hz，CV/长暂停未定义 | 无观测目标，不能评分 | 与 M2 共用 dt/seed 合同，工程上可运行 | 保留为 DN-focused calibration 候选 |
| M2_AdEx | 在本合成事件轴下 0 Hz，CV/长暂停未定义 | 无观测目标，不能评分 | 与 M1 共用 dt/seed 合同，工程上可运行 | 保留为 DN-focused calibration 候选 |
| M3 | 当前未实现 | 不适用 | 不适用 | 失败记录，禁止伪造 |

## 参数证据登记原则

`baseline_parameter_matrix.md` 对每个群体内在参数和每条目标通路列出当前值、DOI/图表、物种年龄、核团与细胞身份、温度、记录模式及外推限制。凡当前源码没有逐字段原始记录者均明确标为“未登记”，而不是用邻近论文补齐。

## 核心代码修改决定

本窗口没有修改共同 manifest、runner、疾病模块或 TUS 核心模块。当前建议主窗口**暂不整合核心代码修改**。Golgi 修复只应在隔离分支生成 MF→Golgi、Granule→Golgi 候选接口、单元测试和回滚方案，待连接数据进入后再由主窗口审查。具体方案见 `golgi_reconstruction_plan.md`。

## 结论

当前可保留的是固定 reduced scaffold、事件时间轴、受体端口统计接口、M0/M1/M2 的 DN-focused calibration 层和可复算的工程 smoke。不能保留为健康小脑皮层生理验证的是 Golgi 门控、细胞级 EPSC/IPSC、F-I/输入电阻/膜时间常数的动物解释、M3 预测和任何 SCA/TUS 机制结论。
