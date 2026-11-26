# 数据索引与恢复

源码仓库内有三套 BSB 骨架、SWC、标定表、刺激协议、冻结参数、研究源表及派生证据。研究材料按原项目路径存放，已有脚本可直接定位输入。[模型资产](../assets/ASSET_MANIFEST.json) · [数据来源与使用边界](../DATA_CARD.md) · [研究阶段索引](../research/modeling_revision_status.json)

内部数据快照对应 7,061 个可恢复文件，合计 61.50 GiB。GitHub 附件有 195 个分卷，共 47.14 GiB。每个文件记录相对路径、字节数和 SHA-256，每个分卷单独记录 SHA-256。两个可无损重建的文件分别从 GEO 原始 gzip 和离线包内嵌的 Conda 归档恢复，已核对其展开后哈希。[逐文件清单](archive-files.tsv) · [分卷校验](archive-parts.sha256) · [私密数据附件](https://github.com/zmneuron/DN_SCA_TUS_open_source/releases/tag/server-data-20261126)

| 分组 | 内容 |
| --- | --- |
| research-expression | GSE246183 小鼠单核表达、GSM4873765 抑制性细胞资料及研究源表 |
| research-recordings | 公开电生理资料、NWB、补充材料与相应对照 |
| research-anatomy | 组织图、切片映射原件及坐标配准工具快照 |
| research-simulation | 研究侧全网络 smoke 原始输出、研究图和研究工具附属文件 |
| results-mechanistic、results-sca、results-network | 机制、疾病状态与网络时序各批次的原始 H5、指标、日志、配置 |
| runs | 主线、候选和假说分支的历史运行目录 |
| figures-and-outputs | 历史结果图、表、声场及导出报告 |
| offline-rc | 2026 年 7 月内部离线包、收据及其嵌入的环境 |

[运行索引](run-index.tsv) 汇集 runs、results 及研究侧全网络 smoke 中带 provenance.json 的 141 个运行目录，可按 model_id、原记录状态、seed_base 和 H5 个数筛选。128 条原记录为 completed，13 条为 dry-run。接收数据、完成仿真及通过研究验证分别由其自身记录说明。

## 下载

在已克隆的仓库内运行。工具依赖 Python 3.9 或以上版本、GitHub CLI、zstd、GNU tar，以及该私密仓库的读取权限。可按组、单文件或目录前缀恢复，默认目标是当前仓库。

```bash
python3 scripts/restore_project_data.py --group figures-and-outputs
python3 scripts/restore_project_data.py --path research/open_data_v25_sca1_cell_resolved/raw
python3 scripts/restore_project_data.py --path runs --dest /srv/dnsca-data
python3 scripts/restore_project_data.py --all --dest /srv/dnsca-full
```

工具先核对分卷，再逐文件校验字节数与 SHA-256。目标中内容相同的文件可直接复用，遇到同名异内容时会提示选择新目录或显式使用 --replace。完整恢复建议使用空目标目录，删除记录会从最新恢复集合中移除；已有目录内的旧文件由持有人决定是否清理。全量恢复需同时容纳已恢复文件和当前组的临时压缩分卷。

后续增量的文件映射和分卷摘要位于 data/server-updates.json，由同一个恢复工具按最新状态读取。服务器上的环境缓存、下载断点及含会话 Cookie 的 HTTP 响应头保留在本地。论文再分发与第三方许可的审查状态见[第三方记录](../THIRD_PARTY.yml)。
