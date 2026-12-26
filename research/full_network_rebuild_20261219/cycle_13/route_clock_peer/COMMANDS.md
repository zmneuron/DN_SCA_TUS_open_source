# 复核记录

工作目录固定为 `/root/work/DN_SCA_TUS_full_network_rebuild`。仅用固定 Git 对象，不导入项目包。独立判据在源码检查前记录，见 criteria.md 及初始摘要。首次记录、检查和复算的可执行命令如下。

```bash
cd /root/work/DN_SCA_TUS_full_network_rebuild
D=/tmp/dn_clock_routes13_F1zAWHXj
R=3d945b3928fa2b995f8cb4d877cf72c10fa6e84f
git rev-parse --verify '3d945b39^{commit}'
git show "$R:scripts/research/audit_network_route_grid.py"
git show "$R:scripts/research/audit_network_route_history.py"
for f in tus.py route_controls.py runner.py motor.py backend/neural.py backend/neural_kernel.c backend/neural_parameters.json; do
    git show "$R:src/dn_sca_tus/full_network/$f" | nl -ba
done
bash "$D/run.sh"
(cd "$D" && sha256sum --check SHA256SUMS)
```

run.sh 在指定仓库运行 /root/.cache/dn-sca-tus-arm64/bin/python -B，数学库单线程，关闭 Git 可选写锁和替换对象。recompute.py 中的 git cat-file blob 命令按 source_manifest.json 所列路径与固定提交读取 51 个对象。归档入口命令仅作为历史来源保留，不执行。只解压 call_* 数组，两份旧压缩包只检查成员名。所有归档文件均核对来源索引或历史配置摘要。call_columns_sha256 为五列按 serial、gid、tick、port、peak 顺序、以小端原始字节拼接的摘要。

grid.csv 包含全部 18 个设置。旧 sham 的原生核验字段留空。coarsening.csv 以原始到达时刻按粗格右端合并，window_inputs.csv 仅筛选外加事件。alpha_witness.csv 记录解析卷积及固定排程的中点、末点对照。后两列采样偏差以孤立脉冲无限尾解析面积为分母，右端比为 x²r/(1−r)²，中点比为 x²√r(1+r)/(2(1−r)²)，其中 x=h/τ、r=exp(−x)。数值只作采样示例。checks.json 记录哈希匹配、历史缺项及负对照。
