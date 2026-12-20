"""Replot two archived checks with embedded CJK text, without replaying any trials."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
import numpy as np
import audit_panel_alignment
from audit_panel_alignment import require_matplotlib_panel_alignment

from scripts.research.network_artifacts import fresh, context, save, index, hash_file, RESEARCH
from scripts.research.plot_network_boundaries import (
    G, CN, BOLD, BLUE, RUST, TEAL, INK, MUTED, LINE, checked, table, read, write, text, svg)

D = RESEARCH/"cycle_07"
METHODS = (("euler", BLUE, "o"), ("exponential_midpoint", RUST, "s"))
ORDER = ("DD","UD","DU","UU")
matplotlib.rcParams.update({"font.family":"sans-serif", "font.sans-serif":["DejaVu Sans","Arial"],
                           "font.size":6.4, "svg.fonttype":"none", "pdf.fonttype":42})


def page(n, title, subtitle):
    fig,axes = plt.subplots(2,n,figsize=(183/25.4,152/25.4))
    fig.subplots_adjust(left=.097,right=.97,bottom=.174,top=.806,wspace=.51 if n==3 else .31,hspace=.74)
    text(fig,.044,.946,title,10.1,True,INK)
    text(fig,.044,.892,subtitle,6.9)
    for ax,letter in zip(axes.ravel(),"abcdef"):
        ax.text(-.16,1.11,letter,transform=ax.transAxes,va="center",weight="bold",fontsize=8.4)
        ax.tick_params(labelsize=6.1,length=2)
    return fig,axes.ravel()


def label(ax,title,x,y):
    ax.text(0,1.11,title,transform=ax.transAxes,fontproperties=BOLD,fontsize=7.1,va="center")
    ax.set_ylabel(y,fontproperties=CN,fontsize=6.4,labelpad=3)
    ax.set_xlabel(x,fontproperties=CN,fontsize=6.4,labelpad=3)


def legend_font(size=6.3):
    return FontProperties(fname=CN.get_file(),family="Network Plot SC",size=size)


def dt_axis(ax,n):
    ax.set_xlim(-.22,n-.78)
    ax.set_xticks(range(n),["0.1","0.05","0.025","0.0125"][:n],fontsize=5.8)


def integration(folder):
    src=checked(D/"pressure_check_01","receipt.json")+checked(
        D/"integrators_check_01","terminal.csv","fixed_rosters.csv","receipt.json")
    pressure=read(src[0])
    terminal, rosters=map(table,src[2:4])
    if (len(terminal)!=84 or len(rosters)!=6440 or not pressure["engineering_checks"]
            or not read(src[4])["arithmetic_checks"]):
        raise ValueError("incomplete fixed-roster archive")
    fig, (a,b,c,d,e,f)=page(3,"全网络工程核验  /  积分误差与四态差值",
        "固定连接图   ·   合成压力测试与 PC 输入 × 外侧核偏置交换   ·   无声刺激、无实验动物")
    handles=[Line2D([],[],color=col,marker=mark,ms=3.5,lw=1) for _,col,mark in METHODS]
    fig.legend(handles,["Euler","指数中点"],ncol=2,loc="center right",bbox_to_anchor=(.97,.944),
               prop=legend_font(6.7),handlelength=1.5,columnspacing=1.4)
    label(a,"强抑制下的膜电位误差","积分步长 (ms)","最大绝对误差 (mV)")
    pressure_rows=[]
    for solver,col,mark in METHODS:
        rows=sorted((r for r in pressure["results"] if r["method"]==solver),key=lambda r:-r["dt_ms"])
        if [r["dt_ms"] for r in rows]!=[.1,.05,.025,.0125]:
            raise ValueError("missing pressure step")
        vals=[]
        for r in rows:
            y=None if r["rejected_step"] is not None else r["max_error_DOP853_mV"]
            if y is not None and not 0 < y < np.inf:
                raise ValueError("log display requires finite, strictly positive error")
            vals.append(y)
            pressure_rows.append([solver,r["dt_ms"],r["rejected_step"],y])
        a.plot(range(4),vals,color=col,marker=mark,ms=3.5,lw=1.15)
    a.set_yscale("log")
    a.set_ylim(.0007,9.)
    a.set_yticks([.001,.01,.1,1],["0.001","0.01","0.1","1"])
    a.minorticks_off()
    dt_axis(a,4)
    write(folder/"error.csv",["solver","step_ms","rejected_tick","error_mV"],pressure_rows)
    label(b,"外侧核至丘脑的投射读数","Euler  ·  0.1 ms","到达的峰值电导之和 (nS)")
    tab=[r for r in terminal if r["solver"]=="euler" and r["seed"]=="20261219" and r["dt_ms"]=="0.1"]
    if len(tab)!=4 or set(x["state"] for x in tab)!=set(ORDER):
        raise ValueError("no unique sample per state at the specified seed and step")
    by_state={r["state"]:r for r in tab}
    for off,key,col,title in ((-.19,"full_peak_nS",MUTED,"全程"),(.19,"observation_peak_nS",TEAL,"分析窗")):
        b.bar(np.arange(4)+off,[float(by_state[s][key]) for s in ORDER],width=.33,color=col,label=title)
    b.set_xticks(range(4),ORDER)
    b.set_ylim(0,670)
    b.set_yticks([0,200,400,600])
    b.legend(loc="upper center",ncol=2,prop=legend_font(6),handlelength=.9,columnspacing=1.,handletextpad=.4)
    write(folder/"terminal.csv",list(tab[0]),[list(r.values()) for r in tab])
    plotted=[]
    def series(ax,seed,pop,metric,column):
        ax.axhline(0,color=LINE,lw=.8,ls="--",zorder=0)
        ticks=[.1,.05,.025]+([.0125] if seed==20261219 else [])
        for solver,col,mark in METHODS:
            rows=sorted([r for r in rosters if r["scope"]=="joint" and int(r["seed"])==seed and
                    r["population"]==pop and r["metric"]==metric and r["solver"]==solver],
                    key=lambda r:-float(r["dt_ms"]))
            if [float(r["dt_ms"]) for r in rows]!=ticks or len({r["gid_sha256"] for r in rows})!=1:
                raise ValueError("changing roster or timestep")
            if pop=="VL_R" and any(int(r["n_common"])!=28 for r in rows):
                raise ValueError("missing VL cells")
            plotted.extend(rows)
            ax.plot(range(len(rows)),[float(r[column]) for r in rows],color=col,marker=mark,ms=3.5,
                    mfc="white" if solver=="euler" else col,lw=1.1,mew=.75)
        dt_axis(ax,len(ticks))
    label(c,"丘脑 VL 的 ISI CV 变化","积分步长 (ms)","输入项  UD − DD")
    series(c,20261219,"VL_R","isi_cv","delta_input")
    c.set_ylim(-.045,.025)
    c.set_yticks([-.04,-.02,0,.02],["−0.04","−0.02","0","0.02"])
    for ax,seed in zip((d,e,f),(20261219,20261220,20261221)):
        label(ax,"全网交互项  /  "+str(seed),"积分步长 (ms)","交互项 (尖峰数)")
        series(ax,seed,"total","spike_count","interaction")
        ax.set_ylim(-225,355)
        ax.set_yticks([-200,-100,0,100,200,300])
    write(folder/"rosters.csv",list(plotted[0]),[list(r.values()) for r in plotted])
    text(fig,.043,.096,"a   参照解 DOP853，对数轴。Euler 前两档越界中止。   b、c   seed 20261219，VL 有 28 个共同单元。")
    text(fig,.043,.062,"b–f   全程 0–500 ms，分析窗 100–500 ms。交互项 = UU − UD − DU + DD。后三图按计算种子分开。")
    text(fig,.043,.028,"外侧核兴奋性群中均无同时满足四态、全部步长和两种算法的 ISI CV 可估条件的单元。")
    return fig,src


def detection(folder):
    src=checked(D/"detection_01","receipt.json","grid.csv","traces.npz")+checked(
        D/"exchange_origin_01","receipt.json")
    report, grid, exchange=read(src[0]),table(src[1]),read(src[4])["results"]
    with np.load(src[2],allow_pickle=False) as f:
        drift=f["smooth_drift"]
    g=report["counterexample"]
    first,alt=g["one_source_each"],g["synchronized"]
    if (not report["engineering_consistency"] or first["sha256"]!=alt["sha256"] or len(grid)!=60 or
        len({(r["sampling_hz"],r["phase"],r["threshold_pA"]) for r in grid})!=60):
        raise ValueError("different recordings or incomplete detector grid")
    fig,(a,b,c,d)=page(2,"电流重放与事件检测  /  同一读数的竞争解释",
                       "合成工程反例   ·   采样和检测条件预先固定   ·   无实验动物、无治疗效应估计")
    label(a,"相同电流可对应相反的源事件数变化","同一秒内的两种输入条件","事件数")
    visible=[first["observed"][k]["event_count"] for k in ("reference","alternative")]
    rows=[]
    for k,data,col,style,sym,size in (("synchronized",alt["latent_source_counts"],RUST,"-","s",5),
                ("single",first["latent_source_counts"],BLUE,"-","o",5),("visible",visible,INK,"--","o",2.6)):
        a.plot([0,1],data,color=col,marker=sym,lw=1.55 if style=="-" else .85,
               ls=style,ms=size,mfc="white" if style=="--" else col,mew=.75)
        rows.append([k,*data])
    write(folder/"latent.csv",["source","reference","alternative"],rows)
    a.set_xlim(-.12,1.88)
    a.set_ylim(0,9)
    a.set_yticks([0,2,4,6,8])
    a.set_xticks([0,1],["参考端","比较端"],fontproperties=CN,fontsize=6.6)
    for y,t,col in [(6.95,"同步源  8 → 4",RUST),(4.6,"单源  2 → 4",BLUE),(2.25,"可见  2 → 4",INK)]:
        a.text(1.12,y,t,fontproperties=CN,fontsize=6.6,color=col)
    label(b,"阈值改变可见电荷的比例","检测阈值 (pA)","占连续解析积分 (%)")
    for j,(hz,col,mark) in enumerate(((10000,BLUE,"o"),(20000,TEAL,"s"),(40000,RUST,"^"))):
        rows=[r for r in grid if int(r["sampling_hz"])==hz]
        xs=[int(r["threshold_pA"])+(j-1)*1.25+(float(r["phase"])-.375)*1.4 for r in rows]
        b.scatter(xs,[100*float(r["visible_fraction_of_continuous"]) for r in rows],s=6,marker=mark,
                  color=col,label=f"{hz//1000} kHz",linewidths=0)
    b.set_xlim(2,33)
    b.set_ylim(0,103)
    b.set_xticks([5,10,15,25,30])
    b.set_yticks([0,25,50,75,100])
    b.legend(loc="lower left",ncol=3,fontsize=6,handlelength=.75,handletextpad=.3,columnspacing=1)
    write(folder/"grid.csv",list(grid[0]),[list(r.values()) for r in grid])
    label(c,"无源事件的平滑漂移触发一次检测","时间 (ms)","向外电流 (pA)")
    t=np.arange(len(drift))/10
    c.plot(t,drift,lw=1.3,color=BLUE)
    c.axhline(10.,ls="--",color=MUTED,lw=.8)
    c.fill_between(t,0,drift,where=drift>=10,color=RUST,alpha=.12)
    c.text(18,10.9,"阈值 10 pA",fontproperties=CN,fontsize=6.2,color=MUTED)
    event,=report["reference_no_events"]["events"]
    c.text(500,3.9,f'{event["stop_ms"]-event["start_ms"]:.1f} ms',ha="center",color=RUST)
    c.set_xlim(0,1000)
    c.set_ylim(0,14.5)
    c.set_yticks([0,5,10])
    c.set_xticks(range(0,1001,250))
    write(folder/"drift.csv",["time_ms","current_pA"],zip(t,drift))
    label(d,"双假刺激对照中的记录偏移","交换状态","目标单元尖峰数")
    rows=[]
    for k,x,title,col in (("same_replay",-.185,"同一记录",TEAL),("engineering",.185,"第二臂偏移 −300 pA",RUST)):
        vals=[exchange[k]["target"][s] for s in ORDER]
        d.bar(np.arange(4)+x,vals,width=.34,color=col,label=title)
        rows.append([k,*vals])
    d.set_xticks(np.arange(4),ORDER)
    d.set_ylim(0,2.8)
    d.set_yticks([0,1,2])
    d.legend(ncol=2,prop=legend_font(6.15),loc="upper center",handlelength=1,handletextpad=.4,columnspacing=1)
    write(folder/"two_shams.csv",["case",*ORDER],rows)
    text(fig,.045,.095,"a   各参考脉冲可由一次 20 pA 或四次同步 5 pA 构成，两种情形的比较端均为四次 20 pA。")
    text(fig,.045,.062,"b   每个阈值含三个采样率和四个起始相位，横向错开显示。   c   无源事件时漂移触发误检。")
    text(fig,.045,.029,"d   两份合成记录来自不同登记个体和分区，均未施加声刺激。")
    return fig,src


def draw(folder, name):
    fig,source={"integration":integration,"detection":detection}[name](folder)
    fig.canvas.draw()
    require_matplotlib_panel_alignment(fig,json_out=folder/"alignment.json",overlay_svg=folder/"alignment.svg",
        tolerance_pt=1.5,gutter_tolerance_pt=1.5,require_panel_labels=True,strict=True)
    svg(fig,folder/(name+".svg"))
    fig.savefig(folder/(name+".pdf"),metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(folder/(name+".png"),dpi=600)
    fig.savefig(folder/(name+".tiff"),dpi=600,pil_kwargs={"compression":"tiff_lzw"})
    fig.savefig(folder/"preview.png",dpi=300)
    plt.close(fig)
    save(folder/"receipt.json",dict(context(__file__,G/"figure_protocol.md",
          Path(__file__).with_name("plot_network_boundaries.py"),*source), figure=name,
          classification="historical synthetic engineering figure re-export", matplotlib=matplotlib.__version__,
          alignment_code_sha256=hash_file(audit_panel_alignment.__file__),
          font_sha256={Path(k).name:hash_file(k) for k in (CN.get_file(),BOLD.get_file())}))
    index(folder)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--figure",required=True,choices=["integration","detection"])
    args=p.parse_args()
    draw(fresh(args.output),args.figure)
