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
 ('06_confirmation.png','新计算种子与新扰动的落点','4 个新种子，每个点一条独立前向试次。完整时序模型既接受已知 ±2 mm，也接受新 ±3 mm。左侧标尺含踏回或跨杆，右侧仅显示足相对所触横档的位置。',confirmation),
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
    from .precision_report import write_report
    render_reader(write_report(rows, ROOT, out, docs, FIGURES), docs)
    figures=[dict(id='F'+f[:2],title=t,file=f) for f,t,_,_ in FIGURES]
    if args.dest:
        dump(out/'analysis.json',dict(runs=[r['run_id'] for r in rows],figures=figures,summary_sha256=file_sha(table/'summary.csv')))
    else:
        from .conformance import finish_manifest
        finish_manifest(ROOT,out,rows,figures,docs)
    print(f"Recomputed {len(rows)} trials and {len(figures)} figures. Output: {out}",flush=True)

if __name__=='__main__':main()
