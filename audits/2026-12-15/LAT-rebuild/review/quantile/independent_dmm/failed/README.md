# 首轮程序错误，所有输出作废

construct_bad_matrix.py 使用按列排序后的单位阵调用 np.quantile 生成线性权重，这会改变秩位置。四次优化都未成功，故 invalid_first_attempt.txt 所有数值不能解释。已替换成先求有序秩坐标上分位点的插值位置，再映射到相邻标准基。后续每次直接用 np.quantile 对见证重算核验。

第一次修正读取位置后的 preliminary_generator.py 与 first_corrected.txt 保留。E 的 0.9 像素见证有效，F 的 WT 求解器退出异常，故不采用该次 F 输出。parameter_sweep.txt 列出 steps=0.0001、逐个容差的试算。输出 False 代表求解器未通过，不能据此宣称不可行。bounds_first.txt 的 Welch 只列等 SD 对角端点，最终表用自由度下界做严格包络。
