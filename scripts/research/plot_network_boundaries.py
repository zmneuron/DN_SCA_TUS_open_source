"""Retrospective engineering figures. Only read archived outputs, never invoke the simulator."""
import argparse
import base64
import csv
from fractions import Fraction as Q
import io
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
import numpy as np
import audit_panel_alignment
from audit_panel_alignment import require_matplotlib_panel_alignment

from scripts.research.network_artifacts import RESEARCH, fresh, hash_file, save, context, index

G = RESEARCH/"cycle_09"
E = RESEARCH/"cycle_08"
C = RESEARCH/"cycle_06"
INK, MUTED, LINE = "#173347", "#49616F", "#CCDAE1"
BLUE, RUST, TEAL = "#21659D", "#B3472B", "#007565"
FAMILY = "Network Plot SC"
FONTS = G/"fonts_01"
CN = FontProperties(fname=str(FONTS/"Regular.ttf"),family=FAMILY)
BOLD = FontProperties(fname=str(FONTS/"Bold.ttf"),family=FAMILY,weight="bold")

matplotlib.rcParams.update({
    "svg.fonttype":"none", "pdf.fonttype":42, "svg.hashsalt":"full-network-qa-nine",
    "font.family":"sans-serif", "font.sans-serif":["DejaVu Sans","Liberation Sans","Arial"],
    "font.size":7, "text.color":INK, "axes.labelcolor":MUTED,
    "axes.edgecolor":"#839BA8", "axes.spines.right":False, "axes.spines.top":False,
    "axes.linewidth":.55, "legend.frameon":False, "xtick.color":MUTED, "ytick.color":MUTED,
    "xtick.labelsize":6.5, "ytick.labelsize":6.5, "xtick.major.width":.55, "ytick.major.width":.55,
    "xtick.major.size":2.4, "ytick.major.size":2.4, "axes.unicode_minus":True})


def read(path):
    return json.loads(path.read_bytes())


def table(path):
    with path.open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))


def write(path, fields, rows):
    with path.open("x",encoding="utf-8",newline="") as f:
        w = csv.writer(f,lineterminator="\n")
        w.writerow(fields)
        w.writerows(rows)


def checked(root, *names):
    listing = root/"sha256.json"
    expected = read(listing)
    paths = [root/name for name in names]
    for p, name in zip(paths,names):
        if expected[name] != dict(sha256=hash_file(p), bytes=p.stat().st_size):
            raise ValueError(f"archive mismatch {p}")
    return [*paths, listing]


def text(fig, x, y, label, size=6.6, bold=False, color=MUTED):
    fig.text(x,y,label,fontproperties=BOLD if bold else CN,fontsize=size,color=color,va="center")


def panel(ax, letter, title):
    ax.text(-.11,1.10,letter,transform=ax.transAxes,fontsize=9,fontweight="bold",va="center")
    ax.text(0,1.10,title,transform=ax.transAxes,fontproperties=BOLD,fontsize=7.6,va="center")
    ax.set_axisbelow(True)


def xlab(ax,title):
    ax.set_xlabel(title,fontproperties=CN,fontsize=6.8,labelpad=3)


def ylab(ax,title):
    ax.set_ylabel(title,fontproperties=CN,fontsize=6.8,labelpad=4)


def category_y(ax, labels):
    ax.set_yticks(range(len(labels)),labels,fontproperties=CN,fontsize=6.4)
    ax.set_ylim(len(labels)-.5,-.5)
    ax.spines.left.set_visible(False)
    ax.tick_params(axis="y",length=0,pad=4)


def page(height, rows, title, subtitle):
    fig,axes=plt.subplots(rows,2,figsize=(183/25.4,height/25.4))
    if rows==2:
        fig.subplots_adjust(left=.131,right=.967,bottom=.197,top=.805,wspace=.365,hspace=.77)
        top=.948
    else:
        fig.subplots_adjust(left=.117,right=.97,bottom=.306,top=.700,wspace=.355)
        top=.92
    text(fig,.046,top,title,10.5,True,INK)
    text(fig,.046,top-(.052 if rows==2 else .085),subtitle,7.0)
    return fig,axes.ravel()


def beam(folder):
    inputs = checked(G/"beam_check_03","receipt.json")+checked(G/"beam_02","baseline/summary.json")
    inputs += checked(G/"beam_check_02","consistency.json")+checked(G/"beam_01","baseline/annotations/A-pre-2.json")
    inputs += checked(G/"joint_check_01","matrix.csv","receipt.json")
    verified, summary, old, case = [read(inputs[i]) for i in (0,2,4,6)]
    matrix=table(inputs[8])
    joint=read(inputs[9])
    animals=summary["animals"]
    if (len(animals)!=6 or len(summary["trials"])!=24 or verified["failed"] or joint["failed"] or
            len(matrix)!=102 or not all(r["pass"]=="True" for r in matrix)):
        raise ValueError("incomplete or unverified trials")
    fig, (a,b,c,d) = page(153,2,"后足受影响步的统计与接触核验",
        "合成工程测试   /   6 个虚构编号，24 个分配试次   ·   不含实测视频或动物结局")
    panel(a,"a","相同前测记录，不同汇总权重")
    keys=("equal_mouse","paired_only","pooled_steps","pooled_trials","mean_of_trial_means")
    labels=("逐鼠等权","仅配对者","按步混池","按试次混池","鼠内等试次")
    values=[Q(verified["denominators"][k]) for k in keys]
    write(folder/"weights.csv",["rule","exact","fraction"],[(k,str(v),float(v)) for k,v in zip(keys,values)])
    category_y(a,labels)
    a.set_xlim(0,1)
    a.set_xticks([0,.25,.5,.75,1],["0","0.25","0.5","0.75","1"])
    a.grid(axis="x",color=LINE,lw=.45)
    for j,v in enumerate(values):
        color=BLUE if j==0 else RUST if j==1 else MUTED
        a.plot(float(v),j,marker="D" if j==0 else "o",color=color,ms=5 if j==0 else 3.8)
        if j in (0,1):
            a.text(float(v)+.045,j,f"{float(v):.2f}",fontsize=6.6,va="center",color=color,weight="bold")
    xlab(a,"A、B 前测受影响步比例")
    panel(b,"b","每个编号的配对变化与遮挡界")
    category_y(b,[x["animal_id"] for x in animals])
    b.set_xlim(-1.02,1.02)
    b.set_xticks([-1,-.5,0,.5,1],["−1","−0.5","0","0.5","1"])
    b.axvline(0,color=LINE,lw=.75,ls="--")
    rows=[]
    for j,r in enumerate(animals):
        change=r["change"]["affected_fraction"]
        bounds=r["affected_change_bounds"]
        rows.append([r["animal_id"],r["condition"],change,*(bounds or [None,None]),
                     json.dumps(r["missing"].get("affected_fraction"),sort_keys=True)])
        if bounds is not None and bounds[0]!=bounds[1]:
            b.plot(bounds,[j,j],color=TEAL,lw=1.5,marker="|",ms=5)
        if change is None:
            x,y={1:(.10,1),2:(-.97,2),3:(.10,3)}[j]
            note={1:"后测未观察",2:"全遮挡",3:"前测未起步"}[j]
            b.text(x,y,note,fontproperties=CN,fontsize=6.0,va="center",color=MUTED)
        else:
            b.plot(change,j,"o",color=BLUE,ms=4,zorder=3)
    write(folder/"changes.csv",["id","condition","point","low","high","missing"],rows)
    xlab(b,"后测减前测的比例差")
    panel(c,"c","旧版同足冲突   /   A 的第 2 次前测")
    samples=old["distinct_baseline_samples"]
    if len(samples)!=7 or case["sample_id"] not in samples:
        raise ValueError("historical exception not found")
    step=case["steps"][0]
    def rel(t):
        return round(1000*(t-step["attempt_s"]),6)
    lo,hi=map(rel,(step["contact_s"],step["off_s"]))
    sync=1000*case["sync_error_s"]
    c.set_xlim(-15,415)
    c.set_xticks([0,100,200,300,400])
    c.set_ylim(-.38,1.77)
    c.set_yticks([0,1],["未接触","接触"],fontproperties=CN,fontsize=6.5)
    c.plot([lo,hi],[1.45,1.45],color=LINE,lw=5,solid_capstyle="butt")
    c.plot([lo+sync,hi-sync],[1.45,1.45],color=BLUE,lw=4,solid_capstyle="butt")
    c.text(215,1.45,"稳定支撑标记",fontproperties=CN,fontsize=6.3,va="center",color=BLUE)
    frames=[f for f in case["frames"] if f["limb"]==step["limb"]]
    for f in frames:
        t=rel(f["time_s"])
        fault=lo+sync<t<hi-sync and f["contact"]==0
        c.plot(t,f["contact"],marker="x" if fault else "o",color=RUST if fault else INK,
               ms=6 if fault else 4,markeredgewidth=1.5 if fault else .75)
    c.text(123,0,"冲突帧",color=RUST,fontproperties=CN,fontsize=6.4,va="center")
    xlab(c,"相对首次尝试的时刻 (ms)")
    write(folder/"conflict.csv",["id","limb","start_ms","stop_ms","sync_error_ms","frame_ms","contact"],
          [[case["sample_id"],f["limb"],lo,hi,sync,rel(f["time_s"]),f["contact"]] for f in frames])
    panel(d,"d","新入口在同步误差边界的判定")
    category_y(d,["稳定 · 0","稳定 · 1","滑前 · 0","滑前 · 1","踩空 · 0","踩空 · 1"])
    d.set_xlim(-.5,6.5)
    d.set_xticks(range(7),["外","界","内","中点","内","界","外"],fontproperties=CN,fontsize=6.3)
    d.spines.bottom.set_visible(False)
    d.tick_params(axis="x",length=0)
    symbols={"no_pair":("_",MUTED),"compared":("o",TEAL),"refused":("x",RUST)}
    cases={(int(r["shift_s"]), r["case"]):r["reported"] for r in matrix}
    if len(cases)!=102 or any(cases[1000,k]!=v for (t,k),v in cases.items() if t==0):
        raise ValueError("shift is not invariant")
    for k,kind in enumerate(("secure","slip","miss")):
        for value in (0,1):
            for j in range(7):
                marker,color=symbols[cases[0,f"{kind}-{j}-{value}"]]
                d.plot(j,2*k+value,marker=marker,color=color,ms=5.3 if marker!="o" else 3.5,lw=0,mew=1.)
        if k<2:
            d.axhline(2*k+1.5,color=LINE,lw=.55)
    handles=[Line2D([],[],marker=m,color=col,ls="",ms=4.5) for m,col in symbols.values()]
    d.legend(handles,["不可比","一致","隔离"],loc="upper center",bbox_to_anchor=(.5,-.13),
             ncol=3,prop=FontProperties(fname=CN.get_file(),size=6.3),handletextpad=.2,columnspacing=1.4)
    write(folder/"boundary.csv",list(matrix[0]),[list(r.values()) for r in matrix])
    text(fig,.046,.103,"a   两只等权与只保留可配对者使用不同分母。   b   蓝点为可估变化，横线是已登记候选步的上下界。")
    text(fig,.046,.072,"c   旧表 7/24 个试次存在同类冲突。   d   0 和 1 表示无接触和有接触，边界内外各取 1 微秒。")
    text(fig,.046,.041,"每个时钟 51 例，图示 42 例。另 9 例异足、遮挡和无帧均不可比。整体平移 1000 秒后判定相同。")
    return fig,inputs


def clock(folder):
    sources=checked(E/"clock_check_01","grid.csv","receipt.json")
    grid=table(sources[0])
    checked_runs=read(sources[1])
    modes=("M0","MR","MP")
    step=(.1,.05,.025)
    data={(r["mode"],float(r["step_ms"])):r for r in grid}
    if len(data)!=len(grid) or len(grid)!=9 or checked_runs["passed"]!=162 or checked_runs["number"]!=162:
        raise ValueError("unexpected pre-arrival archive")
    vl={k:float(v["actual_vl_area_nS_ms"]) for k,v in data.items()}
    target={k:float(v["actual_target_tail_nS_ms"]) for k,v in data.items()}
    if (any(float(r["actual_vl_arrived_nS"])!=0 for r in grid) or any(vl["MP",t]!=0 or
            len({target[m,t] for m in modes})!=1 for t in step)):
        raise ValueError("unexpected arrival, target inconsistency or nonzero MP")
    fig,(a,b)=page(97,1,"首个外侧核事件到达前，速率初始化已产生输入",
        "合成网络   /   观察窗 1.0–1.5 ms   ·   投射延迟 3 ms   ·   各模式原生到达峰值总和均为 0 nS")
    panel(a,"a","VL 的送入电导面积")
    pos=np.arange(3)
    markers=("o","s","^")
    colors=(BLUE,TEAL,MUTED)
    for i,mode in enumerate(modes):
        a.plot(pos+(i-1)*.115,[vl[mode,h] for h in step],ls="",marker=("o","s","D")[i],
               color=colors[i],ms=4,label=f"VL {mode}")
    a.set_xticks(pos,["0.1","0.05","0.025"])
    a.set_xlim(-.45,2.45)
    a.set_ylim(-1.7,27)
    a.set_yticks([0,5,10,15,20,25])
    a.axhline(0,lw=.55,color=LINE,zorder=0)
    ylab(a,"64 个 VL 单元合计 (nS·ms)")
    a.legend(loc="center right",fontsize=6.4,handletextpad=.35,handlelength=1)
    xlab(a,"积分步长 (ms)")
    panel(b,"b","步长改变引起的相对差")
    rows=[]
    for idx,(mode,label,lookup) in enumerate((("M0","VL M0",vl),("MR","VL MR",vl),("MP","Lat",target))):
        values=np.array([lookup[mode,h] for h in step])
        ratios=100*(values/values[-1]-1)
        for h,v,diff in zip(step,values,ratios):
            rows.append([label,h,v,diff])
        b.plot(pos+(idx-1)*.115,ratios,marker=markers[idx],ls="none",color=(BLUE,TEAL,RUST)[idx],
               ms=4,label=label)
    b.set_xlim(-.45,2.45)
    b.set_xticks(pos,["0.1","0.05","0.025"])
    b.set_ylim(-.55,8.1)
    b.set_yticks([0,2,4,6,8])
    b.axhline(0,lw=.55,color=LINE,zorder=0)
    b.legend(loc="upper right",fontsize=6.4,handlelength=1,handletextpad=.4)
    xlab(b,"积分步长 (ms)")
    ylab(b,"相对 0.025 ms 的面积差 (%)")
    write(folder/"relative.csv",["signal","step_ms","area_nS_ms","percent_from_finest"],rows)
    write(folder/"grid.csv",list(grid[0]),[list(r.values()) for r in grid])
    text(fig,.046,.135,"M0 固定初始速率，MR 允许速率衰减，MP 逐事件投递。三种条件均使用同一计算种子 321082。")
    text(fig,.046,.084,"Lat 为单个靶单元的外加电导尾迹，三模式重合。MP 的 VL 面积为零，相对差无定义。")
    text(fig,.046,.036,"每个点为一个离散条件。最细步长仅作数值参照，未估计真实生理效应。")
    return fig,sources


def motor(folder):
    sources=checked(C/"motor_paths_03","observations.csv","sparse_paths.csv","receipt.json")
    observed=table(sources[0])
    graph=table(sources[1])
    meta=read(sources[2])
    limbs=("LF","RF","LH","RH")
    labels=("左前","右前","左后","右后")
    variants=("intact","Lat_to_VL","CFA_L5_to_SpIN")
    seeds=meta["seeds"]
    targets=["MN_"+s for s in limbs]
    graph_rows={r["target"]:r for r in graph if r["graph"]=="intact" and r["source"]=="Lat_E_L"
                and r["mode"]=="nonzero_all_receptors" and r["target"] in targets}
    motor_rows=[r for r in observed if r["group"] in targets]
    pairs={(r["graph"],int(r["seed"]),r["group"]):r for r in motor_rows}
    if (len(pairs)!=36 or len(motor_rows)!=36 or not meta["engineering_checks"] or meta["closed_loop"] or
            any(int(r["target_n"])!=32 for r in graph_rows.values())):
        raise ValueError("incomplete motor outputs")
    fig,(a,b)=page(128,1,"四肢运动池中，只有左前肢响应外侧核偏置扰动",
        "固定工程网络   /   相同外部指令   ·   500 ms   ·   3 个计算种子   ·   未接入身体或行为预测")
    panel(a,"a","外侧核兴奋性群可达的运动单元")
    category_y(a,labels)
    for i,key in enumerate(targets):
        n=int(graph_rows[key]["reachable_n"])
        a.plot([0,32],[i,i],lw=3,color=LINE,solid_capstyle="butt")
        a.plot([0,n],[i,i],lw=3,color=BLUE,solid_capstyle="butt")
        a.plot(n,i,"o",ms=4,color=BLUE if n else MUTED)
    a.set_xlim(-1.9,33.9)
    a.set_xticks([0,8,16,24,32])
    xlab(a,"可达运动神经元数 / 每肢 32 个")
    panel(b,"b","偏置改变后各运动池的尖峰差")
    category_y(b,labels)
    colors=(BLUE,TEAL,RUST)
    symbols=("o","s","^")
    rows=[]
    for i,key in enumerate(targets):
        for j,variant in enumerate(variants):
            for repeat,seed in enumerate(seeds):
                r=pairs[variant,seed,key]
                difference=int(r["spikes_250"])-int(r["spikes_185"])
                if (i or j) and (difference or r["same_events"]!="True" or int(r["unmatched_spikes"])!=0):
                    raise ValueError("event mismatch in a negative control")
                rows.append([variant,seed,key,*[r[k] for k in ("reachable_n","spikes_185","spikes_250")],
                             difference,r["same_events"],r["unmatched_spikes"]])
                b.plot(difference,i+(j-1)*.308+(repeat-1)*.095,marker=symbols[j],ms=2.5,
                       mew=.45,mfc="white" if j else BLUE,mec=colors[j])
    b.set_xlim(-2,27)
    b.set_xticks([0,5,10,15,20,25])
    xlab(b,"配对尖峰数差 (250 pA 减 185 pA)")
    handles=[Line2D([],[],marker=m,mfc="white" if i else BLUE,mec=colors[i],ls="",ms=3.6)
             for i,m in enumerate(symbols)]
    b.legend(handles,["原图","断开 Lat 至 VL","断开皮层至脊髓"],loc="lower right",
             prop=FontProperties(fname=CN.get_file(),size=6.4),handletextpad=.35,handlelength=1)
    write(folder/"paired.csv",["graph","seed","limb","reachable","low","high","delta","same_events","unmatched"],rows)
    text(fig,.046,.136,"a   沿全部非零受体边逐细胞遍历。只有左前肢伸出和屈曲池可达，共 16 个单元。")
    text(fig,.046,.085,"b   同一图、同一种子只改外侧核偏置。每组三点纵向微移，断路后所有运动池的逐事件记录相同。")
    text(fig,.046,.036,"零差异仅限已测指令与时窗。当前没有后足步态、平衡或干预效应的模型验证。")
    return fig,sources


def svg(fig, path):
    """Retain text, with the two OFL subsets available to standalone SVG viewers."""
    buf = io.StringIO()
    fig.savefig(buf, format="svg", metadata={"Date":None})
    styles = []
    for face, weight in ((CN,400),(BOLD,700)):
        payload = base64.b64encode(Path(face.get_file()).read_bytes()).decode()
        styles.append(f"@font-face {{font-family:'{FAMILY}'; font-weight:{weight}; "
                      f"src:url(data:font/ttf;base64,{payload}) format('truetype');}}")
    css = '<style type="text/css">'+''.join(styles)+'</style>'
    with path.open("x",encoding="utf-8") as f:
        f.write(buf.getvalue().replace("<defs>", "<defs>"+css, 1))


def draw(folder,name):
    fig,inputs={"beam":beam,"clock":clock,"motor":motor}[name](folder)
    fig.canvas.draw()
    require_matplotlib_panel_alignment(fig,json_out=folder/"alignment.json",overlay_svg=folder/"alignment.svg",
        tolerance_pt=1.5,gutter_tolerance_pt=1.5,require_panel_labels=True,strict=True)
    svg(fig,folder/(name+".svg"))
    fig.savefig(folder/(name+".pdf"),metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(folder/(name+".png"),dpi=600)
    fig.savefig(folder/(name+".tiff"),dpi=600,pil_kwargs={"compression":"tiff_lzw"})
    fig.savefig(folder/"preview.png",dpi=300)
    plt.close(fig)
    save(folder/"receipt.json",dict(context(__file__,G/"figure_protocol.md",*inputs),
          figure=name,classification="retrospective synthetic engineering diagnostic",
          matplotlib=matplotlib.__version__,width_mm=183,
          alignment_code_sha256=hash_file(audit_panel_alignment.__file__),
          font_sha256={Path(k).name:hash_file(k) for k in (CN.get_file(),BOLD.get_file())}))
    index(folder)


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--figure",required=True,choices=["beam","clock","motor"])
    args=p.parse_args()
    draw(fresh(args.output),args.figure)
