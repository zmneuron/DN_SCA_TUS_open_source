# PC 抑制损失机制可辨识性反例

在同一固定 scaffold、同一 seed=23 和 1 s 窗口下，比较了带局部抑制补偿与不带局部补偿的两个工程 profile。它们的 PC 因子和 Lat_E intrinsic 候选相同，但 `Lat_I_local→Lat_E` 轴不同。

四个 Lat_E 读出差值为 `{'firing_rate_hz': 0.013333333333333641, 'cv2': 0.00792422412718452, 'isi_cv': 0.00026385808971174374, 'long_pause_fraction': 0.0037875457095370435}`，预声明工程容差为 `{'firing_rate_hz': 0.1, 'cv2': 0.01, 'isi_cv': 0.01, 'long_pause_fraction': 0.01}`，因此当前状态为 `non_identifiable_under_declared_readouts`。这表示仅凭这些读出不能唯一归因，应优先采集 PC-evoked IPSC、局部抑制突触和共同事件时序，而不是继续调静态比例。

该收据是合成反例，不能作为 SCA 或超声生物学证据。
