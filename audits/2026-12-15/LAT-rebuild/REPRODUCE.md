# 独立审查轻量复现

本目录保存了审查日志、冻结计划、代码、结果索引和失败记录。大型结果、公开原始数据和本地附件不纳入轻量 Git 包。所有外部数据均以 DOI、URL、版本、SHA-256、许可和下载日志索引。

## 环境

- Python 3.10.12
- NumPy 1.26.4
- SciPy 1.13.1
- pandas 2.2.2
- pytest 8.3.5
- C++17 编译器

## 最小复现

```bash
cd /root/work/DN_rebuild_20261215
.venv-build/bin/python -m pytest -q
cd review/quantile/independent_dmm
../../../.venv-build/bin/python read.py
../../../.venv-build/bin/python construct.py
../../../.venv-build/bin/python check.py
```

公开图 3E/F 的独立复核不恢复真实逐鼠数据。`first_review.md`、`directions.tsv`、`cross_bounds.tsv` 和 `cross_pairs.tsv` 记录界、反例和限制。

## 状态标签

`engineering` 表示代码或数值流程可复现。`synthetic` 表示合成数据。`public-neighbor` 表示公开邻近条件。`animal-confirmatory` 仅在本批真实动物数据和预先冻结分析满足后使用。本目录没有 `animal-confirmatory` 结果。
