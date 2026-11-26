# 服务器到 GitHub 的自动同步

服务器项目根目录为 /root/work/DN_SCA_TUS_open_source。两项 systemd 定时任务独立运行，方向为服务器到私密仓库 [zmneuron/DN_SCA_TUS_open_source](https://github.com/zmneuron/DN_SCA_TUS_open_source)。普通文件写入稳定 10 秒后进入下一轮检查，实际到达时间还取决于上传耗时和网络。

| 对象 | 周期 | GitHub 中的位置 |
| --- | --- | --- |
| 代码、配置、文档、Git 内的小型研究数据 | 每 15 秒 | main 分支，连同源码 SHA256SUMS 自动提交 |
| 既有附件文件、归档目录中的新增结果，以及超过 90 MiB 的普通项目文件 | 每 30 秒 | 增量私密附件；校验远端 SHA-256 后，文件索引随下一次代码同步提交 |

首次快照的相对路径与哈希位于 [原始清单](../data/archive-files.tsv)，后续变更记录在 [增量索引](../data/server-updates.json)。归档目录由根目录 .gitignore 的 archive-begin 与 archive-end 区段定义。内容相同的文件复用已有记录。增量文件的删除会记入当前索引，历史快照仍可追溯。后台状态缓存只记录本地文件状态，用于避免每轮重读全部仿真数据。

网络恢复后定时器会继续检查。推送前会核对远端地址与仓库私密状态。程序只处理 main 分支；合并中的工作区等待 Git 操作结束。人工暂存的文件保留在暂存区，其他已保存文件可独立同步。远端分支出现冲突时，Git 的普通快进推送会拒绝覆盖，原因记在 journal。大数据上传独立运行，代码推送可以继续。

## 查看服务

```bash
systemctl list-timers 'dnsca-github-sync*'
systemctl is-enabled dnsca-github-sync-code.timer dnsca-github-sync-data.timer
journalctl -u dnsca-github-sync@code.service -u dnsca-github-sync@data.service -n 40
git rev-parse HEAD
git ls-remote origin refs/heads/main
```

## 在相同布局的服务器安装或更新服务

GitHub CLI 使用有权写入该私密仓库的账户，Git 使用相应的 HTTPS 凭据助手。服务从系统安装目录运行，重启后由定时器重新启动。服务器网络如需代理，可在 /etc/sysconfig/dnsca-github-sync 配置服务环境。以下命令由服务器管理员在项目根目录执行。

```bash
install -D -m 0755 scripts/server_sync.py /usr/local/libexec/dnsca-github-sync.py
install -m 0644 deploy/systemd/dnsca-github-sync* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now dnsca-github-sync-code.timer dnsca-github-sync-data.timer
```

数据下载与复核方式见 [数据恢复说明](../data/README.md)。实现与实际间隔见 [同步程序](../scripts/server_sync.py)、[代码定时器](../deploy/systemd/dnsca-github-sync-code.timer) 和 [数据定时器](../deploy/systemd/dnsca-github-sync-data.timer)。
