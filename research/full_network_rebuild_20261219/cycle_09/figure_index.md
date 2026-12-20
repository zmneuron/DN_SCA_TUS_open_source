# 五幅工程图的读法与复现

2026-12-20 04:30 UTC。合成计算与旧归档复核。动物数为 0。单张图目录同时保留 PDF、SVG、PNG、TIFF、预览、派生表、输入摘要、版本和对齐结果。PDF 内有嵌入字体，SVG 保留文本，图源及字库许可见 [字体来源](fonts_01/source.json) 和 [OFL](fonts_01/OFL.txt)。

| 采用的图 | 核读位置与结论边界 | 最小字号 | 汉字框中有字迹 |
|---|---|---:|---:|
| [外部行为](figures_03/beam/beam.pdf) | a 分母改变，b 六个代码保留缺测及遮挡界，c 原始矛盾时刻，d 双时钟的相同判定。不可估没有填零 | 6.0 pt | 290/290 |
| [到达前输入](figures_03/clock/clock.pdf) | a 在首次允许到达前已有速率代理电导，b 各步长对细网格的算术差。MP 相对差无定义 | 6.4 pt | 168/168 |
| [运动池](figures_03/motor/motor.pdf) | a 结构可达，b 强制固定指令下的配对差。重合的零差异仍保留，左前肢与双后足不可混用 | 6.4 pt | 220/220 |
| [积分与交换](figures_04/integration/integration.pdf) | a 越界处 Euler 留空，b 全程与分析窗分列，c 固定 28 个 VL 单元的差值有变号，d–f 依计算种子保留原始步数。Lat_E_L 共同 CV 分母为零 | 5.8 pt | 222/222 |
| [电流与事件](figures_04/detection/detection.pdf) | a 同波形下可见计数与一条假说重合，b 全部 60 个组合，c 无事件漂移，d 双假刺激。两条假说的总电流不能互相区分 | 6.0 pt | 253/253 |

[判据](figure_protocol.md)冻结在重新出图前。以上各页实际重开核看，边界、图例、未估计点和坐标可读。17 项面板对齐比较均达到 1.5 pt 容差。5 份碰撞检测均无失败或警告。各自的受控填色包括柱条、阴影和图例。见 [前三图](figure_qa_03/) 和 [后两图](figure_qa_04/)。[前三页字形重绘](glyphs_02/receipt.json) 和 [后两页字形重绘](glyphs_03/receipt.json) 检查灰度图内有无字迹，不能单独证明字形正确。新图为既有结果的事后展示。未改动任何历史的模拟和图。

## 已保留的失败版本

- 首次静态检查有 2 个问题。figures_01 的图例与网格有 6 处冲突，figures_02 的文字检查合格但重开时汉字缺笔。保留原图与 [重绘证据](glyphs_02/)。
- 第七轮最新两份旧 PDF 分别有 191/224 与 233/250 个汉字框没有足够字迹。早期图不用于读数。初次统计重名导致输出保护中断，保留 glyphs_01。修复后对源数据唯一键和对数轴正值分别检查，见 logs/repair_source_01.txt 及 logs/repair_source_02.txt。
- 旧图中全程与分析窗实际选中相同的四条记录。新脚本以积分器、步长、种子和交换状态显式校验唯一性，禁止隐式覆盖。

## 重新出图

在独立工作树根运行。使用 Python 3.10、NumPy 1.26.4、Matplotlib 3.8.4、PyMuPDF 1.28.2 和 nature-figure 的 scripts 目录。面板检查器字节摘要在每张图的 receipt.json。已准备好离线字体，无须重复下载。使用新的未占用路径。PDF 重绘程序要求路径位于本研究目录内。

```bash
set -eu
S=/root/.codex/skills/nature-figure
export PYTHONPATH=".:src:$S/scripts"
G=research/full_network_rebuild_20261219/cycle_09
target=$(mktemp -d "$G"/review_XXXXXXXX)
for name in beam clock motor integration detection; do
    script=plot_network_boundaries.py
    case "$name" in integration|detection) script=plot_network_archive_repairs.py;; esac
    python "scripts/research/$script" --figure "$name" --output "$target/$name"
    python "$S/scripts/audit_pdf_text.py" "$target/$name/$name.pdf" --min-pt 5 --json > "$target/$name-text.json"
    python "$S/scripts/audit_figure_collisions.py" "$target/$name/$name.pdf" --json-out "$target/$name-collision.json"
    python scripts/research/check_network_pdf.py --output "$target/$name-glyphs" --current "$target/$name/$name.pdf"
done
```
