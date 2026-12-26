"""Read rendered SVG and both versions' original comparison tables. Do not import the plot."""
import argparse
from copy import deepcopy
import csv
from hashlib import sha256
from itertools import product
from math import sqrt
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops

from scripts.research import check_network_evidence_figures as coords
from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save
from scripts.research.network_rescore import verify_inputs
from scripts.research.network_spike_support import require, write_table

BASE = RESEARCH/"cycle_13"
OLD, NEW = BASE/"route_grid_check_01", BASE/"fixed_clock_check_01"
PINS = {OLD:"7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9",
        NEW:"bbd5fba96b8a81092048df425672de66bf56608b8763521a103a836b6e87e6ad"}
FIRST = BASE/"fixed_clock_figure_01"
FIRST_SHA = "cae45223c46e77da39f7e80d090f7e33b801456b447bbf9ba4d47d63bc8671d4"
TOL = .00001
PAIRS = tuple(product(("euler","exponential_midpoint"),("100","50","25")))
LEGEND = ("全窗  随积分步","全窗  固定 100 μs","尾窗  随积分步","尾窗  固定 100 μs")
read = coords.read


def table(folder, name):
    with (folder/(name+".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def expect(base):
    for p,digest in PINS.items():
        verify_inputs(p,digest)
    points = table(base,"points")
    require(len(points)==96 and (base/"points.csv").read_bytes()==(FIRST/"points.csv").read_bytes(),
            "different or incomplete data")
    labels, values = {}, {}
    for panel,field,units in (("a","spikes","spikes"),("b","arrived","contacts"),
                              ("c","fixed_isi_cv","ISI CV"),("d","across_isi_cv","ISI CV")):
        names = [("欧" if i<3 else "指")+" "+step for i,(_,step) in enumerate(PAIRS)]
        rows = []
        for j,source in enumerate((OLD,NEW)):
            for r in table(source,"lat"):
                if r["arm"] != ("direct" if panel in "ab" else "mf"):
                    continue
                i = PAIRS.index((r["solver"],r["step_us"]))
                c = j+(2 if r["window"]=="suffix" else 0)
                mark, = (q for q in points if q["panel"]==panel and q["row"]==str(i)
                         and q["style"]==str(c))
                value = float(r[field])
                x = value*(1000 if panel in "cd" else 1)
                n = {"a":225,"b":64,"c":int(r["fixed_n"]),"d":int(r["across_n"])}[panel]
                require(float(mark["value"])==value and float(mark["x"])==x
                        and mark["units"]==units and mark["cells"]==str(n)
                        and all(r[k]==mark[k] for k in ("solver","step_us","arm","window"))
                        and mark["clock"]==("fixed100" if j else "neural"),"CSV pairing")
                if panel in "cd":
                    if c==0:
                        names[i] += f"   n={n}"
                    else:
                        require(names[i].endswith(f"n={n}"),"denominator drift")
                rows.append((i,c,x))
        require(len(rows)==24, "coverage")
        labels[panel] = names
        values[panel] = rows
    return labels,values


def points_in(container):
    return [mark for artist in container if artist.get("id","").startswith("line2d_")
            for mark in artist.findall(".//{*}use")]


def geometry(svg, point):
    col = coords.color(point,"stroke")
    require(col==coords.color(point,"fill") and col<4,"marker color assignment")
    ref = point.get("{http://www.w3.org/1999/xlink}href")[1:]
    path = svg.find(f".//*[@id='{ref}']")
    nums = list(map(float,re.findall(r"-?\d+(?:\.\d+)?",path.get("d"))))
    xs,ys = nums[::2],nums[1::2]
    left, right = min(xs),max(xs)
    require(abs(left+right)<TOL and abs(min(ys)+max(ys))<TOL,"marker symmetry")
    kind = ("C" in path.get("d"),len(xs),abs(xs[0])<=TOL)
    wanted = [(True,25,True),(False,4,False),(False,3,True),(False,4,True)]
    require(kind==wanted[col],"wrong marker")
    style = dict(item.strip().split(": ") for item in point.get("style").split(";"))
    r = float(style.get("stroke-width","1"))/2
    y = float(point.get("y"))
    # Top of an isosceles triangle has miter length sqrt(5)*halfwidth.
    above,below = ((1,1),(1,1),(sqrt(5),1),(sqrt(2),sqrt(2)))[col]
    return col,y+min(ys)-above*r,y+max(ys)+below*r


def evaluate(svg, expected):
    labels,values = expected
    figure=svg.find(".//*[@id='figure_1']")
    texts=[el.find(".//{*}text") for el in figure if el.get("id","").startswith("text_")]
    legend=points_in(figure)
    require(len(legend)==4 and len(texts)==9, "legend size")
    for c,(point,text) in enumerate(zip(legend,texts[2:6])):
        col,_,_ = geometry(svg,point)
        require(c==col and text.text==LEGEND[c] and
                0<float(text.get("x"))-float(point.get("x"))<10 and
                abs(float(text.get("y"))-float(point.get("y")))<4,"legend mapping")
    panels,gaps = {},[]
    for number,panel in enumerate("abcd",1):
        ax=figure.find(f".//*[@id='axes_{number}']")
        panels[panel]=coords.measure(ax,(labels[panel],values[panel]),False)
        ticks,refs=coords.ticks(ax,"x")
        zero=float(refs[ticks.index("0")].find(".//{*}use").get("x"))
        dashed,=(p for p in ax.findall("./{*}g/{*}path") if "stroke-dasharray" in p.get("style",""))
        xcoords=list(map(float,re.findall(r"[-+]?[0-9]+(?:\.[0-9]+)?",dashed.get("d"))))[::2]
        require(len(xcoords)==2 and all(abs(v-zero)<=TOL for v in xcoords),"zero axis")
        marks=sorted(points_in(ax),key=lambda node:float(node.get("y")))
        for i in range(6):
            row=marks[4*i:4*i+4]
            bounds=[geometry(svg,p) for p in row]
            require([x[0] for x in bounds]==list(range(4)), "clock or window order")
            for c in (1,2,3):
                delta=abs(float(row[c-1].get("x"))-float(row[c].get("x")))
                gaps.append(dict(panel=panel,row=i,first=c-1,second=c,
                                 dx_pt=delta,y_clearance_pt=bounds[c][1]-bounds[c-1][2]))
    return panels,gaps


def faults(svg,expected):
    rejected={}
    for kind in ("clock","window","missing","offset","denominator","shape","zero","legend"):
        copy = deepcopy(svg)
        ax = copy.find(".//*[@id='axes_3']")
        first,second,third,*_ = points_in(ax)
        if kind=="clock":
            first.set("style",second.get("style"))
        elif kind=="window":
            value = third.get("y")
            third.set("y",first.get("y"))
            first.set("y",value)
        elif kind=="missing":
            parent,=(p for p in ax.iter() if first in p)
            parent.remove(first)
        elif kind=="offset":
            first.set("x",str(.01+float(first.get("x"))))
        elif kind=="denominator":
            coords.ticks(ax,"y")[1][0].find(".//{*}text").text="欧 100   n=43"
        elif kind=="shape":
            attr="{http://www.w3.org/1999/xlink}href"
            first.set(attr,second.get(attr))
        elif kind=="zero":
            p=next(p for p in ax.findall("./{*}g/{*}path") if "stroke-dasharray" in p.get("style",""))
            p.set("d","M 0 100 L 0 200")
        else:
            next(t for t in copy.findall(".//{*}text") if t.text == LEGEND[2]).text=LEGEND[3]
        try:
            evaluate(copy,expected)
        except ValueError as exc:
            rejected[kind]=str(exc)
        else:
            raise ValueError("missed "+kind)
    return rejected


def main(output, version, pin, inkpin):
    base = BASE/("fixed_clock_figure_"+version)
    qa = BASE/("fixed_clock_qa_"+version)
    ink = BASE/("fixed_clock_glyphs_"+version)
    verify_inputs(FIRST,FIRST_SHA)
    verify_inputs(base,pin)
    verify_inputs(ink,inkpin)
    receipt=read(base/"receipt.json")
    for name,digest in receipt["source_sha256"].items():
        require(sha256(subprocess.check_output(["git","show",receipt["git_base"]+":"+name],
                                             cwd=ROOT)).hexdigest()==digest,"source "+name)
    pdf=base/"clock.pdf"
    text=read(qa/"clock-text.json")
    col=read(qa/"clock-collision.json")
    align=read(base/"alignment.json")
    glyphs=read(ink/"receipt.json")["records"][pdf.relative_to(RESEARCH).as_posix()]
    require(col["verdict"]==align["verdict"]=="PASS" and col["summary"]["warn"]==0
            and align["tolerances"]==dict(gutter_pt=1.5,alignment_pt=1.5)
            and text["auditable"] and text["minimum_found_pt"]>=5 and not text["below_minimum_count"]
            and glyphs["passed"] and glyphs["empty_boxes"]==0 and glyphs["min_pt"]>=5
            and glyphs["source_sha256"]==hash_file(pdf) and (ink/glyphs["proof"]).is_file()
            and abs(glyphs["width_mm"]-183)<.001 and abs(glyphs["height_mm"]-199)<.001
            and all(f["header"] for f in glyphs["embedded_fonts"]), "PDF or text")
    with Image.open(base/"clock.png") as png, Image.open(base/"clock.tiff") as tiff:
        for image in (png,tiff):
            require(image.size==(int(183/25.4*600),int(199/25.4*600)) and
                    all(abs(v-600)<.01 for v in image.info["dpi"]), "raster resolution")
        require(not ImageChops.difference(png.convert("RGB"),tiff.convert("RGB")).getbbox(),"RGB drift")
    expected=expect(base)
    svg=ET.parse(base/"clock.svg").getroot()
    panels,gaps=evaluate(svg,expected)
    rejected=faults(svg,expected)
    minimum=min(r["y_clearance_pt"] for r in gaps)
    overlaps=sum(r["y_clearance_pt"]<=0 and r["dx_pt"]<=TOL for r in gaps)
    write_table(output/"clearance.csv",gaps)
    status=dict(accepted=minimum>0,panels=panels,tests=rejected,minimum_gap_pt=minimum,
                aligned_overlaps=overlaps,minimum_font_pt=text["minimum_found_pt"],
                cjk=glyphs["cjk_characters"],dpi=600,pixel_equal=True,
                checked_source_files=len(receipt["source_sha256"]),biological_claim=False)
    save(output/"receipt.json",dict(context(__file__,coords.__file__,base/"sha256.json",ink/"sha256.json",
         qa/"clock-text.json",qa/"clock-collision.json",BASE/"fixed_clock_figure_protocol.md"),**status))
    index(output)
    print(status)
    return int(not status["accepted"])


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--version",required=True)
    cli.add_argument("--figure-pin",required=True)
    cli.add_argument("--ink-pin",required=True)
    cli.add_argument("--output",required=True,type=Path)
    args=cli.parse_args()
    raise SystemExit(main(fresh(args.output),args.version,args.figure_pin,args.ink_pin))
