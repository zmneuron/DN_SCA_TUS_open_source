# 精简交付包

报告与关键摘要可直接阅读。下列命令可在包的副本内恢复各次试验的合成原件、账本、保管收据和历史程序。压缩包不包含已展开的摘要文件。

```bash
sha256sum -c SHA256SUMS --quiet
tar --keep-old-files -xzf records.tar.gz
sha256sum -c RECORDS.sha256 --quiet
```

独立复跑不依赖压缩包中的原始记录，只需要本文档同级的固定源码与脚本。复跑命令见 COMMANDS.md。
