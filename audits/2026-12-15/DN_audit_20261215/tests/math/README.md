# 数学审查的离线复核

核验预登记和输入后，可在本目录重放离线读数。命令需指定不存在的输出目录，保留第一次结果。

```bash
sha256sum -c prereg.sha256
(cd inputs && sha256sum --quiet -c ../inputs.sha256)
python3 -B audit.py independent_repeat
cmp pass1/endpoints.csv independent_repeat/endpoints.csv
cmp pass1/clock.csv independent_repeat/clock.csv
```

使用 Python 3.9.9 和 NumPy 1.21.4。脚本只读取隔离输入，未导入工程或启动模型。原始副本已由 isolate.sh 生成，源根与相对路径均在该脚本。首次运行见 pass1.log。prereg.sha256 与 prereg_utc.txt 为本机记录，未使用外部时间戳签名。原始汇总已知，新检验只回答按既有数据可复算到什么程度。

endpoints.csv 每行一个分支。first_span_ms 从首个合格样本到同杆连续支撑最后一个采样点计时，窗内既有阈值为 2 mN。mean_first_2ms_mN 是首段开始至确认的采样算术均值。8 ms 重读仅更换确认历时，原先 8 ms 卸载、分派、轨迹、在线神经活动全部保留。old_metric_mm 指与分支配对的原生 49 s 任务落点字段，原注册器已经在转轮世界坐标下计算。clock.csv 中差值为细减常规，时间原点为任务分派。
