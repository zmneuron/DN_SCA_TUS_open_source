"""Prospectively specified grid checks, comparable support observations and reader."""
import csv
import json
import os
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from .metrics import load_json
from .plots import pick
from .style import save

LIMBS=('左前','右前','左后','右后')

def table(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def sample_segments(t,contact,rod):
    for limb in range(4):
        identity=np.where(contact[:,limb],rod[:,limb],np.iinfo(np.int32).min)
        changes=np.r_[0,np.flatnonzero(np.diff(identity))+1,len(t)]
        for a,b in zip(changes[:-1],changes[1:]):
            if contact[a,limb]:
                yield limb,int(rod[a,limb]),float(t[a]),float(t[b-1]+t[1]-t[0])

def stable_bouts(segments,dt):
    groups=[[] for _ in LIMBS]
    for limb,rod,a,b in sorted(segments,key=lambda v:v[2]):
        # Confirmation needs a pair of observations at least 2 ms apart.
        if b-a-dt<2:continue
        stack=groups[limb]
        if stack and stack[-1][0]==rod and a-stack[-1][2]<8:
            stack[-1][2]=b
        else:stack.append([rod,a,b])
    return [[b-a for _,a,b in group if a>11000 and b<15000] for group in groups]

def support_report(rows,root):
    reports=[]; archive=np.load(root/'data/v1_support_observations.npz')
    for row in rows:
        if (row['grid'],row['mode'],row['control'],row['amp'])!=('base','MP','live',0):continue
        seed=row['seed']; p=row['directory']
        e=load_json(p/'raw/events.json')
        with np.load(p/'raw/signals.npz') as z:
            mask=(z['t_ms']>=11000)&(z['t_ms']<15000)
            clips=[('v2_2ms',sample_segments(z['t_ms'][mask],z['contact'][mask],z['rung_id'][mask]),2.),
                   ('v2_native',e['load_segments'],e['exchange_ms'])]
            if f'{seed}_t_ms' in archive:
                clips.append(('v1_2ms',sample_segments(*(archive[f'{seed}_{key}'] for key in ('t_ms','contact','rung_id'))),2.))
            for version,segs,dt in clips:
                for limb,spans in zip(LIMBS,stable_bouts(segs,dt)):
                    reports.append(dict(version=version,seed=seed,limb=limb,n_bouts=len(spans),median_ms=float(np.median(spans)) if spans else None))
    archive.close()
    return reports

def grid_report(rows):
    result=[]
    for seed,arm in [(101,2),(901,3)]:
        for amp in (-arm,0,arm):
            group=[r for r in rows if (r['seed'],r['amp'],r['control'],r['mode'])==(seed,amp,'live','MP')]
            if len(group)!=6:raise ValueError('Incomplete grid cohort')
            for scope,selected in [('all_six',group),('five_precise',[r for r in group if r['grid']!='legacy'])]:
                n=len(selected);supported=sum(r['loaded'] for r in selected)
                triggers=set(r['target_rung'] for r in selected)
                hits=set(r['hit_rung'] for r in selected)
                same=len(triggers)==len(hits)==1 and None not in triggers
                spread=lambda v:float(np.ptp(v)) if v else None
                complete=supported==n
                error=spread([r['error_mm'] for r in selected]) if complete else None
                delay=spread([r['td1_ms']-r['td0_ms'] for r in selected]) if complete else None
                result.append(dict(seed=seed,command_mm=amp,scope=scope,n_grids=n,n_supported=supported,rod_and_status_agree=same,
                    spread_error_mm=error,spread_time_ms=delay,passed=bool(complete and same and error<=1 and delay<=10)))
    return result

def precision_plot(support,grids,dest):
    fig,axs=plt.subplots(1,3,figsize=(12,4.2),layout='constrained')
    for j,(ver,label,color) in enumerate([('v1_2ms','1.0 版','#827e78'),('v2_2ms','精确版','#187b76')]):
        for k,limb in enumerate(LIMBS):
            v=[r['median_ms'] for r in support if r['version']==ver and r['limb']==limb and r['seed']<900]
            axs[0].scatter(k+(j-.5)*.23+np.linspace(-.035,.035,len(v)),v,color=color,s=26,label=label if k==0 else None)
    axs[0].set(xticks=range(4),xticklabels=LIMBS,ylabel='同杆有载段中位数（ms）',title='三个相同开发种子，2 ms 观察');axs[0].legend()
    for ax,key,bound,label in zip(axs[1:],('spread_error_mm','spread_time_ms'),(1,10),('落点极差（mm）','承重时刻极差（ms）')):
        cases=[r for r in grids if r['scope']=='all_six']
        for i,r in enumerate(cases):
            if r[key] is not None:
                ax.scatter(i,r[key],color='#187b76' if r[key]<=bound else '#bd623f',s=40)
            else:ax.text(i,.08,'缺失',ha='center',fontsize=8,transform=ax.get_xaxis_transform())
        ax.axhline(bound,c='#857660',ls='--',label=f'预设上限 {bound}');ax.legend(fontsize=8)
        ax.set(xticks=range(6),xticklabels=[str(r['seed'])+'\n'+format(r['command_mm'],'+d') for r in cases],xlabel='计算种子／位移（mm）',ylabel=label,title='六种时钟，含旧网格')
    save(fig,dest)

def write_report(rows,root,out,docs,figures):
    support=support_report(rows,root);grids=grid_report(rows)
    table(out/'tables/same_rung_support.csv',support);table(out/'tables/grid_acceptance.csv',grids)
    precision_plot(support,grids,out/'figures/10_precision.png')
    r=pick(rows);main=[x for x in rows if x['grid']=='base' and x['control']=='live']
    new=[x for x in main if x['seed']>=900]; gc=[g for g in grids if g['scope']=='all_six']
    def rng(k,ls):return f'{min(x[k] for x in ls):.2f}–{max(x[k] for x in ls):.2f}'
    def amount(ver):return rng('median_ms',[x for x in support if x['version']==ver and x['seed']<900])
    def fnum(x):return '窗内无承重' if x is None else f'{x:+.3f} mm'
    lines=['# 健康小鼠精确落足闭环模型 · 精确构建结果',
    f'本次评估 {len(rows)} 个 60 s 试次。模型从运动单位放电生成肌力、关节运动和足杆接触，以同杆持续受力确认左前足触地，再把当时的感觉传回网络。外部输入只有运动驱动、带载轮面速度和一次位置偏移。主要行为终点是下次左前足承重时相对预先指定横档的有符号误差。',
    f'在相同三个开发种子、同一 2 ms 采样与同杆阈值下，四足有载段中位数范围从 {amount("v1_2ms")} ms 变为 {amount("v2_2ms")} ms。正式精度检查中，6 组种子×位移有 {sum(g["passed"] for g in gc)}/6 同时满足杆号一致、误差极差 ≤1 mm、相对触地时刻极差 ≤10 ms。完整健康生理基线仍需要同一任务的小鼠同步观测。',
    '## 第一版回答的四个问题',
    '动作选清醒头固定小鼠在横档轮上的下一次左前足承重。研究对象设为 8–16 周龄、已训练小鼠。试次含安静、起步、稳速、一次可控位移、减速及静息。目标杆在扰动发出时锁定为当次杆号加二；正误差朝鼻端。稳速名义值 74.9 mm/s。',
    '机制比较固定同一身体和扰动，保留浦肯野抑制、苔藓纤维共同输入、外侧核逐源传递、运动丘脑及皮层重新发放、并行脑干与脊髓支路、同一运动单位驱动的力和肌电、受力和肌梭回传。比较相同终末源计数下的迟发响应及下一落点，是本模型相对仅拟合轨迹增加的预测。',
    '一套优先数据应在同一只健康鼠、同一步同步采集投向运动丘脑的左外侧核单元、右侧受区 VL、左前肢屈伸肌 EMG、横档力与侧底视高速视频，记录实际轮相及共用 TTL。皮层中介另需右 CFA 下行群。预先保留不同动物及新扰动方向／幅度，按鼠分析。公开录像目前只约束足端运动观察层。',
    '进入 SCA 的条件为健康数据能同时约束带载运动、放电状态及跨区迟发响应，冻结参数后通过预先留出的新鼠、新扰动和与目标效应匹配的收敛检验。应根据动物重测误差设生理容差，保留失足和未承重的分母。当前尚不能从模拟结果认定疾病基线。']
    def image(name,title,caption):
        lines.extend([f'![{title}]({os.path.relpath(out/"figures"/name,docs)})',caption])
    def add(i):
        name,title,caption,_=figures[i];image(name,title,caption)
    lines+=['## 1　结构和参数来源'];add(0)
    lines+=['19 条核内化学投射保留逐边源图，新增下游通路按细胞群、侧别、靶群掩码和固定入度建图。18 群共 1,454 个单元和 51,948 条边。左外侧核兴奋群中有 64 个候选投射源，对侧 VL 有 64 个单元。头架承担剩余体重。训练节律和左右协调部分由脊髓等效节律发生器给定；四足不读入动物轨迹，扰动实时传给轮面。详细公式、实际参数和数据进入条件见同目录 neural.md、body.md、behavior_data.md 及 research/parameter_mapping.csv。',
    '## 2　接触时长与时间分辨率'];add(1);add(2);image('10_precision.png','同杆承重与网格精度','左图为同种子同观察器的版本比较。中、右两图取每种子×命令在全部六网格内的极差。跨格触发和命中杆身份亦纳入最终判据。')
    for g in gc:
        lines.append(f'种子 {g["seed"]}，{g["command_mm"]:+} mm，{g["n_supported"]}/6 个网格承重；杆号及事件类别{"一致" if g["rod_and_status_agree"] else "有变化"}。落点极差 {fnum(g["spread_error_mm"])}，时刻极差 '+('未定义' if g['spread_time_ms'] is None else f'{g["spread_time_ms"]:.2f} ms')+'，'+('通过。' if g['passed'] else '未通过。'))
    lines+=['## 3　扰动以后，哪些信号先到'];add(3);add(4)
    lines += [f'种子 101，+2 mm 试次于 {r["td0_ms"]:.2f} ms 确认承重，轮面相对零命令在 {r["physical_onset_ms"]:.2f} ms 后达到 0.05 mm 分辨阈值。100 ms 时实际差为 {r["delivered_100ms"]:.3f} mm，后一次承重误差 {fnum(r["error_mm"])}。第一处电极包络差异记录是工程幅值阈上首次持续三样本分离。动作端点、表面滑动与载荷应分别看待。',
    '从皮肤传入已有尖峰起计，当前主路最快软件延迟之和为 21.5 ms，短脊髓支路为 6 ms，两者都还需感觉编码、神经元积分和交换等待。若实测 EMG 起时的上界早于主路下界，优先用短路与机械支撑解释该段。在较晚肌电变化前寻找 Lat 与 VL 的条件性响应，并用共同感觉输入回放和投射专一对照检验中介。']
    lines+=['## 4　同一身体和扰动下的竞争解释'];add(5);add(6);add(7);add(8);add(9)
    lines+=[f'正式基准时钟 {len(main)} 条活体外仿真主比较中，{sum(x["loaded"] for x in main)} 条在 1 s 内再承重，{sum(bool(x["on_target"]) for x in main)} 条命中目标杆。新计算种子的 {len(new)} 条主比较有 {sum(x["loaded"] for x in new)} 条再承重，{sum(bool(x["on_target"]) for x in new)} 条命中目标。每次试次只分派一次，误差只在实际承重时定义。',
    '开发种子 101 在 +2 mm 下，相对同种子完整零位移的下次落点变化，完整通路为 '+fnum(r['delta_error_mm'])+'，切感觉为 '+fnum(pick(rows,control='sensory_off')['delta_error_mm'])+'，固定零位移运动输出驱动受扰身体为 '+fnum(pick(rows,control='motor_replay')['delta_error_mm'])+'。后者给出同一机械输入可解释的成分，切感觉同时改动多条反馈支路。',
    'M0 在分派时冻结基础传入，MR 在相同终末调入因果慢率，MP 保留逐源尖峰。另用逐源相同计数的脉冲包在同一身体上整体晚移 12 ms，或保持各 20 ms 箱内逐源计数而重排时序。整体晚移未必跨越步态相；重排还可改变瞬时群体速率。两种操作应分别解释。若较简单的模型在留出鼠上已能解释迟发 EMG、VL 响应及误差，更复杂的时序机制只能作为通路读出能力。']
    replay=load_json(root/'results/timing_replay.json')['cases']
    for seed in (101,102,103):
        arms={k:next(r for r in replay if r['seed']==seed and r['condition']==k) for k in ('identity','packet','common_delay','disperse')}
        cases=[arms[k] for k in ('packet','common_delay','disperse')]
        lines.append(f'种子 {seed}，原样回放错配 {arms["identity"]["native_mismatched_motor_blocks"]} 个运动块。三种等计数包均有 {cases[0]["source_count"]} 个源脉冲，按原包、晚移、重排顺序，150 ms VL 尖峰数分别为 '+ '、'.join(str(sum(c['vl_5ms_counts'])) for c in cases)+'；下次落点误差为 '+'、'.join(fnum(c['error_mm']) for c in cases)+'。')
    lines+=['## 5　与实测对照及下一阶段',
    '同一实验的原始录像及编码器覆盖开发记录鼠和预留记录鼠各一只，训练阶段、轮速和受力定义均须逐项核准。训练会话 10 的论文图示值参与过开发。精确版另从逐帧记录提取同一足的运动学量。健康新扰动实验仍待取得匹配的投射、EMG、杆力及落点。',
    'SCA 阶段须预选亚型、基因型及病程，保留健康参数和冻结接口，从有该亚型证据的 PC 时序、PC→核释放及核细胞状态分别引入病理，并前向预测同组指标。齿状核超声阶段可在有病理表型支持后对已标记的核细胞局部膜状态或输入端加入候选机械作用，以同任务、同侧别和同一评价窗做前后对照。']
    return lines
