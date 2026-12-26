# 五幅网络结果图与复算入口

2026-12-20 UTC。合成工程检查，动物数为 0。下表列出已核查的版本。每个目录另有可印刷的 600 dpi PNG、TIFF、300 dpi 预览和原始来源摘要。所有档案都是已见结果的回顾性展示。[绘图约定](plot_protocol.md)与[坐标核查](vector_protocol.md)均先于相应执行。

| 对象 | 图件 | 分母与读法 | 派生记录 |
|---|---|---|---|
| 四条件与通路 | [PDF](figures_02/entry/entry.pdf) · [SVG](figures_02/entry/entry.svg) | 同刺激下 H 与中性 D 的 6 对完整栅格完全相同。20 ms 记录的 50 条通路中 23 条有正到达，短长档案的输入和版本也有差异 | [12 档](figures_02/entry/conditions.csv) · [25 个窗](figures_02/entry/address_use.csv) |
| MF 中继 | [PDF](figures_02/relay/relay.pdf) · [SVG](figures_02/relay/relay.svg) | E 只开放颗粒至 PC 出口，I 只开放篮和星至 PC 出口。主窗 PC 数量差的方向在 8 档中相同，外侧核 I 在末两档反号 | [32 项](figures_02/relay/relays.csv) |
| 四态共同分母 | [PDF](figures_01/support/support.pdf) · [SVG](figures_01/support/support.svg) | 仅为假刺激参数交换。ISI CV 交互在 196 个单元中为负，缩至 149 和 64 个后为正。CV2 的方向未出现该翻转 | [单元名单](figures_01/support/support.csv) · [60 项](figures_01/support/interactions.csv) |
| IO 来源 | [PDF](figures_02/io/io.pdf) · [SVG](figures_02/io/io.svg) | 给定 112 个源的所有尖峰及其余快兴奋输入，依次有 22、148、315 个 PC 可唯一定位。24 个长档均在 230 ms 前排除首对互换 | [360 个靶](figures_02/io/candidates.csv) · [分类](figures_02/io/classes.csv) · [时刻](figures_02/io/first.csv) |
| 四条合成路线 | [PDF](figures_02/routes/routes.pdf) · [SVG](figures_02/routes/routes.svg) | 在门控窗与停止后各取 30 对。60 次外侧核对照有 20 次可估名单改变，其中 2 次 ISI CV 反号。仅换载频在旧模型不改变事件 | [三群配对](figures_02/routes/route_pairs.csv) · [等效反例](figures_02/routes/equivalent.csv) · [面积](figures_02/routes/exposure.csv) |

## 图形复核

[成品核查记录](vector_01/receipt.json)直接读取 SVG 刻度与坐标，重新核对 20 个面板的 269 个标记及数据柱。最大偏差低于 0.000001 pt，错行、横移、缺失、改色、错柱、篡改计数六种反例均被拒绝。PNG 和 TIFF 的 RGB 像素逐点一致。坐标检查不检验膜电位或真实测量。脚本按 Git 逐一核对各自生成版本，包括早期版本和本轮来源。

- [首次表格验算](logs/plot_data_01.txt)误把浮点列按字符串比较。仅 delta_cv 有 49 处差异，最大绝对误差 5.56×10⁻¹⁷ 以内。修复使用原始数值判据，缺失和离散值严格相等。[逐事件复验](logs/plot_roster_01.txt)重算 180 个共同 GID 摘要。IO 有 48 项共同 CV 为空。
- 五幅 PDF 均逐图重开核看。首版 routes 有一个文字框与零线相交而被拒。[首轮](logs/figure_qa_01.txt)保留。调整字位、过近的点和图例后，[第二轮](logs/figure_qa_02.txt)四张重画图和第一轮 support 的字号、对齐及碰撞均合格。[首轮重绘](glyphs_01/receipt.json)、[修订重绘](glyphs_02/receipt.json)记录逐字墨迹。该检查只能核对字迹存在。标题、图例、边界和分母已人工复看。
- 四张重画图与前版表格字节一致。封存的原始字体许可和 Matplotlib 导出的路径指令按生成时的字节保存，含行尾空格。

## 独立复现

从本工作树根运行。使用 Python 3.10.12、NumPy 1.26.4、Matplotlib 3.8.4、Pillow 12.3.0、PyMuPDF 1.28.2 及 nature-figure 的 scripts。使用附带的[静态字库](fonts_01/source.json)及 [OFL](fonts_01/OFL.txt)，不重新下载。命令使用独立目录，核查器读取其固定的采用稿。精确复现 support 使用 f4c738f5 版绘图程序，另四张使用 d594782e。二者对 support 的绘制逻辑相同。

```bash
set -eu
U=research/full_network_rebuild_20261219/cycle_13
S=/root/.codex/skills/nature-figure
export PYTHONPATH=".:src:$S/scripts"
export PYTHONDONTWRITEBYTECODE=1
base=$(mktemp -d "$U"/reproduce_XXXXXXXX)
python scripts/research/check_network_evidence_figures.py --output "$base/check"
for name in entry relay support io routes; do
  python scripts/research/plot_network_evidence.py --figure "$name" --output "$base/$name"
  pdf="$base/$name/$name.pdf"
  python "$S/scripts/audit_pdf_text.py" "$pdf" --min-pt 5 --json > "$base/$name-text.json"
  python "$S/scripts/audit_figure_collisions.py" "$pdf" --strict --json-out "$base/$name-collision.json"
  python scripts/research/check_network_pdf.py --output "$base/$name-glyphs" --current "$pdf"
done
```

当前主机绘图子进程将 Python 环境已有的 lib 目录置于 LD_LIBRARY_PATH 最前，另在 PYTHONPATH 加入存在 PyMuPDF 的目录。未写入系统配置。

## 后续补图 · 固定绝对事件时钟

2026-12-26 UTC。原五图保留，仅增加 [新图 PDF](fixed_clock_figure_02/clock.pdf) · [可编辑 SVG](fixed_clock_figure_02/clock.svg) · [600 dpi PNG](fixed_clock_figure_02/clock.png) · [TIFF](fixed_clock_figure_02/clock.tiff) · [96 个坐标及原值](fixed_clock_figure_02/points.csv)。逐行看同一求解器、同一步长下相对假刺激的差。圆形和三角形按每个积分步投递，方形和菱形按 100 μs 统一投递。全窗 180 ms，尾窗 59.5 ms，接触到达和尖峰的端点约定不同。横轴零线表示相同读数。图 c、d 的纵向数字为 GID 数，横轴的变异系数差乘以 1000。所有臂为同一合成种子。

- 图 a、b 的直接输入只有欧拉 100 μs 和指数中点 25 μs 满足三项方向。图 c 的 MF 输入各自按可估单元平均后，所有格的尾窗都在零线左侧。缩到图 d 的 43 个共同地址后，欧拉 25 μs 和指数中点 50 μs 在右侧。名单双方和两窗均须至少 3 峰，不能用 43 个共同地址代表全群。图中两套时钟的粗步列共享同一条记录。
- 与 [手算及独立实现](fixed_clock_peer/REPORT_zh.md) 和 [逐行复算](fixed_clock_compare_01/receipt.json) 相符。[逐事件对照](fixed_clock_check_01/event_changes.csv)可见欧拉 25 μs 的 MF 全窗总数差为零，两边各有 4802 个独有时刻与地址组合。图中汇总点重合不能证明相同尖峰列。
- [初稿未通过](logs/fixed_clock_vector_01.txt)。[定位](logs/fixed_clock_clip_01.txt)确认投射面板的 114、124、147 各有两点超出边界，三角形和菱形的纵向包围盒也有重合。修订只改坐标上限、点大小、间隔并增加自动边界保护。[终稿复核](fixed_clock_vector_02/receipt.json)逐点最大误差小于 0.000001 pt。两稿 points.csv 逐字节相同。8 种篡改均被拒绝。

沿用上方绘图环境，复用 [新图字库](fixed_clock_fonts_01/source.json)。绘制版本 d6e47670。复算脚本从固定清单读取已经验收的结果，输出到空目录。

```bash
base=$(mktemp -d "$U"/clock_reproduce_XXXXXXXX)
python scripts/research/plot_network_fixed_clock.py --output "$base/figure" --font-pin 7065aa1a9721a7beae615225ad30539d959cf9c3045bea33ac20d037383bd929
python scripts/research/check_network_fixed_clock_figure.py --version 02 --figure-pin 9f02535f06b0eda8728b9790d78a0c3219127e7844270204d5d8f16fd277eabe --ink-pin 816b56011e7b33823a3c6319cd77db4002b9d227a4ce72a70612fbe70344b9a7 --output "$base/vector"
python -u scripts/research/compare_network_fixed_clock.py --output "$base/peer"
```
