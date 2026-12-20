"""Five quantitative engineering diagnostics from fixed archived arrays and event files."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path
import warnings

import audit_panel_alignment
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
import numpy as np

from scripts.research import network_figure_tables as data
from scripts.research import plot_network_boundaries as plate
from scripts.research.network_artifacts import context, fresh, hash_file, index, save
from scripts.research.network_rescore import verify_inputs
from scripts.research.plot_network_boundaries import (
    BLUE, INK, LINE, MUTED, RUST, TEAL, category_y, panel, text, xlab, ylab,
)

U = data.U
FONT_DIR = U/"fonts_01"
GRID_LABELS = ("欧 0.100", "欧 0.050", "欧 0.025", "指 0.100", "指 0.050", "指 0.025")
COLORS = (BLUE, RUST, TEAL, "#6A5190")
MARKERS = ("o","s","^","D")


def setup():
    verify_inputs(FONT_DIR,"74953285018c171c7f572550e39de6762ce0543710b47438546e87a967aeb0cc")
    for attr,file,weight in (("CN","Regular.ttf","normal"), ("BOLD","Bold.ttf","bold")):
        face = FontProperties(fname=str(FONT_DIR/file),family=plate.FAMILY,weight=weight)
        setattr(plate,attr,face)
    plate.matplotlib.rcParams["svg.hashsalt"]="network-audit-evidence-thirteen"
    warnings.filterwarnings("error",message="Glyph .* missing from .*font.*")


def layout(title,subtitle):
    fig,axes = plate.page(164,2,title,subtitle)
    fig.subplots_adjust(left=.139,right=.965,top=.795,bottom=.213,wspace=.415,hspace=.77)
    return fig,axes


def label(fig,x,y,marker,color,name,filled=True):
    fig.add_artist(Line2D([x],[y],marker=marker,mec=color,mfc=color if filled else "white",
                   ms=4,lw=0,transform=fig.transFigure))
    text(fig,x+.014,y,name,6.5,color=INK)


def footer(fig,*strings):
    for j,s in enumerate(strings):
        text(fig,.046,.108-.033*j,s,6.45,color=INK if j==0 else MUTED)


def row_axis(ax,labels,bounds,ticks,caption,zero=False):
    category_y(ax,labels)
    ax.set_xticks(ticks)
    ax.set_xlim(*bounds)
    if zero:
        ax.axvline(0,lw=.72,color="#93AAB5",ls="--",zorder=0)
    xlab(ax,caption)


def dot(ax,x,y,k,size=4,filled=True):
    ax.plot(x,y,marker=MARKERS[k],ls="",mfc=COLORS[k] if filled else "white",
            mec=COLORS[k],mew=.7,ms=size,zorder=3)


def number(ax,x,y,v,align="left",c=INK):
    ax.text(x,y,str(v),ha=align,va="center",fontsize=6.35,color=c)


def entry(record):
    pts,paths,usage = record
    fig,(a,b,c,d)=layout("同一张网络图下的四条件输出与实际投递",
        "工程复核   /   2,576 个单元，50 条通路   ·   疾病参数保持中性   ·   动物数为 0")
    label(fig,.139,.858,"o",BLUE,"H_sham 与 D_sham 重合")
    label(fig,.419,.858,"s",RUST,"H_TUS 与 D_TUS 重合")
    text(fig,.704,.858,"a、b   种子 20261219",6.5)
    for ax,letter,pop,title,limits,ticks in (
            (a,"a","all","全网   /   2,576 个单元",(1536,1553),[1536,1540,1544,1548,1552]),
            (b,"b","lat","外侧核兴奋群   /   225 个单元",(124,129),list(range(124,130)))):
        panel(ax,letter,title)
        values = data.unique(pts,lambda r:(r["dt_ms"],r["condition"]))
        row_axis(ax,["0.100 ms","0.050 ms","0.025 ms"],limits,ticks,"20 ms 内的尖峰数")
        for j,h in enumerate(data.DT):
            x,y = [values[h,"H_"+stim][pop] for stim in ("sham","TUS")]
            ax.plot([x,y],[j,j],lw=.8,c=LINE)
            for k,key in enumerate(("sham","TUS")):
                for group,size in (("H",4.7),("D",2.1)):
                    dot(ax,values[h,group+"_"+key][pop],j,k,size,group=="D")
            span=limits[1]-limits[0]
            number(ax,x-span*.042,j,x,"right",BLUE)
            number(ax,y+span*.042,j,y,c=RUST)
    panel(c,"c","从正权重到实际到达的通路数")
    row_axis(c,["正权重","源有发放","正释放","正到达"],(0,56),[0,10,20,30,40,50],"通路数 / 50")
    for j,k in enumerate(("positive_weight","source_spiking_paths","released_by_stop_paths","active_paths")):
        for q,row in enumerate(paths):
            y = j+(q-.5)*.36
            c.barh(y,row[k],height=.27,color=(BLUE,TEAL)[q],linewidth=0)
            number(c,row[k]+1.4,y,row[k])
    panel(d,"d","发生过正接触的地址数")
    row_axis(d,["20 ms","5 s"],(0,74500),[0,20000,40000,60000],"使用的地址数 / 70,876")
    for j,r in enumerate(paths):
        selected = [int(v["used_edges"]) for v in usage if v["category"]==r["category"]]
        offset = np.linspace(-.32,.32,len(selected))
        d.plot(selected,j+offset,"o",c=(BLUE,TEAL)[j],ms=1.55 if j==0 else 2.65,mew=0)
        v = f'{r["minimum"]:,}–{r["maximum"]:,}'
        number(d,r["minimum"]-3400 if j else r["maximum"]+3400,j,v,"right" if j else "left")
    label(fig,.139,.138,"s",BLUE,"c、d   20 ms 入口测试，18 档")
    label(fig,.539,.138,"s",TEAL,"5 s 历史静息，7 档")
    footer(fig,"相同驱动下，H 和 D 每个时刻及单元编号均相同。TUS 仅为合成电导输入，未作压力标定。",
           "c、d 的短窗包含 12 档常规和 6 档部分门控。每个点代表一份记录，纵向分开显示重合点。",
           "长短档案的输入、版本和计算背景均有差异，无法单独估计观察时长的影响。")
    return fig


def relay(rows):
    fig,(a,b,c,d)=layout("苔藓纤维经两类皮层中继的配对差",
        "固定图   /   每档比较打开与关闭 MF 至颗粒细胞的差值   ·   同一秒窗 (1, 2] s   ·   合成假刺激")
    label(fig,.139,.858,"o",BLUE,"E   颗粒细胞至 PC")
    label(fig,.413,.858,"s",RUST,"I   篮细胞和星形细胞至 PC")
    label(fig,.739,.858,"^",TEAL,"E 减 I")
    keys = data.unique(rows,lambda r:(r["order"],r["population"],r["route"]))
    labels = ["19 欧 .100 *","19 欧 .050","19 欧 .025","19 指 .100","19 指 .050","19 指 .025","20 欧 .100","21 欧 .100"]
    for ax,letter,title,pop,lim,ticks in (
            (a,"a","浦肯野群 PC   /   360 个单元","PC_L",(-230,740),[-200,0,200,400,600]),
            (b,"b","外侧核兴奋群   /   225 个单元","Lat_E_L",(-53,43),[-40,-20,0,20,40])):
        panel(ax,letter,title)
        row_axis(ax,labels,lim,ticks,"群体尖峰数差",True)
        for j in range(8):
            e,i=[keys[j,pop,k]["spikes"] for k in ("E","I")]
            for q,x in enumerate((e,i,e-i)):
                dot(ax,x,j+(q-1)*.306,q,3.05,j!=0)
    panel(c,"c","只开 I 出口时，发放增加的单元数")
    row_axis(c,labels,(0,65),[0,15,30,45,60],"PC 与外侧核兴奋群分别计数")
    for j in range(8):
        for q,pop in enumerate(("PC_L","Lat_E_L")):
            count = keys[j,pop,"I"]["up"]
            data.require(0<=count<65, "increase cropped")
            dot(c,count,j+(q-.5)*.35,q+2,3.5,j!=0)
    panel(d,"d","PC 的平均间隔变异系数差")
    row_axis(d,labels,(-3.15,1.25),[-3,-2,-1,0,1],"平均 ISI CV 差 × 1,000",True)
    for j in range(8):
        for q,k in enumerate(("E","I")):
            dot(d,1000*keys[j,"PC_L",k]["isi_cv"],j+(q-.5)*.30,q,3.5,j!=0)
    label(fig,.139,.138,"^",TEAL,"c   浦肯野群")
    label(fig,.335,.138,"D",COLORS[3],"c   外侧核兴奋群")
    text(fig,.575,.138,"d   E 和 I 使用相同的 360 个 PC",6.5)
    footer(fig,"行标依次为计算种子末两位、算法和步长 (ms)。种子前缀 202612，欧为 Euler，指为指数中点。",
           "* 首行空心点为旧版，仅作探索参照。每档固定旧 MF 至 PC 输入，E 与 I 分别关闭另一出口。",
           "群体同向仍可伴随单元反向。外侧核 I 在末两行由 −2 变为 +26 个尖峰，不能推断疾病或调控效应。")
    return fig

def support(record):
    results,denom = record
    fig,(a,b,c,d)=layout("共同单元的选择改变四态交换结果",
        "外侧核兴奋群   /   225 个单元，4 态 × 6 种数值设置   ·   同一种子 202612271   ·   全部为假刺激")
    label(fig,.139,.858,"o",BLUE,"b、c   至少 3 峰")
    label(fig,.38,.858,"s",RUST,"至少 11 峰")
    label(fig,.588,.858,"^",TEAL,"至少 31 峰")
    text(fig,.775,.858,"(2, 5] s",6.5)
    rows=data.unique(results,lambda r:(r["grid"],r["metric"],r["subset"]))
    panel(a,"a","按 24 档中的最低峰数分层")
    row_axis(a,["0–2 峰","3–10 峰","11–30 峰","31 峰及以上"],(0,101),[0,20,40,60,80,100],"互不重叠的单元数 / 225")
    for j,k in enumerate(("below3","band3_10","band11_30","ge31")):
        a.barh(j,denom[k],height=.55,color=(LINE,BLUE,RUST,TEAL)[j])
        number(a,denom[k]+2.8,j,denom[k])
    for ax,letter,metric,title,bounds,ticks in (
            (b,"b","isi_cv","共同分母下的 ISI CV 交互",(-.118,.258),[-.1,0,.1,.2]),
            (c,"c","cv2","共同分母下的 CV2 交互",(0,.20),[0,.05,.1,.15,.2]),
            (d,"d","isi_cv","互斥三层各自的 ISI CV 交互",(-.55,.29),[-.5,-.25,0,.25])):
        panel(ax,letter,title)
        row_axis(ax,GRID_LABELS,bounds,ticks,"交互量   UU − UD − DU + DD",letter!="c")
        subsets = data.SUBSETS[:3] if letter=="d" else ("ge3","ge11","ge31")
        for j in range(6):
            for k,sub in enumerate(subsets):
                dot(ax,rows[j,metric,sub]["interaction"],j+(k-1)*.235,k,3.7)
    label(fig,.139,.138,"o",BLUE,"d   3–10 峰")
    label(fig,.38,.138,"s",RUST,"11–30 峰")
    label(fig,.588,.138,"^",TEAL,"31 峰及以上")
    footer(fig,"b、c 的共同分母依次为 196、149、64。最低峰数少于 3 的 29 个单元无法同时估计各档 CV，保留为缺测。",
           "欧为 Euler，指为指数中点，行中步长单位为 ms。输入轴取 PC 峰值 1.1 或 0.9 nS，偏置轴取 185 或 190 pA。",
           "D 和 U 仅标记两个轴的设置。分层依据输出事后确定，不能据此识别细胞类型或治疗机制。")
    return fig


def io_sources(record):
    data_rows,classes,timing = record
    fig,(a,b,c,d)=layout("给定释放规则后，哪些橄榄核来源可以区分",
        "工程反推   /   112 个下橄榄核单元 IO，360 个浦肯野单元 PC   ·   已知其余兴奋来源与全部源尖峰")
    for j,caption in enumerate(("a、b   只用计数","加入峰值和","再加其他档")):
        label(fig,.139+.202*j,.858,"s",COLORS[j],caption)
    text(fig,.736,.858,"每个 PC 登记一个 IO 源",6.45)
    panel(a,"a","仅剩一个相容来源的 PC 数")
    row_axis(a,["只用计数","加入峰值和","再加其他档"],(0,370),[0,90,180,270,360],"唯一定位的单元数 / 360")
    keys=["counts_only","plus_peak","combined"]
    for j,k in enumerate(keys):
        num = sum(r[k]==1 for r in data_rows)
        a.barh(j,num,height=.48,color=COLORS[j])
        number(a,num+9,j,num)
    panel(b,"b","候选集大小与单元分布")
    candidates=sorted({r[k] for k in keys for r in data_rows})
    b.set_xticks(range(len(candidates)),candidates)
    b.set_yticks([0,100,200,300])
    b.set_ylim(0,355)
    for j,k in enumerate(keys):
        counts=Counter(r[k] for r in data_rows)
        b.bar(np.arange(len(candidates))+(j-1)*.255,[counts[x] for x in candidates],width=.232,color=COLORS[j])
    ylab(b,"PC 单元数")
    xlab(b,"每个 PC 的相容来源数")
    panel(c,"c","保持出入度的两两交换")
    labels=["不同投递","同一个源","两源沉默","一源沉默","两源均发放"]
    row_axis(c,labels,(0,59000),[0,15000,30000,45000],"PC 配对数 / 64,620")
    for j,k in enumerate(("different_deliveries","same_source_no_change","both_silent","one_silent","both_spiked")):
        value=classes[k]
        c.barh(j,value,height=.51,color=(MUTED,LINE,TEAL,TEAL,TEAL)[j])
        number(c,value+1450,j,f"{value:,}")
    panel(d,"d","首对交换在另一背景下的最早分歧")
    row_axis(d,GRID_LABELS,(225.95,229.88),[226,227,228,229],"首次不同正到达的时刻 (ms)")
    for r in timing:
        k=data.STATES.index(r["state"])
        dot(d,r["first_ms"],r["grid"]+(k-1.5)*.178,k,3.1)
    for j,state in enumerate(data.STATES):
        label(fig,.579+.096*j,.138,MARKERS[j],COLORS[j],state)
    text(fig,.139,.138,"c   末三类合计 16,022 对，均无正释放",6.4)
    footer(fig,"a、b   先用 24 档 [1, 2) s 的正接触，再加入同背景 4 档及另一背景 24 档。逐靶搜索未限制源出度。",
           "c   首发可用资源为零。d   交换 PC 1222 和 1224 的来源后，另一背景的 5 s 档均在 230 ms 前出现差异。",
           "欧为 Euler，指为指数中点，步长单位为 ms。两背景的计算种子、输入和时窗均发生变化。")
    return fig


def routes(record):
    observations,controls=record
    fig,(a,b,c,d)=layout("四条合成输入路线的区分与等效反例",
        "工程对照   /   假刺激、直接、感觉、靶外共 6 对，5 个计算种子   ·   不含实测压力或动物反应")
    label(fig,.139,.858,"o",BLUE,"a、b   门控窗 (2, 2.5] s")
    label(fig,.468,.858,"s",RUST,"停止后 (2.5, 3] s")
    text(fig,.744,.858,"每窗 30 对",6.5)
    for ax,letter,title,k in ((a,"a","计数相同但尖峰事件不同","same_count_different_events"),
                              (b,"b","可估计 ISI CV 的单元名单改变","membership_changed")):
        panel(ax,letter,title)
        row_axis(ax,["下橄榄核","浦肯野群","外侧核兴奋"],(-2,33),[0,5,10,15,20,25,30],"配对数 / 每窗 30 对")
        for j,pop in enumerate(("IO_L","PC_L","Lat_E_L")):
            for q,start in enumerate((2000,2500)):
                y=j+(q-.5)*.38
                count=sum(r[k] for r in observations if r["population"]==pop and r["start"]==start)
                dot(ax,count,y,q,4)
                number(ax,count+1.35,y,count)
    panel(c,"c","外侧核两次反号   /   停止后")
    row_axis(c,["直接减假刺激","靶外减假刺激"],(-9,2),[-8,-6,-4,-2,0,2],"平均 ISI CV 差 × 1,000",True)
    flipped=[r for r in observations if r["population"]=="Lat_E_L" and r["flip"]]
    data.require([(r["seed"],r["start"],r["left"],r["right"]) for r in flipped]==
                 [(20261223,2500,"sham",route) for route in ("direct","off_focus")],"flip cases")
    for j,r in enumerate(flipped):
        vals=[1000*r[k] for k in ("delta_cv","common_cv")]
        c.plot(vals,[j,j],lw=.85,c=LINE)
        for k,x in enumerate(vals):
            dot(c,x,j,k+2,4.3)
            number(c,x if k==0 else 1.03,j+(-.24 if k==0 else .24),
                   f"{x:+.3f}".replace("-","−"),"center",COLORS[k+2])
    panel(d,"d","全程事件和末梢读数一致的对照")
    row_axis(d,["压力与增益乘积相同","仅换载频","零压力与假刺激","零增益与假刺激","同投 IO 的两路"],
             (0,5.46),[0,1,2,3,4,5],"完全一致的种子数 / 5")
    for j,(l,r) in enumerate(data.CONTROL_PAIRS):
        count=sum(row["identical"] for row in controls if (row["left"],row["right"])==(l,r))
        d.barh(j,count,height=.46,color=TEAL)
    label(fig,.139,.138,"^",TEAL,"c   各自可估单元")
    label(fig,.373,.138,"D",COLORS[3],"共同单元")
    text(fig,.574,.138,"d   5 组对照 × 5 个种子",6.5)
    footer(fig,"a、b   同一计算种子内配对。IO 的 60 次比较有 48 次无共同可估 CV。名单相同也可能同时为空。",
           "c   种子 20261223。假刺激 212 个、直接和靶外各 210 个可估单元，两对共同单元分别为 209 和 210。",
           "d   直接、感觉与靶外路线的全群电导面积不同。等效对照可产生完全相同的轨迹，无法推断真实作用。")
    return fig


RENDER = {"entry":entry, "relay":relay, "support":support, "io":io_sources, "routes":routes}


def render(folder,name):
    setup()
    payload,inputs=data.BUILD[name](folder)
    fig=RENDER[name](payload)
    fig.canvas.draw()
    audit_panel_alignment.require_matplotlib_panel_alignment(
        fig,json_out=folder/"alignment.json",overlay_svg=folder/"alignment.svg",
        tolerance_pt=1.5,gutter_tolerance_pt=1.5,require_panel_labels=True,strict=True)
    plate.svg(fig,folder/(name+".svg"))
    fig.savefig(folder/(name+".pdf"),metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(folder/(name+".png"),dpi=600)
    fig.savefig(folder/(name+".tiff"),dpi=600,pil_kwargs={"compression":"tiff_lzw"})
    fig.savefig(folder/"preview.png",dpi=300)
    plate.plt.close(fig)
    save(folder/"receipt.json",dict(context(__file__,data.__file__,plate.__file__,U/"plot_protocol.md",
         Path(data.verify_inputs.__code__.co_filename),FONT_DIR/"sha256.json",*inputs),
         figure=name,classification="retrospective engineering evidence",simulations_executed=0,
         width_mm=183,matplotlib=plate.matplotlib.__version__,pressure_calibrated=False,
         source_directories={p.parent.name:hash_file(p) for p in inputs if p.name=="sha256.json"},
         alignment_code_sha256=hash_file(audit_panel_alignment.__file__),
         font_sha256={p.name:hash_file(p) for p in FONT_DIR.glob("*.ttf")}))
    index(folder)
    print(name,"rendered",folder,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--figure",choices=RENDER,required=True)
    args=parser.parse_args()
    render(fresh(args.output),args.figure)
