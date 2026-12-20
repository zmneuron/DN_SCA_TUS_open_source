# 单条电流记录接入

[最小 CSV 例子](run_01/synthetic_trace.csv)仅用于工程检验。每文件一只动物、一细胞、一个独立记录、一个测量类型及一个电压钳设置。原始电流保留向外为正的 pA，时间采用 ms，保持电位用 mV。左端采样，最后一行覆盖一个完整采样间隔，显式 stop 为记录上界。严禁把 EPSC 和 IPSC 的非同步记录拼接成一条已知时序。保留原始采集格式、转换版本、液接电位、漏电、钳制与串联电阻质控及拒绝原因。仅导入 CSV 不能判定这些实验质控通过。

1. 分别登记动物、同窝、条件、批次、分区和别名。用同一 Cohort 贯穿各模态，原始文件生成 SHA-256，注册 Sample 的 modality 为 synaptic_current。样本准备、身份和证据标签须与文件一致。只允许 train 或 calibration 中已确认且获相应用途授权的单条记录用于开发。D_TUS 的前瞻结局不得暴露。
2. 用 load_current_waveform(path, animal_splits=cohort) 读取，校验登记和 CSV。用 replay_current(waveform, dt_ms=..., duration_ms=..., start_ms=...) 切取指定区间。此处 start_ms 为记录时钟。选择区间的 signed pA·ms 除以 1000 得 pC。程序未减基线或依据受体名强制变号。
3. 用 CurrentDrive(replay, population, local_id, onset_ms=..., registry=registry, sample_id=...) 声明神经元地址。此处 onset_ms 为模拟时钟。运行 runner.run_raw(..., current_drive=drive)。输入区间结束后才可用，因此需要多一个神经步才能真正送入最后一个区间的均值。收据区分已经应用、处于不应期以及窗外排队三者。若保持原生突触通路，重放是附加电流，可能重复计算背景。要检验波形本身须使用隔离或明确记录的替换对照。
4. 事件表是另一种制品。可选 record_start_ms、record_stop_ms 必须成对出现，缺少观察时长不给频率。原 source_label 单列未验证来源。只有明确选择该列才作为声明的标签，不作为解剖证据。峰值乘衰减只给出代理。合成双指数的 rise_ms 与 decay_ms 仅指指数时间常数，不能直接套用测得的 10–90% 上升时间。

复算命令为 `PYTHONPATH=.:src python scripts/research/audit_network_replay.py --output <新的目录>`。本地登记检查不能阻止流程外查看数据。必须把盲法、原始材料与时间戳交由独立保管流程。
