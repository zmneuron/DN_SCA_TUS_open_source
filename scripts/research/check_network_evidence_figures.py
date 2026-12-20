"""Check finished SVG coordinates independently of the code used to draw them."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

from PIL import Image,ImageChops
from scripts.research.network_artifacts import ROOT,RESEARCH,context,index,fresh,hash_file,save
from scripts.research.network_rescore import verify_inputs

U = RESEARCH/"cycle_13"
PLATES = {
    "entry": ("02","2229dda5970558612aecb0d5b48a84bae57fea941558e072078abc1a14597ee0"),
    "relay": ("02","0ac1cf230e428c23abbdd3b346beaa8ece3e45e994df5398078fd2d3b1036838"),
    "support": ("01","27dea06213856594703349c934a1397659333bc9824f1877e68419481f669e9b"),
    "io": ("02","15a25cacb6f88ca21680de985b218b278e16d2e4204bb3424cc46ad49867f9b1"),
    "routes": ("02","4e2342c9f8ccf0767b7c82351f73b1afe04ba5d7c92cd03fe74ddb5ca59ee8b5"),
}
COLORS = ("#21659d","#b3472b","#007565","#6a5190","#ccdae1","#49616f")
GRID = ["欧 0.100","欧 0.050","欧 0.025","指 0.100","指 0.050","指 0.025"]
TOL = .00001


def check(ok,detail):
    if not ok:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_bytes())


def expect(name, tables):
    # (tick labels, horizontal dot or bar values, colour index, row or grouped column).
    def item(row,color,x):
        return row,color,float(x)
    if name=="entry":
        ts=tables["conditions"]
        labels=["0.100 ms","0.050 ms","0.025 ms"]
        order=["H_sham","D_sham","H_TUS","D_TUS"]
        for metric in ("all","lat"):
            yield labels,[item(labels.index(f'{float(r["dt_ms"]):.3f} ms'),order.index(r["condition"])//2,r[metric])
                          for r in ts]
        yield ["正权重","源有发放","正释放","正到达"],[
            item(i,2*j,r[k]) for i,k in enumerate(("positive_weight","source_spiking_paths",
                "released_by_stop_paths","active_paths")) for j,r in enumerate(tables["pathways"])]
        yield ["20 ms","5 s"],[item(j,2*j,r["used_edges"]) for j,cat in enumerate(("entry_full","intact_5s"))
                                for r in tables["address_use"] if r["category"]==cat]
    elif name=="relay":
        labels=["19 欧 .100 *","19 欧 .050","19 欧 .025","19 指 .100","19 指 .050","19 指 .025",
                "20 欧 .100","21 欧 .100"]
        rows={(int(r["order"]),r["population"],r["route"]):r for r in tables["relays"]}
        for pop in ("PC_L","Lat_E_L"):
            points=[]
            for j in range(8):
                e,i=[int(rows[j,pop,route]["spikes"]) for route in ("E","I")]
                points.extend([item(j,0,e),item(j,1,i),item(j,2,e-i)])
            yield labels,points
        yield labels,[item(j,2+k,rows[j,pop,"I"]["up"]) for j in range(8) for k,pop in
                         enumerate(("PC_L","Lat_E_L"))]
        yield labels,[item(j,k,1000*float(rows[j,"PC_L",route]["isi_cv"])) for j in range(8)
                      for k,route in enumerate(("E","I"))]
    elif name=="support":
        counts=Counter(r["stratum"] for r in tables["support"])
        bands=["band3_10","band11_30","ge31"]
        yield ["0–2 峰","3–10 峰","11–30 峰","31 峰及以上"],[
            item(j,c,counts[k]) for j,(c,k) in enumerate(zip((4,0,1,2),["below3"]+bands))]
        for i,metric in enumerate(("isi_cv","cv2","isi_cv")):
            selected=(["ge3","ge11","ge31"] if i<2 else bands)
            yield GRID,[item(int(r["grid"]),selected.index(r["subset"]),
                             float(r["UU"])-float(r["UD"])-float(r["DU"])+float(r["DD"]))
                        for r in tables["interactions"] if r["metric"]==metric and r["subset"] in selected]
    elif name=="io":
        distributions=[Counter(int(r[k]) for r in tables["candidates"]) for k in
                       ("counts_only","plus_peak","combined")]
        yield ["只用计数","加入峰值和","再加其他档"],[item(i,i,d[1]) for i,d in enumerate(distributions)]
        cols=sorted(set().union(*distributions))
        yield list(map(str,cols)),[item(j,i,d[k]) for i,d in enumerate(distributions) for j,k in enumerate(cols)]
        types=["different_deliveries","same_source_no_change","both_silent","one_silent","both_spiked"]
        lookup={r["category"]:int(r["pc_pairs"]) for r in tables["classes"]}
        yield ["不同投递","同一个源","两源沉默","一源沉默","两源均发放"],[
            item(j,c,lookup[k]) for j,(c,k) in enumerate(zip((5,4,2,2,2),types))]
        yield GRID,[item(int(r["grid"]),["DD","UD","DU","UU"].index(r["state"]),r["first_ms"])
                    for r in tables["first"]]
    else:
        data=tables["route_pairs"]
        pops=["IO_L","PC_L","Lat_E_L"]
        for key in ("same_count_different_events","membership_changed"):
            yield ["下橄榄核","浦肯野群","外侧核兴奋"],[
                item(i,j,sum(int(r[key]) for r in data if r["population"]==pop and r["start"]==start))
                for i,pop in enumerate(pops) for j,start in enumerate(("2000","2500"))]
        yield ["直接减假刺激","靶外减假刺激"],[
            item(["direct","off_focus"].index(r["right"]),k+2,1000*float(r[metric]))
            for r in data if r["population"]=="Lat_E_L" and r["flip"]=="1"
            for k,metric in enumerate(("delta_cv","common_cv"))]
        order=["same_product","carrier_only","zero_pressure","zero_gain","off_focus_io"]
        counts=Counter(r["right"] for r in tables["equivalent"] if r["identical"]=="True")
        yield ["压力与增益乘积相同","仅换载频","零压力与假刺激","零增益与假刺激","同投 IO 的两路"],[
            item(j,2,counts[k]) for j,k in enumerate(order)]


def path_points(path):
    nums=list(map(float,re.findall(r"[-+]?[0-9]+(?:\.[0-9]+)?",path.attrib["d"])))
    check(len(nums)==8 and path.attrib["d"].strip().endswith("z"),"not rectangular")
    return nums[::2],nums[1::2]


def ticks(ax,d):
    nodes=[k for child in ax for k in child if k.get("id","").startswith(d+"tick_")]
    return [k.find(".//{*}text").text for k in nodes],nodes


def color(node, field):
    style=dict(item.strip().split(": ") for item in node.attrib["style"].split(";"))
    return COLORS.index(style.get(field) or style["fill"])


def measure(ax,descriptor,vertical):
    labels,expected=descriptor
    letters,marks=ticks(ax,"x" if vertical else "y")
    check(letters==labels,("categorical ticks",letters,labels))
    scale="y" if vertical else "x"
    numeric,refs=ticks(ax,scale)
    values=list(map(lambda s:float(s.replace("−","-")),numeric))
    coords=[float(n.find(".//{*}use").attrib[scale]) for n in refs]
    slope=(coords[-1]-coords[0])/(values[-1]-values[0])
    check((slope<0)==vertical,"unexpected axis orientation")
    def position(x):
        return coords[0]+(x-values[0])*slope
    check(max(abs(position(x)-y) for x,y in zip(values,coords))<=TOL,"nonlinear ticks")
    observed=[]
    xs,ys=path_points(ax[0].find("{*}path"))
    low,high=min(ys),max(ys)
    for artist in ax:
        points=[]
        if artist.get("id","").startswith("line2d_"):
            for marker in artist.findall(".//{*}use"):
                points.append((color(marker,"stroke"),float(marker.get("x")),float(marker.get("y"))))
        if artist.get("id","").startswith("patch_"):
            path=artist.find("{*}path")
            if path.get("clip-path"):
                x,y=path_points(path)
                c=color(path,"fill")
                if vertical:
                    columns=[float(t.find(".//{*}use").get("x")) for t in marks]
                    center=(max(x)+min(x))/2.
                    j=min(range(len(columns)),key=lambda i:abs(columns[i]-center))
                    delta=(center-columns[j])/(columns[1]-columns[0])
                    check(abs(delta-.255*(c-1))<=TOL and abs(max(y)-position(0))<=TOL,"grouped bar")
                    observed.append((j,c,min(y)))
                else:
                    check(abs(min(x)-position(0))<=TOL,"nonzero origin")
                    points.append((c,max(x),(max(y)+min(y))/2.))
        for c,x,y in points:
            j=int((y-low)*len(labels)/(high-low))
            check(low<y<high and min(xs)<=x<=max(xs),"point outside chart")
            observed.append((j,c,x))
    check(len(observed)==len(expected),"missing or extra data point")
    residuals=[]
    for (i,col,x),(j,c,v) in zip(sorted(observed),sorted(expected)):
        check((i,col)==(j,c),("data assignment",i,col,j,c))
        residuals.append(abs(x-position(v)))
    check(max(residuals)<=TOL,("SVG coordinate mismatch",max(residuals)))
    return {"marks":len(observed),"max_error_pt":max(residuals)}

def faults(svg,tables):
    result={}
    for kind in ("row","x","missing","color","bar","table"):
        xml=deepcopy(svg)
        ts=deepcopy(tables)
        panel=3 if kind=="bar" else 1
        ax=xml.find(f".//*[@id='axes_{panel}']")
        targets=[(parent,n) for artist in ax if artist.get("id","").startswith("line2d_")
                 for parent in artist.findall("{*}g") for n in parent.findall("{*}use")]
        if kind=="bar":
            node=next(p for artist in ax for p in artist.findall("{*}path") if p.get("clip-path"))
            x,_=path_points(node)
            node.set("d",node.get("d").replace(str(x[1]),str(x[1]+1)))
        else:
            parent,node=targets[0]
            if kind=="row":
                node.set("y",str(float(node.get("y"))+30.))
            if kind=="x":
                node.set("x",str(float(node.get("x"))+.5))
            if kind=="missing":
                parent.remove(node)
            if kind=="color":
                node.set("style",node.get("style").replace(COLORS[0],COLORS[2]))
            if kind=="table":
                ts["conditions"][0]["all"]="1547"
        try:
            measure(ax,list(expect("entry",ts))[panel-1],False)
        except ValueError as exc:
            result[kind]=str(exc)
        else:
            raise RuntimeError(f"undetected {kind}")
    return result


def metadata(base,name,version):
    receipt=read(base/"receipt.json")
    check(receipt["figure"]==name and receipt["animal_count"]==0 and not receipt["pressure_calibrated"]
          and not receipt["biological_validation"] and not receipt["simulations_executed"],"domain")
    input_counts={}
    for path,expected in receipt["source_sha256"].items():
        blob=subprocess.check_output(["git","show",receipt["git_base"]+":"+path],cwd=ROOT)
        check(sha256(blob).hexdigest()==expected,path)
        if path.endswith("/sha256.json"):
            input_counts[path]=verify_inputs((ROOT/path).parent,expected)
    align=read(base/"alignment.json")
    qa=U/("figure_qa_"+version)
    col=read(qa/(name+"-collision.json"))
    font=read(qa/(name+"-text.json"))
    archive=U/("glyphs_"+version)
    glyphs=read(archive/"receipt.json")
    pdf=base/(name+".pdf")
    ink=glyphs["records"][pdf.relative_to(RESEARCH).as_posix()]
    check(align["verdict"]==col["verdict"]=="PASS" and
          align["tolerances"]=={"alignment_pt":1.5,"gutter_pt":1.5}
          and font["minimum_found_pt"]>=5 and font["auditable"] and not font["below_minimum_count"]
          and ink["passed"] and ink["empty_boxes"]==0 and ink["min_pt"]>=5 and
          abs(ink["width_mm"]-183)<.001 and all(f["header"] for f in ink["embedded_fonts"]) and
          ink["source_sha256"]==hash_file(pdf) and (archive/ink["proof"]).is_file(),"QA status")
    with Image.open(base/(name+".png")) as png, Image.open(base/(name+".tiff")) as tiff:
        for img in (png,tiff):
            check(img.size==(int(183/25.4*600),int(164/25.4*600)) and
                  all(abs(float(x)-600)<.01 for x in img.info["dpi"]),"raster resolution")
        check(not ImageChops.difference(png.convert("RGB"),tiff.convert("RGB")).getbbox(),"TIFF/PNG disagreement")
    if version!="01":
        for p in base.glob("*.csv"):
            check(p.read_bytes()==(U/"figures_01"/name/p.name).read_bytes(),"derived table changed")
    return dict(source_blobs=len(receipt["source_sha256"]),input_files=input_counts,
                glyph_count=ink["cjk_characters"],minimum_pt=ink["min_pt"],svg_text=ink["svg_text_runs"],
                comparisons=align["summary"]["comparisons"],dpi=600),[qa/(name+"-collision.json"),
                qa/(name+"-text.json"),archive/"receipt.json",archive/ink["proof"]]


def main(out):
    inputs=[]
    records={}
    for name,(version,digest) in PLATES.items():
        base=U/("figures_"+version)/name
        verify_inputs(base,digest)
        inputs.append(base/"sha256.json")
        record,refs=metadata(base,name,version)
        inputs.extend(refs)
        svg=ET.parse(base/(name+".svg"))
        check(len(svg.findall(".//{*}text"))==record["svg_text"]>0,"SVG text lost")
        tables={}
        for path in base.glob("*.csv"):
            with path.open(encoding="utf8",newline="") as f:
                tables[path.stem]=list(csv.DictReader(f))
        panels={}
        for i,desc in enumerate(expect(name,tables),1):
            ax=svg.find(f".//*[@id='axes_{i}']")
            panels[chr(96+i)]=measure(ax,desc,name=="io" and i==2)
        check(len(panels)==4,"incomplete plate")
        if name=="entry":
            rejected=faults(svg,tables)
        record.update(panels=panels,files_sha256=digest,folder=base.relative_to(RESEARCH).as_posix())
        records[name]=record
        print(name,panels,flush=True)
    count=sum(p["marks"] for v in records.values() for p in v["panels"].values())
    print("marks",count,"rejected",rejected)
    save(out/"receipt.json",dict(context(__file__,U/"vector_protocol.md",*inputs),plates=records,
         marks=count,tolerance_pt=TOL,rejected=rejected,simulations_executed=0,
         scope="Data marks in embedded SVG coordinates and discretized chart rows. PDF QA separate.",
         measurement_accuracy_verified=False))
    index(out)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    main(fresh(parser.parse_args().output))
