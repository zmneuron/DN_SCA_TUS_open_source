# 运行与失败记录

- 隔离归档初次使用仅含命名空间的 src 路径时，已安装的顶层包优先，报 `ModuleNotFoundError: No module named 'dn_sca_tus.full_network'`。使用临时包标记隔离解决。重跑入口在新解压目录添加空的顶层包标记。目标模块保持原样。
- 暂停前，原有 test_full_network_synaptic.py、test_full_network_replay.py、test_full_network_origin.py 合计 54 passed in 3.14s。运行环境为 Python 3.10.12、NumPy 1.26.4，限制数值库单线程。
- 暂停前的两组波形结果从实际标准输出转记于 prior.json，其中 3 次 500 ms 常量重放失败，已保留报错文字。重跑入口用原参数复构并比较。arithmetic.json 为另做的独立算术检查。
- 条件反例首版让 EPSC 阈值变化同时作用于 IPSC 的计数，IPSC 仍积分所有事件，因此混入第二处改变。废弃该阈值版本，改为只改变 EPSC 阈值并重跑该项。固定后的 IPSC 和基线对照均为 0.0275 pC。另列的 scale 项专门检验数值误换算。
- 条件反例中同一细胞、重复原件、超差频率、错误单位和错误摘要都按预期抛出 ValueError，详见 conditional.json 的 rejected。事件负幅及记录终点事件被拒绝，详见 exchange.json。未在原始数据上执行任何操作。
