# 发布目录说明

本分支按功能保留目录边界，便于从代码、配置、测试和审计材料分别进入。

| 目录 | 内容 |
| --- | --- |
| `src/dn_sca_tus/` | 模型 API、full-network runner、机制交换、TUS 路由和刺激后端 |
| `models/` | 版本化 manifest、模型参数、动物数据模板和身份 sidecar 模板 |
| `assets/` | 已登记的 scaffold、形态、标定表和小型参考资产 |
| `tests/unit/` | 单元测试、接口合同和 fail-closed 审计测试 |
| `scripts/` | canonical 运行包装器和可复算研究审计脚本 |
| `docs/`、`MODEL_CARD.md`、`REPRODUCIBILITY.md` | 架构、参数层、运行方法、证据边界和复现说明 |
| `docker/`、`environment.yml`、`requirements-lock.txt` | 环境与部署配置 |
| `research/` | 已跟踪的审计摘要、manifest 和结果合同 |

`research/full_network_rebuild_20261219/cycle_*` 中的临时日志、逐轮 receipt、运行缓存和
原始输出不属于代码发布，因此不随本次提交进入远程仓库。大型视频、raw 数据、NumPy
缓存、压缩分片和 Python 字节码同样排除。这样既保留可运行的模型代码，也避免把研究工作区
按时间顺序堆成不可维护的文件集合。

当前 canonical 模型是 `sca_lcn_tus_full_network`。它保持
`SCA_unspecified`、`real_samples=0`、`animal_count=0`、`biological_validation=false`
和 `scientific_completion=false`，代码发布不等于生物学或临床验证完成。
