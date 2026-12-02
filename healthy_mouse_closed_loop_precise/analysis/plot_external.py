"""Compare four simulated load-bout measures against the published video reference."""
import csv
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

from .style import setup


def plot_reference(root, outfig, rows):
    root, outfig = Path(root), Path(outfig)
    with (root / "data/behavior_reference.csv").open(encoding="utf-8") as source:
        ref = {r["quantity"]:(float(r["value_ms"]),float(r["reading_precision_ms"]))
               for r in csv.DictReader(source) if r["condition"]=="session_10"}
    # Use one zero control per seed so replicated pre-assignment trajectory is counted once.
    selected = sorted((r for r in rows if r["mode"]=="MP" and r["grid"]=="base" and r["control"]=="live"
                       and float(r["amp"])==0),key=lambda r:int(r["seed"]))
    if not selected or len(set(int(r["seed"]) for r in selected))!=len(selected):
        raise ValueError("Require one full-mode baseline per simulated seed")
    stance, s_prec = ref["stance"]
    swing, w_prec = ref["swing"]
    colors = {"sim":"#13697b","ref":"#a45132","ink":"#1b333e","grid":"#d5dedf"}
    with mpl.rc_context({"svg.fonttype":"none"}):
        setup()
        fig, axes = plt.subplots(1,2,figsize=(10.8,4.8))
        fig.subplots_adjust(left=.085,right=.98,bottom=.27,top=.75,wspace=.28)
        fig.suptitle("规则横档轮上的步周期与承重时长",x=.065,y=.97,ha="left",
                     fontsize=17,fontweight="bold",color=colors["ink"])
        fig.text(.065,.865,"模型取稳速窗 11–15 s，按足和计算种子统计。小鼠参照为训练第 10 次会话的图示均值。",
                 color=colors["ink"],fontsize=10)
        specs = (("cycle_ms","A  同足相邻着档间隔",stance+swing,s_prec+w_prec,"视频周期"),
                 ("stance_ms","B  单次持续承重",stance,s_prec,"视频站立期"))
        for ax,(key,title,ref_value,precision,label) in zip(axes,specs):
            vals = np.asarray([r[key] for r in selected],dtype=float)
            if vals.shape!=(len(selected),4):
                raise ValueError(f"{key} must contain four chronological paw estimates per run")
            x=range(4)
            offsets = np.linspace(-.12,.12,len(selected)) if len(selected)>1 else [0.]
            for i,pos in enumerate(x):
                ax.scatter(pos+np.asarray(offsets),vals[:,i],s=28,color=colors["sim"],alpha=.68,
                           edgecolors="white",linewidth=.5,zorder=3)
                valid=vals[np.isfinite(vals[:,i]),i]
                if len(valid):
                    median=float(np.median(valid))
                    ax.plot([pos-.17,pos+.17],[median,median],c=colors["sim"],lw=2.0,zorder=4)
            ax.axhspan(ref_value-precision,ref_value+precision,color=colors["ref"],alpha=.10,lw=0)
            ax.axhline(ref_value,color=colors["ref"],ls="--",lw=1.2,zorder=2)
            ax.text(3.4,ref_value+13,f"{label}  {ref_value:g} ms",ha="right",va="bottom",
                    color=colors["ref"],fontsize=9)
            ax.set(xlim=(-.55,3.55),ylim=(0,max(550.,ref_value+85,np.nanmax(vals)+50)),
                   xticks=list(x),xticklabels=["左前","右前","左后","右后"],ylabel="时间（ms）")
            ax.set_title(title,loc="left",fontsize=12,fontweight="bold",pad=8,color=colors["ink"])
            ax.grid(axis="y",color=colors["grid"],lw=.7)
            ax.tick_params(length=0,color=colors["ink"])
            for side in ("left","bottom"):
                ax.spines[side].set_color(colors["grid"])
        legend_handles = [Line2D([],[],marker="o",ls="",color=colors["sim"],label=f"计算种子（n = {len(selected)}）"),
                          Line2D([],[],color=colors["sim"],lw=2,label="种子中位数"),
                          Line2D([],[],color=colors["ref"],ls="--",label="小鼠文献参照")]
        fig.legend(handles=legend_handles,loc="lower left",bbox_to_anchor=(.065,.093),
                   ncol=3,frameon=False,fontsize=9)
        fig.text(.065,.05,"周期参照由视频站立期与摆动期相加。淡色带为读图精度。力阈值承重与视频站立期的对应关系仍需同步测量。",
                 color=colors["ink"],fontsize=9)
        outfig.mkdir(parents=True,exist_ok=True)
        path=outfig/"02_behavior_reference.png"
        fig.savefig(path,dpi=180,facecolor="white")
        fig.savefig(path.with_suffix(".svg"),facecolor="white")
        plt.close(fig)
    return path
