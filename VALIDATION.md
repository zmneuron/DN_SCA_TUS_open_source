# Validation

## 分层测试

1. 静态：Python 编译、registry schema、路径闭包。
2. 资产：每个 bundled file 的 SHA256。
3. 环境：NEST、BSB、NESTML 和自定义模型接口。
4. smoke：四状态 `n=1`，输出 H5、manifest 和分析摘要。
5. 科学回归：主线 `n=6/n=10`、DN_I guardrail、healthy-cost 和候选门。
6. clean-room：禁网、无原工作区、重复运行不污染源码。

## 指标边界

- paper endpoint：含 silent-neuron zero fill 的群体统计。
- population mean：群体平均活动读数。
- active-neuron median：只对活跃细胞的生理 QC。

三者不可互相替代。平均 DN_E firing rate 下降本身不能证明有效抑制或治疗有效。

