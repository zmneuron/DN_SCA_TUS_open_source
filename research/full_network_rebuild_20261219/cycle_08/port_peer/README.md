# 独立门控复核

版本见 commit。审查报告原文、独立程序和原始 results 含反例、标准错误和汇总已保存。已在隔离副本逐项核对 SHA256SUMS。tree 对应提交可通过 Git 还原，无须另存代码副本。在本目录执行下列检查，仅在需要重现旧版时运行最后一行。

```bash
grep -v '  tree/' SHA256SUMS | sha256sum -c -
bash scripts/reproduce.sh
```

15 组逐项检查为归档离线复算。短例捕获真实调用故障。M0 未独立动态重演。
