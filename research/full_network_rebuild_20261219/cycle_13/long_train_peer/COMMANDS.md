# 运行与核验

工作目录为 `/tmp/dn_clock_second13_h6tTCHJs`，测试解释器为 Python 3.10.12，NumPy 1.26.4，6 个线程控制变量均为 1。实际载入文件路径与版本见 `stage4/versions.json`。仅调用导出目录内的研究模块。导出的 backend/neural.py 只用于 spec.py 所需的有限值判断，未调用内核。

使用随附快照复跑时，在本目录执行以下命令。新目录名不得与既有结果重合。若使用精简包，请先按包内清单展开原始记录。

```bash
sha256sum -c SHA256SUMS --quiet
bash replay.sh repeat01
/root/.cache/dn-sca-tus-arm64/bin/python -I -S -B verify.py repeat01
cmp stage4/overview.json repeat01/overview.json
```

完整报告结构与计数可重复。保管端随机令牌、文件标识、物理路径和相关摘要会变化。复跑时不能将两份收据的哈希直接当作数值结果比较。

固定源文件最初通过 `bash extract.sh` 导出。若本地仍有固定仓库，可执行 `bash check_sources.sh` 对每个文件使用 `git -C /root/work/DN_SCA_TUS_full_network_rebuild show` 逐字核对。该操作的实测输出为 `logs/sources.txt`。复跑无需重新导出或访问仓库。

## 过程记录

初次使用 `PYTHONPATH="$PWD/pinned/src" /root/.cache/dn-sca-tus-arm64/bin/python -B -c 'import sys, csv, numpy;from dn_sca_tus.full_network import conditional as c, measurements as m; print(m, numpy.__version__, csv.field_size_limit())'` 未找到目标模块，见 `logs/initial_import_failure.txt`。测试改用 `-I -S -B`，只将导出 src 与解释器的 NumPy 包目录显式加入搜索路径，并断言所有被测模块来自固定目录。

```bash
bash replay.sh initial > logs/initial.txt 2>&1
bash replay.sh stage2 > logs/stage2.txt 2>&1
bash replay.sh stage3 > logs/stage3.txt 2>&1
bash replay.sh stage4 > logs/stage4.txt 2>&1
/root/.cache/dn-sca-tus-arm64/bin/python -I -S -B verify.py stage4 > logs/verification.txt
bash check_sources.sh > logs/sources.txt
```

各次执行使用当时的工作版 probe.py。前三个版本保存在相应目录中的 `probe_snapshot.py`。第二次的测试发生器将登记表与尖峰文件中的 unit_id 同时改动，未形成预期负控，详情见 `logs/stage2_diagnosis.txt`。修正发生器后完整重测。上述历史目录仅供查验，请使用新目录复跑。

交付前另用 `bash replay.sh confirm` 全量复跑，并执行 `/root/.cache/dn-sca-tus-arm64/bin/python -I -S -B verify.py confirm`。两次 overview.json 和独立核验摘要分别以 cmp 比较，均相同，见 `logs/confirmed.txt`。
