# 独立原件核验的归档

审查固定在 c409646063c6474f929c299dae1c0c581d95b82a。report_zh.md 和 failures.tsv 是审查者原文，run01、run02 为其汇总。original_runs.tar.gz 保留两轮合成目录、一次独立复核及命令日志。没有重复存储代码快照。接收时已对原始 core.sha256 和 detailed.sha256 逐项核对。原文的绝对路径指临时运行环境。

在本工作树的仓库根目录按下列命令复现旧反例。源代码和新测试只写在临时目录中。复现器使用审查时记录的 Python 解释器。切换环境时用同依赖的 Python 替代。

```bash
set -euo pipefail
base="$PWD/research/full_network_rebuild_20261219/cycle_08/clamp_peer"
work="$(mktemp -d /tmp/dn_clamp08_XXXXXXXX)"
(cd "$base" && sha256sum -c runs.sha256 && tar xzf original_runs.tar.gz -C "$work" && cp *.py *.sha256 verify.sh *.md failures.tsv "$work")
bash "$work"/evidence/00.sh "$work"
(cd "$work" && sha256sum -c core.sha256 && sha256sum -c --quiet detailed.sha256 && bash verify.sh)
```

该操作仅在需要复现旧故障时使用。当前修正的验收使用新的独立目录和判据。
