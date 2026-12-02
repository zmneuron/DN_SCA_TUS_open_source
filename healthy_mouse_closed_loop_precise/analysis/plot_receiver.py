"""Figures 03 and 08 from saved trial spikes and identical-source receiver replay."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle


def _results(root):
    root=Path(root)
    return root/"results" if (root/"results").is_dir() else root


def _run_dir(results,rows,amp):
    for r in rows or ():
        if r.get("seed")==101 and r.get("mode")=="MP" and r.get("amp")==amp and r.get("grid")=="base" and r.get("control")=="live":
            for key in ("directory","dir","path"):
                if key in r:
                    candidate=Path(r[key])
                    if (candidate/"run.json").exists():return candidate
    return results/("s101_MP_pos2_base" if amp else "s101_MP_zero_base")


def _spikes(run,lo,hi):
    events=json.loads((run/"raw/events.json").read_text())
    origin=events["td0"]["confirm_ms"]
    with np.load(run/"raw/signals.npz",allow_pickle=False) as f:
        times=f["spike_time_ms"]
        a,b=np.searchsorted(times,[origin+lo,origin+hi])
        return times[a:b]-origin, f["spike_gid"][a:b], events


def plot_raster(root,outfig,rows):
    results=_results(root)
    pert=_run_dir(results,rows,2)
    zero=_run_dir(results,rows,0)
    events=json.loads((pert/"raw/events.json").read_text())
    gap=(events["td1"]["confirm_ms"]-events["td0"]["confirm_ms"]) if events["td1"] else None
    lo=-120;hi=560 if gap is None else int(np.ceil((gap+50)/20)*20)
    times,gid,_=_spikes(pert,lo,hi)
    reference,reference_gid,_=_spikes(zero,lo,hi)
    graph=pert/json.loads((pert/"run.json").read_text())["graph"]
    with (graph/"cells.csv").open() as f:
        cells=list(csv.DictReader(f))
    groups=[
        ("左外侧核投向 VL 的候选细胞",[int(c["gid"]) for c in cells if c["candidate_Lat_to_VL"]=="1"],"#00786c"),
        ("右运动丘脑 VL",[int(c["gid"]) for c in cells if c["population"]=="VL_R"],"#2563a6"),
        ("右前肢皮层 L5 下行细胞",[int(c["gid"]) for c in cells if c["population"]=="CFA_L5ET_R"],"#75519b"),
        ("左前肢屈肌运动神经元",[int(c["gid"]) for c in cells if c["population"]=="MN" and c["limb"]=="LF" and c["muscle"]=="flex"],"#d17428"),
        ("左前肢伸肌运动神经元",[int(c["gid"]) for c in cells if c["population"]=="MN" and c["limb"]=="LF" and c["muscle"]=="extend"],"#ac4963")]
    fig,(ax,rate)=plt.subplots(2,1,figsize=(12,8),sharex=True,gridspec_kw={"height_ratios":[2,1],"hspace":.35})
    fig.subplots_adjust(left=.24,right=.97,top=.88,bottom=.13)
    fig.suptitle("左前足触地后，跨区脉冲与屈伸肌募集",fontsize=19,x=.24,ha="left",fontweight="bold")
    ticks=[];tick_labels=[];offset=0
    bins=np.arange(lo,hi+1,20)
    for name,ids,color in groups:
        n=len(ids)
        show=np.array(ids,dtype=int)[np.linspace(0,n-1,min(n,16)).astype(int)]
        selected=np.isin(gid,show);loc=np.searchsorted(show,gid[selected])
        ax.plot(times[selected],offset+loc,"|",color=color,ms=3.5,mew=.7,rasterized=True)
        ticks.append(offset+(len(show)-1)/2)
        tick_labels.append(f"{name}（{len(show)}/{n}）")
        offset+=len(show)+5
        signal=np.histogram(times[np.isin(gid,ids)],bins)[0]
        control=np.histogram(reference[np.isin(reference_gid,ids)],bins)[0]
        rate.step(.5*(bins[:-1]+bins[1:]),(signal-control)/(n*.020),where="mid",lw=1.3,color=color,label=name.replace("左外侧核投向 VL 的候选细胞","外侧核候选").replace("运动神经元","").replace("右前肢皮层 L5 下行细胞","皮层 L5"))
    ax.set_title("A   单次 +2 mm 扰动，每行一个固定细胞（展示数 / 群体总数）",loc="left",fontsize=12)
    ax.set_yticks(ticks,tick_labels,fontsize=9);ax.invert_yaxis()
    rate.set_title("B   同一计算种子内，+2 mm 相对零位移的全群体放电率差",loc="left",fontsize=12)
    rate.set_ylabel("放电率差（Hz / 细胞）");rate.set_xlabel("距左前足承重确认的时间（ms）")
    rate.legend(loc="upper left",fontsize=8,ncol=3,frameon=False)
    rate.axhline(0,color="0.75",lw=.6)
    for a in (ax,rate):
        a.axvline(0,lw=1,color="0.35",ls="--")
        if gap is not None:a.axvline(gap,lw=1,color="0.35",ls=":")
        a.set_xlim(lo,hi);a.spines[["right","top"]].set_visible(False)
    fig.text(.24,.042,f"种子 101，原始事件由各细胞生成。虚线为扰动分派，点线为本次 +2 mm 试次的下一次承重确认。下图每 20 ms 分箱。",fontsize=9)
    outfig=Path(outfig);outfig.mkdir(parents=True,exist_ok=True);fig.savefig(outfig/"03_spikes.png",dpi=180,facecolor="white")
    plt.close(fig)


def plot_receiver(root,outfig,rows=None):
    dataset=json.loads((_results(root)/"receiver_probe.json").read_text())["cases"]
    case={(r["gL_nS"],r["pattern"]):r for r in dataset if r["mode"]=="MP" and r["dt_ms"]==.1}
    labels={"synchronous":"同步齐发","phase_shift":"整组延后 8 ms","dispersed":"粗窗内分散"}
    palette=["#22699a","#e27b39","#168473"]
    fig,(ax,matrix)=plt.subplots(1,2,figsize=(12,5.8),gridspec_kw={"width_ratios":[1,1.18]})
    fig.subplots_adjust(left=.08,right=.98,top=.78,bottom=.22,wspace=.32)
    fig.suptitle("相同的 12 个源脉冲，接收细胞何时放电？",fontsize=19,ha="left",x=.08,fontweight="bold",y=.95)
    for key,color in zip(labels,palette):
        r=case[(10,key)];ax.plot(r["source_times_ms"],np.arange(1,13),"|",color=color,mew=2.5,ms=9,label=labels[key])
    ax.set_title("A   动作事件附近的三种输入",loc="left",fontsize=12)
    ax.set_ylabel("投射源编号");ax.set_xlabel("源时刻（ms）");ax.set_xlim(92,112)
    ax.set_yticks([1,4,8,12]);ax.set_ylim(.3,13);ax.legend(frameon=False,fontsize=9,loc="upper left")
    ax.spines[["right","top"]].set_visible(False)
    for i,key in enumerate(labels):
        for j,g in enumerate((10,20,30)):
            times=case[(g,key)]["response_spike_times_ms"]
            matrix.add_patch(Rectangle((j-.47,i-.46),.94,.92,facecolor="#d3e8ef" if times else "#f1f1f1",edgecolor="none"))
            matrix.text(j,i,(f"{times[0]:.1f} ms" if times else "无尖峰"),ha="center",va="center",
                        fontsize=12,color="#19475a" if times else "#596165",fontweight="bold" if times else "normal")
    matrix.set_title("B   原样传入后，VL 接收细胞的首发时刻",loc="left",fontsize=12)
    matrix.set_xlim(-.5,2.5);matrix.set_ylim(2.5,-.5);matrix.set_xticks(range(3),["10","20","30"])
    matrix.set_yticks(range(3),list(labels.values()));matrix.tick_params(length=0);matrix.set_xlabel("有效漏电导（nS）")
    for spine in matrix.spines.values():spine.set_visible(False)
    fig.text(.08,.105,"每个源各发一次。固定扰前电位 −56 mV、传导延迟 3 ms 和突触权重；粗窗为 90–120 ms。",fontsize=10)
    fig.text(.08,.052,"数值取自 0.1 ms 步长，0.05 ms 下的发放判定相同。表中时间相对于试次开始，100 ms 为原齐发时刻。",fontsize=10)
    outfig=Path(outfig);outfig.mkdir(parents=True,exist_ok=True)
    fig.savefig(outfig/"08_receiver.png",dpi=180,facecolor="white");plt.close(fig)


if __name__=="__main__":
    parse=argparse.ArgumentParser(description=__doc__);parse.add_argument("root",type=Path)
    parse.add_argument("outfig",type=Path);args=parse.parse_args()
    from .style import setup
    setup()
    plot_raster(args.root,args.outfig,None);plot_receiver(args.root,args.outfig,None)
