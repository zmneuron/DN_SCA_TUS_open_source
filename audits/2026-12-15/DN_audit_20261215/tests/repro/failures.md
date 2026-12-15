# 首轮执行记录
- 03:59:19 UTC 环境探测显示 python 命令不存在。独立脚本采用 /usr/bin/python3 和 -B，不导入原仓库。
- 04:00:20 UTC 手工探测时误把常规钟图目录后缀当成细化钟后缀，返回 No such file or directory。改从每个 run.json 的 graph 取实际路径并比较图内容哈希。
- 04:07:42 UTC 额外打印批次父记录时访问 parents[0] 触发 IndexError: list index out of range。原版批次用 environment.parent_run_sha256 登记上一版。history_02.log 及 parents.csv 保留更正后的核对。上述探测均未丢弃样本。
- 预登记的项目筛查、全程跨钟及肘肌双向预测失败均保留。独立端点、原始流、图表、视频、散列测试的首轮输出见 *_01.log。媒体像素配准检验测量近邻命中率，不提供像素排他性或来源真实性的数学证明。
