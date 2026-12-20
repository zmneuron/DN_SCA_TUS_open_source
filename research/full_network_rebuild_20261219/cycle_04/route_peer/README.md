# 四条超声路线的独立反方复核

审查对象为本地提交 `dbb4150108a530cdba53fec6e91cdac3d7ac519e` 的 `cycle_04/routes_01`。本次追加复核发生在原始结果可见之后。正式收据为 [check_03/receipt.json](check_03/receipt.json)，配对敏感性数据为 [check_03/main_pair_cv.csv](check_03/main_pair_cv.csv)。[登记](protocol.md)和[单元测试日志](tests_02.log)随附。

**结论**　四主条件在这张固定图、五个配对动力学种子和指定合成输入下能产生可区分的全网事件序列。十个条件按输入、全程栅格和末梢读数各得到相同的五个等价类。该结果可以检查合成兴奋性电导的路由与记录一致性，不能识别独立的生物超声机制。动物数为 0，`biological_validation=false`，`pressure_calibrated=false`。该复核没有重跑神经网络，也没有直接记录每个端口实际消耗的超声分量。

## 复算范围与判据

[独立程序](../../../../scripts/research/verify_route_archive.py)未导入原生成器、旧校验器、求解器或生产统计函数。它对照指定提交核验登记中的 27 份源文件和输入摘要，检查原索引、文件集合、历史图标识及每份收据的全部字段。图与各种子细胞参数摘要来自已核实的第三轮历史收据。末梢复算单独从结构种子生成 Lat_E_L 投向 VL_R 的 768 个连接的源细胞出度，按 3 ms 延迟和离散 alpha 核重建末梢到达峰值与面积。整个图的数值动力学未在这里重复求解。

| 内容 | 核对规模 | 结果 |
|---|---:|---|
| 栅格及收据 | 5 个种子 × 10 条件 | 50 份通过，末梢积分最大绝对差为 0 |
| 分群表 | 50 × 2 窗 × 23 组 | 2,300 行，12,844 个连续值，最大绝对差 1.11×10⁻¹⁶ |
| 配对表 | 5 × 45 对 × 2 窗 × 23 组 | 10,350 行，19,441 个连续值，最大绝对差 1.67×10⁻¹⁶ |
| 主条件配对 | 5 × 6 对 × 2 窗 × 23 组 | 1,380 行，补充共同可估计细胞及其地址摘要 |

23 组包括 22 个群体和全网。计数、分母、缺失、地址、时钟与离散标签要求完全一致。连续差值阈值为 1×10⁻¹⁰。每个种子的共同历史核到 tick 20001，含首个到达时刻。四主条件的 60 个全网配对对比来自五个种子反复使用的两段窗口，不能按 60 个独立样本推断。

## 可辨识边界与风险

### 高风险　路线、靶群和输入规模相互混杂

登记生成器 [audit_network_routes.py 第 24–45 行](../../../../scripts/research/audit_network_routes.py#L24) 只向一个预选群的全部细胞写入相同 EX 事件。五个种子中，直接、感觉、靶外路线相对 sham 的首个不同事件均落在相应输入群，首差分别出现在包络启动后 2.0–3.4、1.4–8.5、2.0–4.4 ms。这是两条模拟轨迹最早分离的时点，不能解释为生物通路潜伏期。

| 输入群 | 地址数 | EX 时间常数 ms | 全群脉冲峰值之和 nS | 单细胞合成电导面积 nS·ms | 全群合成电导面积 nS·ms | 停止后单细胞尾部面积 nS·ms |
|---|---:|---:|---:|---:|---:|---:|
| Lat_E_L | 225 | 1.2 | 562.5 | 8.1501 | 1833.78 | 0.0350 |
| MF_L | 100 | 2.0 | 250.0 | 13.5886 | 1358.86 | 0.1019 |
| PC_L | 360 | 1.1 | 900.0 | 7.4701 | 2689.25 | 0.0291 |
| IO_L，共同靶点 | 112 | 1.0 | 280.0 | 6.7900 | 760.48 | 0.0237 |

每个地址收到 2,500 个 0.001 nS 的排程事件，单细胞峰值之和均为 2.5 nS。表中面积按孤立 EX 事件的离散 alpha 核解析求和，另用递推逐步核验，未包括网络回返活动、膜电流或不应期效应。停止后仍有尾部，(2500,3000] ms 窗口不能视作已经完全洗脱。末梢字段 `terminal_dose` 表示 Lat_E_L 至 VL_R 神经投射的累计电导量，与表中的外加 EX 分量也须分开。

五个等价类逐种子一致。① sham、零压力、零增益。② direct、压力与增益反向改变但乘积相同、仅改变载频元数据。③ sensory→MF_L。④ off_focus→PC_L。⑤ sensory 与 off_focus 共用 IO_L。即使输出精确到每个细胞和时刻，也无法从第五类区分两个路线标签。这里没有考察未知种子、噪声或独立样本的分类性能。

最低成本的扩展是首先分别报告等单细胞峰值、等全群峰值及等孤立电导面积的配对对照，保持同一图与动力学种子。验收时分别核对每一类匹配量、地址数和相同靶点反例，保留差异消失或反转的结果。若欲区分真实的感觉与靶外机制，还需要独立的输入与通路证据。

### 高风险　旧校验器可漏过内部不一致

[旧校验器第 76–168 行](../../../../scripts/research/check_network_routes.py#L76) 核对了若干核心统计与输入摘要，但可接受自洽重建索引后的错误元数据。临时副本将某份 direct 的种子改为 7、路线改为 off_focus、校准和生物标签改为真，同时修改占空比、载频、停止时刻、首到达、积分峰值、CSV 窗末及若干比较字段，并把主检查标成失败。旧校验器仍报告零失败。该反例只说明校验覆盖不足，原始封存资料没有这些错误。

保留了[修改脚本](legacy_probe/negative.py)、[修改后索引](legacy_probe/modified_index.json)、[旧检查收据](legacy_probe/old_checker_receipt.json)及[新脚本拒绝记录](rejected_legacy_probe_02/failure.json)。旧检查运行时另一个任务已将工作树 HEAD 推进至 bff1f4ed，复制的旧脚本、通用工具和 manifest 与 dbb41501 对应文件摘要一致。新版首先拒绝错误的主检查标记。单元测试还逐个修改收据和 CSV 字段以独立验证拒绝路径，避免因首个错误而漏测余项。正式通过须同时满足历史摘要、文件完整性和全字段重算。

### 中风险　可估计 ISI-CV 的细胞集合会变

原配对表使用各条件独立可估计细胞的均值之差。每窗至少 3 个尖峰、至少 2 个完整间隔，间隔标准差按样本标准差计算。共同细胞对照先按 GID 取交集，再取同一细胞右减左的均值。原结果与共同细胞结果均保留，两差值绝对量均超过 1×10⁻¹⁰ 时才记录方向翻转。

| 指标 | 全网 | Lat_E_L |
|---|---:|---:|
| 主条件配对数 | 60 | 60 |
| 可估计成员改变 | 59 | 20 |
| 两侧人数相等但成员不同 | 10 | 1 |
| 共同细胞对照出现方向翻转 | 6 | 2 |

种子 20261223 的停止后 Lat_E_L 中，direct 减 sham 的 ISI-CV 差由 −0.007638 变为 +0.000456。原分母为 sham 212、direct 210，共同 209，见[第 1135 行](check_03/main_pair_cv.csv#L1135)。种子 20261220 的刺激期全网 direct 与 off_focus 均有 2,305 个可估计细胞，共同 2,302 个，方向仍翻转，见[第 484 行](check_03/main_pair_cv.csv#L484)。另有一次全网计数相等但地址或时刻不同，见[第 1243 行](check_03/main_pair_cv.csv#L1243)。IO_L 在停止后的 30 个比较中无共同可估计 CV，缺失保持为空。建议今后同时给出各自分母、共同分母和成员摘要，并同时报告精确事件与总计数。

### 中风险　外层门控、脉冲开启、排程和积分有四种时间含义

旧版 [runner.py 第 207–210 行](../../../../src/dn_sca_tus/full_network/runner.py#L207) 将 `effective_blocks` 写入 `tus_active_fraction`。本次按历史语义核对，500 表示等效 0.5 ms 块数。外层门控 [2000,2500) ms 为 500 ms，占全程 1/6。累计脉冲开启 250 ms，占全程 1/12。零压力和零增益保留相同门控元数据，实际排程事件数为零。首到达 tick 20001 最早影响下个积分步结束的 tick 20002。最后到达 tick 24995，主数据没有到仿真结束仍待处理的事件。

[时间反例](../../../../tests/unit/test_full_network_route_archive.py#L149) 用 0.04 ms 宽的合成包络分别从 0.01 和 0.05 ms 开始。0.1 ms 步长下，二者都在 tick 1 和 11 写入相同事件。步长细化到 0.025 ms 后可以区分。另一个反例在末步内启动脉冲，排程量大于零而积分量为零。两例均由单地址队列直接截获调用。验收应核对分步事件、延迟、末步待处理与实积分账，输出端不能据同一离散波形反推唯一的连续时间包络。

### 实测资料的边界

[实测收据](../field_01/receipt.json)保留 mV 输出、实测中心频率 0.48 MHz 和标称 0.5 MHz。3 mm 位置的 L8/F8 是单点电压输出比，F 列没有独立标签。未见根据该比值或表中 mV 换算神经输入。截图记载的 300 ms 与本批工程设置的 500 ms 是两种来源，截图与测量表的关联尚未建立。代码 [tus.py 第 77–98 行](../../../../src/dn_sca_tus/full_network/tus.py#L77) 读取电压先验。[第 161–214 行](../../../../src/dn_sca_tus/full_network/tus.py#L161) 根据合成乘积和时间重叠排程。载频未进入神经更新。没有可用于动物的声压、温升或实际靶区结论。

## 复现与修订记录

在包含 dbb41501 完整历史的独立工作树根目录运行以下命令。每次使用新的输出目录，脚本拒绝覆盖。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src
PY=/root/.cache/dn-sca-tus-arm64/bin/python
TMP=$(mktemp -d)
"$PY" scripts/research/verify_route_archive.py --output "$TMP/verified"
"$PY" -m pytest -vv -p no:cacheprovider tests/unit/test_full_network_route_archive.py
```

旧版联动反例只在临时副本中重现。下列最后一条命令应返回非零。旧校验器依赖复制路径下的项目根目录，因此保留原脚本包相对位置，并只为查询 HEAD 指定 Git 目录。

```bash
R=research/full_network_rebuild_20261219/cycle_04
cp -r "$R/routes_01" "$TMP/probe"
cp "$R/route_peer/legacy_probe/negative.py" "$TMP/"
git archive dbb41501 scripts/research/check_network_routes.py scripts/research/network_artifacts.py src/dn_sca_tus/full_network/manifest_v2.json | tar -x -C "$TMP"
"$PY" "$TMP/negative.py"
cmp "$TMP/probe/sha256.json" "$R/route_peer/legacy_probe/modified_index.json"
GIT_DIR=$(git rev-parse --absolute-git-dir) PYTHONPATH="$TMP" "$PY" "$TMP/scripts/research/check_network_routes.py" --input "$TMP/probe" --output "$TMP/old_check"
"$PY" scripts/research/verify_route_archive.py --input "$TMP/probe" --output "$TMP/rejected"
```

初版独立校验器的样本 CV 公式漏乘间隔数，首行即失败，见 [check_01](check_01/failure.json) 与[修复差异](check_01_to_02.diff)。用不等长间隔对照 `std(ddof=1)/mean` 增加单测。[check_02](check_02/receipt.json) 完成全字段核验，其中的 `gate_fraction_of_run` 表示累计脉冲开启占比。[check_03](check_03/receipt.json) 将外层门控与累计开启分列，增加孤立电导面积及递推复核，见[变更记录](check_02_to_03.diff)。两次的共同细胞 CSV 逐字节一致，最终专项测试 46 项通过。没有改写路线或实测原始数据。
