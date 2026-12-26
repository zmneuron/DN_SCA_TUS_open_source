"""Display both archived EX schedules, both windows, and both spike support definitions."""
from __future__ import annotations

import argparse
import itertools
from pathlib import Path
import warnings

import audit_panel_alignment
from matplotlib.font_manager import FontProperties

from scripts.research import plot_network_boundaries as plate
from scripts.research import plot_network_evidence as style
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_rescore import verify_inputs
from scripts.research.network_spike_support import gid_digest, require, write_table

BASE = RESEARCH/"cycle_13"
FONT = BASE/"fixed_clock_fonts_01"
OLD = BASE/"route_grid_check_01"
NEW = BASE/"fixed_clock_check_01"
PINS = {OLD:"7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9",
        NEW:"bbd5fba96b8a81092048df425672de66bf56608b8763521a103a836b6e87e6ad"}
GRIDS = list(itertools.product(("euler","exponential_midpoint"),(100,50,25)))
STYLES = (("full","neural"),("full","fixed100"),("suffix","neural"),("suffix","fixed100"))


def rows(folder, name, fields):
    result = plate.table(folder/(name+".csv"))
    keys = {tuple(r[k] for k in fields):r for r in result}
    require(len(keys) == len(result), "duplicate "+name)
    return keys


def data(out):
    for folder,pin in PINS.items():
        verify_inputs(folder,pin)
    keys = ("solver","step_us","arm","window")
    counts = {k:rows(f,"projection",keys) for k,f in (("neural",OLD),("fixed100",NEW))}
    lat = {k:rows(f,"lat",keys) for k,f in (("neural",OLD),("fixed100",NEW))}
    table = rows(NEW,"clock_contrasts",keys+("clock",))
    roster = plate.read(NEW/"lat_gids.json")["mf"]
    require(roster["neural"] == roster["fixed100"] and len(roster["both"]) == 43, "roster")
    require(set(roster["both"]) == set.intersection(*(
        set(g) for clock in ("neural","fixed100") for g in roster[clock]["within"].values())), "intersection")
    support = rows(NEW,"support",("solver","step_us","arm","clock"))
    points = []
    for i,(solver,step) in enumerate(GRIDS):
        for j,(window,clock) in enumerate(STYLES):
            k = solver,str(step),"direct",window
            pair = lat[clock][k]
            sham = counts[clock][solver,str(step),"sham",window]
            for letter,field,kind,units,base in (("a","spikes","source_spikes","spikes",225),
                                                 ("b","arrived","arrived","contacts",64)):
                val = int(counts[clock][k][kind])-int(sham[kind])
                require(val == int(pair[field]), "projection difference")
                points.append(dict(panel=letter,row=i,style=j,solver=solver,step_us=step,arm="direct",
                                   window=window,clock=clock,scope="all" if letter=="a" else "projecting",
                                   cells=base,units=units,value=val,x=val))
            k = solver,str(step),"mf",window
            contrast = table[k+(clock,)]
            evidence = support[solver,str(step),"mf",clock]
            for letter,scope,token in (("c","fixed","within"),("d","both","both")):
                gids = roster["both"] if scope == "both" else roster[clock]["within"][f"{solver}_{step:03d}"]
                require(gid_digest(gids)==evidence[token+"_sha256"] and
                        len(gids)==int(evidence[token+"_n"])==int(contrast[scope+"_n"]), "support drift")
                val = float(contrast[scope+"_isi_cv"])
                verify = "fixed" if scope=="fixed" else "across"
                require(len(gids)==int(lat[clock][k][verify+"_n"]) and
                        float(lat[clock][k][verify+"_isi_cv"])==val, "MF CV")
                points.append(dict(panel=letter,row=i,style=j,solver=solver,step_us=step,arm="mf",
                                   window=window,clock=clock,scope=scope,cells=len(gids),
                                   units="ISI CV",value=val,x=1000*val))
    require(len(points)==96,"figure coverage")
    write_table(out/"points.csv",points)
    return points


def draw(points):
    fig,axes = plate.page(199,2,"固定外加事件时刻后，哪些配对差仍会反向？",
        "合成输入减假刺激   /   左侧外侧核兴奋群   ·   计算种子 20261219   ·   动物数为 0")
    fig.subplots_adjust(left=.159,right=.967,top=.803,bottom=.203,wspace=.475,hspace=.56)
    for j,(pos,label) in enumerate(zip((.079,.301,.539,.760),
             ("全窗  随积分步","全窗  固定 100 μs","尾窗  随积分步","尾窗  固定 100 μs"))):
        style.label(fig,pos,.855,style.MARKERS[j],style.COLORS[j],label)
    spec = (("a","直接输入   /   225 个单元",(-10,30),[-10,0,10,20,30],"尖峰数差"),
            ("b","直接输入   /   外侧核至右侧 VL",(-20,160),[-20,0,40,80,120,160],"到达的正权接触数差"),
            ("c","MF 输入   /   各设置内两窗共同单元",(-14,8),[-12,-8,-4,0,4,8],"ISI CV 差 × 1000"),
            ("d","MF 输入   /   两时钟及六格共同单元",(-14,8),[-12,-8,-4,0,4,8],"ISI CV 差 × 1000"))
    for ax,(letter,title,limits,ticks,caption) in zip(axes,spec):
        plate.panel(ax,letter,title)
        marks = [r for r in points if r["panel"]==letter]
        labels = []
        for i,(method,us) in enumerate(GRIDS):
            n, = {r["cells"] for r in marks if r["row"]==i}
            label = ("欧" if method=="euler" else "指")+f" {us}"
            labels.append(label+(f"   n={n}" if letter in "cd" else ""))
        style.row_axis(ax,labels,limits,ticks,caption,True)
        for i in range(5):
            ax.axhline(i+.5,c="#DFE8EC",lw=.4,zorder=0)
        for p in marks:
            j = p["style"]
            y = p["row"]+(j-1.5)*.22
            x0,y0 = ax.transAxes.inverted().transform(ax.transData.transform((p["x"],y)))
            # Bound the 2.85 pt markers, including the miter stroke of the diamond.
            margin = min(min(x0,1-x0)*ax.bbox.width,min(y0,1-y0)*ax.bbox.height)*72/fig.dpi
            require(margin>2.55, f"point clipped or too close to edge on panel {letter}: {p}")
            style.dot(ax,p["x"],y,j,2.85)
    plate.text(fig,.046,.120,"欧为欧拉，指为指数中点，行内数字为积分步长 (μs)。100 μs 的两种排程共用同一记录。",6.6,color=plate.INK)
    plate.text(fig,.046,.090,"全窗 (2000, 2180] ms，尾窗 (2120.5, 2180] ms。接触到达按左闭右开计，两个细步欧拉假刺激仅有历史尖峰。",6.55)
    plate.text(fig,.046,.060,"MF 为苔藓纤维输入。n 为双方均至少 3 峰的单元数。各格内 CV 差均由正转负，统一到 43 个单元后有两格未反向。",6.55)
    return fig


def main(out, font_pin):
    verify_inputs(FONT,font_pin)
    for name,file,weight in (("CN","Regular.ttf","normal"),("BOLD","Bold.ttf","bold")):
        setattr(plate,name,FontProperties(fname=str(FONT/file),family=plate.FAMILY,weight=weight))
    warnings.filterwarnings("error",message="Glyph .* missing from .*font.*")
    plate.matplotlib.rcParams["svg.hashsalt"]="network-physical-clock-thirteen"
    points = data(out)
    fig = draw(points)
    fig.canvas.draw()
    audit_panel_alignment.require_matplotlib_panel_alignment(fig,json_out=out/"alignment.json",
        overlay_svg=out/"alignment.svg",tolerance_pt=1.5,gutter_tolerance_pt=1.5,
        require_panel_labels=True,strict=True)
    plate.svg(fig,out/"clock.svg")
    fig.savefig(out/"clock.pdf",metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(out/"clock.png",dpi=600)
    fig.savefig(out/"clock.tiff",dpi=600,pil_kwargs={"compression":"tiff_lzw"})
    fig.savefig(out/"preview.png",dpi=300)
    plate.plt.close(fig)
    inputs = (OLD/"projection.csv",NEW/"projection.csv",OLD/"lat.csv",NEW/"lat.csv",
              NEW/"lat_gids.json",NEW/"support.csv",NEW/"clock_contrasts.csv",FONT/"sha256.json",
              BASE/"fixed_clock_figure_protocol.md")
    save(out/"receipt.json",dict(context(__file__,plate.__file__,style.__file__,
         Path(verify_inputs.__code__.co_filename),Path(write_table.__code__.co_filename),*inputs),
         source_pins={p.name:v for p,v in PINS.items()},width_mm=183,height_mm=199,points=len(points),
         alignment_sha256=hash_file(audit_panel_alignment.__file__),matplotlib=plate.matplotlib.__version__,
         classification="retrospective engineering figure",new_simulations=0,pressure_calibrated=False))
    index(out)
    print("paired data points",len(points),out)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--font-pin",required=True)
    args = cli.parse_args()
    main(fresh(args.output),args.font_pin)
