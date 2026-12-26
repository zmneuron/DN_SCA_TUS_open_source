# 独立行为审查包

[主要三组](README_zh.md)与[首轮含健康激活的对照](REPORT_zh.md)分别保留。首轮 H_TUS 不能解释为 D_TUS。两份报告中的原生均指 d587e3c9 的工程实现。

original.zip 的 SHA256 为 3ac80b06aca0a029585360dc5b7a957cb21b926edf9d85712f1e769c69053d94。内含未改字节的 920 个文件，含 SHA256SUMS 本身。外层 SHA256SUMS 是包内同名文件的副本，核查相对路径时从全新目录中解压后在包内运行 sha256sum -c SHA256SUMS 与 sha256sum -c SHA256SUMS_initial。外层还提供少量同名副本以便查阅。合成表单、预期失败、重复验证结果与源代码保持分开，运行脚本时按报告另用空目录。
