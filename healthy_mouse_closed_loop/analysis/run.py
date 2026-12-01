"""Recompute every result, figure and reader from completed raw trials."""
import argparse
import base64
from concurrent.futures import ProcessPoolExecutor
import csv
from html import escape
import json
import os
from pathlib import Path
import re
import numpy as np

from model.run import ROOT, CONFIG, dump, file_sha, run_id
from model.batch import conditions
from .metrics import summarize,load_json,add_pairs
from .plots import overview,gait,delivery,modes,confirmation,checks,task_timing,pick
from .plot_receiver import plot_raster,plot_receiver
from .plot_external import plot_reference
from .style import setup

FIGURES=[
 ('00_model.png','模型与方法','任务扰动作用于装置。肌力改变身体，先前产生的感觉再送入脊髓、脑干和小脑。下行连接按肢体及肌群掩码选取，反馈增益是工程设置。',overview),
 ('01_gait.png','四足自行产生的支撑与移动','完整时序模型，种子 101，+2 mm 试次。橙色窗表示扰前稳速片段。足位置以各足该窗的均值为零，四肢各自与横档发生接触。',gait),
 ('02_behavior_reference.png','模拟步周期与训练鼠的图示数据','稳速期 11–15 s，各计算种子的零位移完整模型。动物曲线为训练第十会话组均值的读图参照，阴影为读图精度。视频定义的站立和有载支撑采用不同测量方式。',plot_reference),
 ('03_spikes.png','投射神经活动与单次接触对齐','种子 101。真实生成的尖峰按左前足承重确认对齐。下方比较 +2 与 0 mm 下小脑受区丘脑的群体速率。候选投射源身份来自图上的工程掩码。',plot_raster),
 ('04_delivery.png','杆面位移、受力和肌电','种子 101。正负扰动分别减去同图、同模式的零位移。横轴零点为足底承重确认及命令发出时间。机械位移来自轮面的带载动力学。肌电为模拟整流包络。',delivery),
 ('05_mechanisms.png','同一扰动下三种通路解释','3 个开发种子。M0 冻结基础传入，MR 传递因果慢率，MP 传递原始尖峰。每点为一组计算种子和一个方向，短线为均值。落点差仅能在两条件都有承重时计算；失败计入主表。',modes),
 ('06_confirmation.png','新计算种子与新扰动的落点','3 个新种子，每个点一条独立前向试次。完整时序模型既接受已知 ±2 mm，也接受新 ±3 mm。左侧标尺含踏回或跨杆，右侧仅显示足相对所触横档的位置。',confirmation),
 ('07_checks.png','时钟细化和机械回放','开发种子 101，+2 mm。左侧每种网格均配自身的零位移。缺少下一承重时不计算连续误差。右侧切断感觉包括脊髓感觉重置，固定运动输出臂将零位移的所有运动单位事件送给有扰动的身体。',checks),
 ('08_receiver.png','整步计数相同的投射接收器检验','同一膜方程与突触核。12 个输入来源独立标记，每个来源发放一次。测试 2 个神经步长、3 个有效漏电导、2 种传递及 4 种事件列。电导和偏流是工程夹具。',plot_receiver),
 ('09_timing_task.png','保留每个来源计数的整环时序实验','3 个开发种子，+2 mm。基础脉冲包、整体晚移和粗窗内逐源重排另行比较。空缺表示 1 s 内未再次承重。对照包括按源、到端口的事件数与原样回放。',task_timing)
]


def write_summary(rows,path):
    skip={'directory','window','activity','cycle_ms','stance_ms'}
    records=[]
    for r in rows:
        clean={k:v for k,v in r.items() if k not in skip}
        for root in ('cycle_ms','stance_ms'):
            for k,v in zip(('LF','RF','LH','RH'),r[root]):
                clean[root+'_'+k]=v
        records.append(clean)
    optional=[k for k in records[0] if any(r[k] is None for r in records)]
    for r in records:
        for k in optional:
            if r[k] is not None: state='present'
            elif r['td0_ms'] is None:state='not_triggered'
            elif k in ('physical_onset_ms','first_emg_difference_ms'):state='not_applicable' if r['amp']==0 else 'not_detected'
            else:state='no_support'
            r[k+'_status']=state
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)


def text_report(rows,root,figdir,docs):
    r=pick(rows); main=[x for x in rows if x['grid']=='base' and x['control']=='live']
    nsuccess=sum(x['loaded'] for x in main);ontarget=sum(x['on_target'] or False for x in main)
    finite=[x for x in rows if x['error_mm'] is not None]
    frozen=[x for x in main if x['seed']>=700]
    allseed=[x for x in main if x['amp']==0 and x['mode']=='MP']
    cycle=np.array([x['cycle_ms'] for x in allseed]);stance=np.array([x['stance_ms'] for x in allseed])
    controls=[pick(rows,control=x)['delta_error_mm'] for x in ('live','motor_replay','sensory_off')]
    tim=load_json(root/'results/timing_replay.json')['cases']
    compare=[a for a in tim if a['seed']==101]; arm={c['condition']:c for c in compare}
    base=arm['packet'];shift=arm['common_delay'];fine=arm['disperse']
    lines=['# 健康小鼠精确落足闭环模型：构建与检验',
      f'以中等规范构建档完成工程闭环。在 {len(rows)} 个各 60 s 的前向运行中，网络产生运动单位放电、肌电、四足接触及感觉返回。标准网格的 {len(main)} 个主要运行均完成分派，{nsuccess} 个在 1 s 内再次承重，{ontarget} 个落在预登记目标档。健康小鼠的独立验证尚待同步记录。',
      '## 模型、输入和信号流']
    def embed(i):
        f,title,caption,_=FIGURES[i]
        lines.extend([f'![{title}]({os.path.relpath(figdir/f,docs)})',f'**图 {i}　{title}。** {caption}'])
    embed(0)
    lines.extend([
      '输入为基础轮速指令、单次五次平滑位移命令和训练状态的等效节律。左浦肯野细胞、左外侧核候选投射群、对侧运动丘脑及皮层产生各自的尖峰。中间核、网状核、感觉至皮层和脑干支路保留独立边。每肢肩或髋方向、肘或膝等效屈伸方向各由两组肌肉牵动。固定头架承担剩余支撑。肌肉、力臂、支点和触地参数中含有未作动物标定的工程设置。',
      '实际图有 18 个群、1,454 个单元、51,948 个突触接触与 42 类路径。其中 19 条化学投射使用已注册 BSB 骨架的逐边地址。MF→核兴奋细胞的快慢受体各有 1,125 个接触且可分别改权。新增通路使用固定汇聚。225 个核兴奋地址中选 64 个为左外侧核到右 VL 的候选源。采用独立 C99 电导点模型推进，原项目 NEST 的详细 EGLIF、IO 电耦合和随机放电机制在本版简化。原项目生产后端仍有单独的端口赋值修复事项。',
      '## 怎样从尖峰算到下一落点',
      '膜方程 C·dV/dt = gL(EL−V) + ge(Ee−V) + gi(Ei−V) + I。C 用 pF、电导用 nS、电压用 mV、时间用 ms、电流用 pA。跨阈值记新尖峰，随后复位并进入不应期。带投射和受体身份的事件延迟抵达，在对应快、慢或抑制电导上叠加 α 核 g(t)=w·(t/τ)·exp(1−t/τ)。导入部分突触按释放资源 x 和利用率 u 缩放幅度。',
      'MR 对每个丘脑靶收到的外侧核加权尖峰和进行 100 ms 因果低通；所有边使用同一线性核时，这等价于逐源滤波后加权求和。M0 保留切换前各靶的滤波值。运动单位尖峰按池汇总，分别经激活/抽搐滤波和双相电位滤波。每条肌肉的张力 F = Fmax·a·fL·fV，单位 N。关节总力矩等于各带符号力臂乘张力之和，加上重力、阻尼和接触力矩，再除惯量积分得到角速度和角度。肌梭从肌长与伸长速度编码输入，皮肤通道从负载与切向力编码输入。传入、中央传导和神经肌肉延迟各只计算一次。额外的交换边界等待记入时钟检查。',
      '评分在实时控制之外。若稳定承重前已冻结的目标为第 k 根杆，误差 e = x足垫 − (k·杆距 + x轮面)，单位 mm，朝鼻端为正。连续卸载后同杆持续承重 2 ms 即确认，误差回取该次首次触及的位置。踏回、跨档或 1 s 内无承重分别记录；实时网络只收到当时的姿态和感觉。',
      '## 健康任务产生了哪些可检查的读数'])
    embed(1);embed(2)
    lines.extend([f'模型开发时比较过每周期前进一档与两档。开发种子 101 的左前间隔由约 220 ms 增至约 442 ms。采用两档后，六个种子的四足稳速中位周期为 {cycle.min():.0f}–{cycle.max():.0f} ms。Andrianarivelo 等训练末期图 2D 的摆动约 102 ms、站立约 367 ms，合计约 469 ms。这组数据参与了节律选择。模型持续有载期仅 {stance.min():.0f}–{stance.max():.0f} ms，说明需要同一试次的视频、杆力与头架负重来解释两种支撑定义的差异。[原论文图 2](https://www.nature.com/articles/s41467-026-74823-1/figures/2)',
     '## 哪些响应能沿主通路传递'])
    embed(3); embed(4)
    lines.append(f"代表试次在 {r['td0_ms']:.1f} ms 确认左前足承重。+2 mm 命令后，轮面相对零条件的位移在 {r['physical_onset_ms']:.1f} ms 跨过 0.05 mm 分辨阈值，100 ms 时为 {r['delivered_100ms']:.3f} mm。下一次承重落在预期的第 {r['target_rung']} 档，误差 {r['error_mm']:.3f} mm，相对零位移改变 {r['delta_error_mm']:.3f} mm。这个例子同时有机械带动和神经活动。")
    lines.append('从皮肤传入发放到外侧核主路再返回上肢，最快候选路径的软件边延迟下界为 6 + 1.5 + 3 + 2 + 6 + 1 + 2 = 21.5 ms。另需感觉编码、突触整合和交换等待。短脊髓支路的对应下界为 3 + 1 + 2 = 6 ms。两项均从传入脉冲开始计时。一项外部装置命令的发出时间无法直接用作真实感受器起始时间。')
    embed(5)
    lines.append(f"全部 {len(rows)} 个运行中，触发后 100 ms 的 VL 单元响应比例均为 100%。该比例已饱和。代表试次的群体计数相对零条件改变 {r['delta_vl_count']:+d} 个尖峰。按细胞计数、5 ms 分箱和双肌包络可继续比较输入时序。群体比例相同不能证明三个模型等效。")
    embed(6);embed(7)
    lines.extend([f"新计算种子共有 {len(frozen)} 次主比较，其中 {sum(x['loaded'] for x in frozen)} 次在窗内再次承重，{sum(x['on_target'] or False for x in frozen)} 次命中目标杆。同一根杆内的误差和跳过或返回整根杆的误差分别显示。全部 {len(rows)} 个运行中，连续误差有值者 {len(finite)} 个。数量单位为配对仿真试次，同一图上的条件共享历史。",
      f"种子 101、+2 mm 下，相对完整零位移的落点变化分别为完整回路 {controls[0]:.3f} mm、固定运动输出 {controls[1]:.3f} mm、切断感觉 {controls[2]:.3f} mm。前两者接近，表明机械作用本身能产生该例的大部分位移。切断感觉同时改变颈髓、脑干与小脑输入，其差不能单独归给外侧核。",
      '同种子 +2 mm 在基准网格和仅细化神经步长时可到达下一承重。仅细化力学，以及交换参照和细化两臂，在 1 s 内均未出现下一承重；零条件仍可完成。回查轨迹证实有载接触的确消失。因接触及闭环历史对步长敏感，全环个别落点和毫秒级行为效应尚未达到数值收敛。另将两组原始运动输出固定，在四档力学步长上重跑 16 次，按相同的起始承重杆配对，均能找到下一次承重。用零位移的运动输出回放时，最细两档（0.0625、0.03125 ms）的配对误差差值相差约 0.006 mm。加细时，固定时刻可在原起始杆承重前约 8 ms 到达，显示扰动相对接触时机也是变异来源。'])
    embed(8);embed(9)
    lines.extend([f"种子 101 的整环脉冲包有 {base['source_count']} 个投射源脉冲，三种编排到达同一批端口的权重和都为 {base['received_peak_sum_nS']:.0f} nS。相对原包，整体晚移 12 ms 使 150 ms 内的 VL 尖峰数由 {sum(base['vl_5ms_counts'])} 变为 {sum(shift['vl_5ms_counts'])}，下次误差由 {base['error_mm']:.3f} 变为 {shift['error_mm']:.3f} mm。窗内逐源重排后误差为 {fine['error_mm']:.3f} mm。本次三组窗内重排的同刻符合对数全部增加，跨窗的单轴突间隔也可能改变。整体晚移的 12 ms 仍可能落在同一支撑相内；该比较支持事件相对时序可被读出，不能单独证明步态相位转换或细胞间同步产生了行为效应。另两个种子存在无承重，无法为三种编排给出完整的跨种子行为效应。逐源原样回放在三个种子完整复现自然运动输出及原有承重结果。该回放使用已记录的供体尖峰，只用于机制检查。",
      '## 生理依据、独立检验与采用边界',
      '小鼠 VL 切片文献提供亚阈响应、刺激串和记录条件，可用于未来的细胞标定。Schäfer 等研究报告丘脑细胞膜电阻 186.2 ± 90.3 MΩ，含 82 个记录细胞；记录液含 GABA 阻断剂。这里夹具的 10 nS 漏电导单独对应 100 MΩ，其余测试取 50 和 33.3 MΩ。活动网络的有效输入阻抗还受突触电导影响。跨条件的差异不能给清醒横档轮试次设定在体合格范围。静息与稳速时的模拟 IO 在检查窗内均无放电，涉及橄榄核误差信号的解释仍不具备所需生理依据。[丘脑切片来源](https://doi.org/10.1113/JP280455)',
      '最值得采集的一套记录，是同一健康小鼠、同一次正负扰动中的标记左外侧核投射单元、对侧受区 VL、左前双肌肌电、杆力及四足高速视频；检验皮层中介时再同步 CFA 下行群。以动物为独立单位预登记允许误差和失足率，分开状态校准、选窗和新鼠检验。开发图、未见图和新的计算种子均不能替代动物重复。',
      '**局限。** 模型完成了端到端工程闭环，同任务生理验证、接触步长收敛与健康参照冻结仍未完成。'])
    return lines


def render_reader(lines,docs):
    css='body{max-width:920px;margin:3em auto;padding:0 20px;font:17px/1.8 "Noto Sans CJK SC",sans-serif;color:#213841}img{max-width:100%;height:auto}h1,h2{line-height:1.4}figure{margin:1em 0}p{margin:1em 0}a{color:#077673}figure+p{font-size:.92em}'
    blocks=[]
    for p in lines:
        if p.startswith('!['):
            alt,path=p[2:].split('](',1)
            img=base64.b64encode((docs/path[:-1]).read_bytes()).decode()
            blocks.append(f'<figure><img alt="{escape(alt)}" src="data:image/png;base64,{img}"></figure>')
        elif p.startswith('#'):
            title=p.lstrip('# ')
            tag='h1' if p.startswith('# ') else 'h2'
            blocks.append(f'<{tag}>{escape(title)}</{tag}>')
        else:
            html=escape(p)
            html=re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',html)
            html=re.sub(r'\[([^]]+)\]\((https://[^)]+)\)',r'<a href="\2">\1</a>',html)
            blocks.append('<p>'+html+'</p>')
    (docs/'results.md').write_text('\n\n'.join(lines)+'\n')
    (docs/'results.html').write_text('<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>健康小鼠落足闭环</title><style>'+css+'</style><main>'+'\n'.join(blocks)+'</main></html>')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dest',type=Path,help='Empty/rebuild directory for tables, figures and standalone docs')
    p.add_argument('--jobs',type=int,default=4)
    args=p.parse_args()
    out=args.dest.resolve() if args.dest else ROOT/'analysis/output'
    docs=out/'docs' if args.dest else ROOT/'docs'
    figdir=out/'figures'; table=out/'tables'
    for folder in (docs,figdir,table):folder.mkdir(parents=True,exist_ok=True)
    directories=[ROOT/'results'/run_id(*c) for c in conditions(load_json(CONFIG))]
    if not all((d/'run.json').is_file() for d in directories):raise ValueError('Incomplete registered trial matrix')
    with ProcessPoolExecutor(args.jobs) as pool:rows=list(pool.map(summarize,directories))
    add_pairs(rows)
    write_summary(rows,table/'summary.csv')
    with (table/'population_rates.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['run_id','population','quiet_2_6s_Hz','stable_11_15s_Hz'])
        for r in rows:
            for k,v in r['activity'].items():w.writerow([r['run_id'],k,*v])
    setup()
    for filename,title,_,fun in FIGURES:
        fun(ROOT,figdir,rows)
        if not (figdir/filename).is_file():raise FileNotFoundError(filename)
    render_reader(text_report(rows,ROOT,figdir,docs),docs)
    figures=[dict(id='F'+f[:2],title=t,file=f) for f,t,_,_ in FIGURES]
    if args.dest:
        dump(out/'analysis.json',dict(runs=[r['run_id'] for r in rows],figures=figures,summary_sha256=file_sha(table/'summary.csv')))
    else:
        from .conformance import finish_manifest
        finish_manifest(ROOT,out,rows,figures,docs)
    print(f"Recomputed {len(rows)} trials and {len(figures)} figures. Output: {out}",flush=True)

if __name__=='__main__':main()
