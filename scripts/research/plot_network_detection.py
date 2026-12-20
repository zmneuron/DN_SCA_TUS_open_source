"""Synthetic event ambiguity, discretization loss and double-sham comparison."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np

from scripts.research.plot_network_integrators import (
    BASE, DARK, GRAY, COOL, WARM, TEAL, LIGHT, bold, plain, plt, matplotlib, Line2D)
from scripts.research.network_artifacts import context, fresh, index, save, hash_file


def render(folder):
    src=BASE/"detection_01"
    files=[src/"receipt.json",src/"grid.csv",src/"traces.npz",BASE/"exchange_origin_01/receipt.json"]
    for f in files:
        checks=json.loads((f.parent/"sha256.json").read_bytes())
        if hash_file(f)!=checks[f.name]["sha256"]:
            raise ValueError("audit archive changed")
    report=json.loads(files[0].read_bytes())
    examples=report["counterexample"]
    grid=list(csv.DictReader(files[1].open()))
    with np.load(files[2],allow_pickle=False) as array:
        drift=array["smooth_drift"]
    controls=json.loads(files[3].read_bytes())["results"]
    if len(grid)!=60 or not report["engineering_consistency"]:
        raise ValueError("incomplete grid")
    fig,axes=plt.subplots(2,2,figsize=(12.3,8.75))
    fig.subplots_adjust(left=.092,right=.965,top=.815,bottom=.148,hspace=.65,wspace=.25)
    text=lambda x,y,s,**kw:fig.text(x,y,s,fontproperties=plain,**kw)
    fig.text(.052,.928,"电流重放与事件检测  /  同一读数的竞争解释",fontproperties=bold,fontsize=19)
    text(.053,.883,"合成工程反例    ·    采样和检测条件预先固定    ·    无实验动物、无治疗效应估计",fontsize=11,color=GRAY)
    fig.add_artist(Line2D([.053,.965],[.862,.862],transform=fig.transFigure,color=LIGHT,lw=1.15))
    def head(ax,s,x,y):
        ax.set_title(s,loc="left",fontproperties=bold,fontsize=12,pad=12)
        ax.set_xlabel(x,fontproperties=plain,fontsize=10)
        ax.set_ylabel(y,fontproperties=plain,fontsize=10)
        ax.grid(axis="y",color=LIGHT,lw=.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=3)
    a,b,c,d=axes.ravel()
    head(a,"A    相同电流可对应相反的源事件数变化","同一秒内的两种输入条件","事件数")
    s,t=examples["one_source_each"],examples["synchronized"]
    y=[e["event_count"] for e in s["observed"].values()]
    for values,name,color,style,mark in [(t["latent_source_counts"],"四个源同步（仅参考端）",WARM,"-","s"),
            (s["latent_source_counts"],"单源",COOL,"-","o"),(y,"可见事件（两种情形相同）",DARK,"--","o")]:
        a.plot([0,1],values,color=color,lw=2.7 if style=="-" else 1.1,ls=style,marker=mark,
               mfc="white" if style=="--" else color,ms=5 if style=="--" else 8,label=name,zorder=3)
    a.set_xlim(-.16,1.9)
    a.set_ylim(0,9.4)
    a.set_yticks([0,2,4,6,8])
    a.set_xticks([0,1],["参考端","比较端"],fontproperties=plain)
    a.text(1.12,7.15,"同步源  8 → 4",fontproperties=plain,color=WARM)
    a.text(1.12,4.7,"单源  2 → 4",fontproperties=plain,color=COOL)
    a.text(1.12,2.3,"可见  2 → 4",fontproperties=plain,color=DARK)
    head(b,"B    阈值改变可见电荷的比例","检测阈值  (pA)","占连续解析积分  (%)")
    for i,(rate,color,marker) in enumerate([(10000,COOL,"o"),(20000,TEAL,"s"),(40000,WARM,"^")]):
        sub=[r for r in grid if int(r["sampling_hz"])==rate]
        xx=[int(r["threshold_pA"])+(i-1)*.92+(float(r["phase"])-.375)*.74 for r in sub]
        yy=[float(r["visible_fraction_of_continuous"])*100 for r in sub]
        b.scatter(xx,yy,s=18,color=color,marker=marker,label=f"{rate//1000} kHz",alpha=.8,linewidth=0)
    b.set_ylim(0,103); b.set_xlim(2,33); b.set_xticks([5,10,15,25,30])
    b.legend(loc="lower left",frameon=False,ncol=3,fontsize=9,markerscale=1.3,handletextpad=.2,columnspacing=1.)
    head(c,"C    无源事件的平滑漂移触发一次检测","时间  (ms)","向外电流  (pA)")
    time=np.arange(len(drift))/10
    c.plot(time,drift,lw=2.1,color=COOL)
    c.axhline(10.,ls="--",color=GRAY,lw=1.2)
    c.fill_between(time,0,drift,where=drift>=10,color=WARM,alpha=.18)
    c.text(27,10.95,"阈值 10 pA",fontproperties=plain,color=GRAY)
    event=report["reference_no_events"]["events"][0]
    c.text(500,4.3,f'{event["stop_ms"]-event["start_ms"]:.1f} ms',ha="center",color=WARM)
    c.set_xlim(0,1000); c.set_ylim(0,14.5)
    head(d,"D    双假刺激对照中的记录偏移","交换状态","目标单元尖峰数")
    order=["DD","UD","DU","UU"]
    for key,x,label,col in (("same_replay",-.185,"同一记录",TEAL),("engineering",.185,"第二臂偏移 −300 pA",WARM)):
        yy=[controls[key]["target"][k] for k in order]
        d.bar(np.arange(4)+x,yy,width=.34,color=col,label=label)
    d.set_xticks(np.arange(4),order)
    d.set_ylim(0,2.85); d.set_yticks([0,1,2]); d.legend(frameon=False,ncol=2,prop=plain,loc="upper left")
    text(.052,.062,"A   各参考脉冲可由一次 20 pA 或四次同步 5 pA 构成，两种情形的比较端均为四次 20 pA。虚线标出可见事件。",fontsize=9.8,color=GRAY)
    text(.052,.031,"B   每个阈值含三个采样率和四个起始相位，横向错开显示。  D   两份合成记录来自不同登记个体和分区，均未施加声刺激。",fontsize=9.8,color=GRAY)
    for ext,dpi in (("png",300),("svg",144),("pdf",180)):
        meta={"Date":None} if ext=="svg" else {"CreationDate":None,"ModDate":None} if ext=="pdf" else {}
        fig.savefig(folder/("detection."+ext),dpi=dpi,metadata=meta,facecolor="white")
    fig.savefig(folder/"preview.png",dpi=100,facecolor="white")
    plt.close(fig)
    save(folder/"receipt.json",dict(context(__file__,Path(__file__).with_name("plot_network_integrators.py"),
        *files),title="synthetic synaptic counterexamples",evidence="synthetic",inference_allowed=False,
        svg_text=True,matplotlib=matplotlib.__version__))
    index(folder)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    render(fresh(p.parse_args().output))
