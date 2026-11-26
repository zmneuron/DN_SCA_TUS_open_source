# Contributing

所有变更必须保持模型证据等级和单位边界。新增模型需更新 `model_registry.yaml`、资产 manifest、测试与相应模型卡；不得通过降低 gate、删除 negative control 或把 proxy 改名为 real evidence 使结果“通过”。

提交前运行：

```bash
python -m compileall -q src legacy_runtime
python scripts/check_dependency_closure.py
pytest -q
```

