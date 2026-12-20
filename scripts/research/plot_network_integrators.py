"""Reproducible data figure from the reviewed pressure and exchange archives."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.font_manager import FontProperties
import numpy as np

from scripts.research.network_artifacts import context, fresh, index, RESEARCH, save

BASE=RESEARCH/"cycle_07"
DARK="#172F42"
GRAY="#496273"
COOL="#2764A1"
WARM="#B34930"
TEAL="#07796D"
LIGHT="#DCE6EA"
MID="exponential_midpoint"
FONTS="/usr/share/fonts/google-noto-cjk/NotoSansCJK-"
plain=FontProperties(fname=FONTS+"Regular.ttc",family="Noto Sans CJK SC")
bold=FontProperties(fname=FONTS+"Bold.ttc",family="Noto Sans CJK SC",weight="bold")
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"text.color":DARK,
    "axes.edgecolor":"#9CB0BC","axes.labelcolor":GRAY,"xtick.color":GRAY,"ytick.color":GRAY,
    "axes.spines.top":False,"axes.spines.right":False,"pdf.fonttype":42,
    "svg.fonttype":"none","svg.hashsalt":"network-numerics-07","axes.unicode_minus":True})

def render(folder):
    data=BASE/"integrators_check_01"
    sources=[BASE/"pressure_check_01/receipt.json",data/"fixed_rosters.csv",data/"terminal.csv", data/"receipt.json"]
    measured=json.loads(sources[0].read_bytes())
    cases=list(csv.DictReader(sources[1].open()))
    term=list(csv.DictReader(sources[2].open()))
    if not (measured["engineering_checks"] and json.loads(sources[3].read_bytes())["arithmetic_checks"]):
        raise ValueError("missing audit checks")
    fig=plt.figure(figsize=(14.5,8.6))
    grid=fig.add_gridspec(2,3,left=.072,right=.975,top=.805,bottom=.15,hspace=.60,wspace=.32)
    axes=[fig.add_subplot(slot) for slot in grid]
    title=lambda x,y,s,**opts:fig.text(x,y,s,fontproperties=bold,**opts)
    label=lambda x,y,s,**opts:fig.text(x,y,s,fontproperties=plain,**opts)
    title(.053,.934,"全网络工程核验  /  积分误差与四态差值",fontsize=20)
    label(.054,.893,"固定连接图  ·  合成压力测试与 PC 输入 × 外侧核偏置交换  ·  无声刺激、无实验动物",fontsize=12,color=GRAY)
    fig.add_artist(Line2D([.053,.975],[.867,.867],transform=fig.transFigure,color=LIGHT,lw=1.2))
    def head(ax,s,ylabel):
        ax.set_title(s,fontproperties=bold,fontsize=12.5,loc="left",pad=13)
        ax.set_ylabel(ylabel,fontproperties=plain,fontsize=10)
        ax.grid(axis="y",color=LIGHT,lw=.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=3)
    def ticks(ax,k):
        ax.set_xticks(np.arange(k),["0.1","0.05","0.025","0.0125"][:k])
        ax.set_xlim(-.22,k-.78)
        ax.set_xlabel("积分步长  (ms)",fontproperties=plain,fontsize=10)
    def matching(seed,pop,metric,solver):
        return sorted([row for row in cases if row["scope"]=="joint" and int(row["seed"])==seed
            and row["population"]==pop and row["metric"]==metric and row["solver"]==solver],
            key=lambda row:-float(row["dt_ms"]))
    def lines(ax,seed,pop,metric,key):
        ax.axhline(0,lw=1,color="#8196A2",ls="--")
        for solver,color,marker in (("euler",COOL,"o"),(MID,WARM,"s")):
            group=matching(seed,pop,metric,solver)
            ax.plot(np.arange(len(group)),[float(r[key]) for r in group],color=color,
                    lw=1.9,marker=marker,ms=6,mec="white",mew=.65)
        ticks(ax,len(group))
    a,b,c=axes[:3]
    head(a,"A    强抑制下的膜电位误差","最大绝对误差  (mV，对数轴)")
    for method,color,marker in (("euler",COOL,"o"),(MID,WARM,"s")):
        yy=[np.nan if r["rejected_step"] else r["max_error_DOP853_mV"]
            for r in measured["results"] if r["method"]==method]
        a.plot(range(4),yy,color=color,lw=1.9,marker=marker,ms=6,mec="white",mew=.65)
    a.set_yscale("log")
    a.set_ylim(.00075,8.)
    ticks(a,4)
    a.text(.04,.855,"Euler 前两档越界中止",transform=a.transAxes,fontproperties=plain,fontsize=10,color=COOL)
    a.text(.04,.08,"参照解  DOP853",transform=a.transAxes,fontproperties=plain,fontsize=9,color=GRAY)
    head(b,"B    外侧核至丘脑的投射读数","到达的突触峰值电导之和  (nS)")
    sample={x["state"]:x for x in term if x["solver"]=="euler"}
    order=["DD","UD","DU","UU"]
    for offset,column,color,name in ((-.19,"full_peak_nS","#9AAEBA","全程"),(.19,"observation_peak_nS",TEAL,"分析窗")):
        heights=[float(sample[k][column]) for k in order]
        bars=b.bar(np.arange(4)+offset,heights,width=.34,color=color,label=name)
        b.bar_label(bars,fmt="%g",color=DARK,padding=3,fontsize=9)
    b.set_xticks(range(4),order)
    b.set_ylim(0,715)
    b.legend(loc="upper left",ncol=2,frameon=False,prop=plain)
    b.set_xlabel("Euler  ·  0.1 ms  ·  seed 20261219",fontproperties=plain,fontsize=10)
    n=matching(20261219,"VL_R","isi_cv",MID)[0]["n_common"]
    head(c,f"C    丘脑 VL 的 ISI CV 变化  ·  {n} 个共同单元","输入项  UD − DD")
    lines(c,20261219,"VL_R","isi_cv","delta_input")
    c.set_ylim(-.05,.03)
    for i,(ax,letter) in enumerate(zip(axes[3:],"DEF")):
        seed=20261219+i
        head(ax,f"{letter}    全网交互项   /   seed {seed}","交互项  (尖峰数)")
        lines(ax,seed,"total","spike_count","interaction")
        ax.set_ylim(-225,355)
    handles=[Line2D([0],[0],color=COOL,marker="o",lw=1.9),Line2D([0],[0],color=WARM,marker="s",lw=1.9)]
    fig.legend(handles,["Euler","指数中点"],loc="upper right",bbox_to_anchor=(.98,.955),ncol=2,
               frameon=False,prop=FontProperties(fname=FONTS+"Regular.ttc",size=12,family="Noto Sans CJK SC"))
    label(.055,.058,"B–F    全程 0–500 ms，分析窗 100–500 ms。交互项 = UU − UD − DU + DD。B、C 使用种子 20261219。",fontsize=10,color=GRAY)
    label(.055,.027,"三个随机种子下，外侧核兴奋性群中均无同时满足四态、全部步长和两种算法的 ISI CV 可估条件的单元。",fontsize=10,color=GRAY)
    for ext,dpi in (("png",300),("svg",144),("pdf",180)):
        meta={"Date":None} if ext=="svg" else {"CreationDate":None,"ModDate":None} if ext=="pdf" else {}
        fig.savefig(folder/("integration."+ext),dpi=dpi,metadata=meta,facecolor="white")
    fig.savefig(folder/"preview.png",dpi=105,facecolor="white")
    plt.close(fig)
    save(folder/"receipt.json",dict(context(__file__,*sources),title="synthetic numerical controls",
        evidence="synthetic",source_tables=[s.name for s in sources],
        inference_allowed=False,svg_text=True,matplotlib=matplotlib.__version__))
    index(folder)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,required=True)
    render(fresh(cli.parse_args().output))
