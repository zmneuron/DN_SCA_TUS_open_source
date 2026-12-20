"""Open actual PDFs and test Chinese ink inside text boxes separately from Unicode extraction."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np
import pymupdf

from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save


def check(file, out):
    with pymupdf.open(file) as doc:
        if len(doc)!=1:
            raise ValueError("one-page plate required")
        page=doc[0]
        raster=page.get_pixmap(dpi=216, colorspace=pymupdf.csGRAY,alpha=False)
        values=np.frombuffer(raster.samples,dtype=np.uint8).reshape(raster.height,raster.width)
        spans=[s for b in page.get_text("rawdict")["blocks"] for line in b.get("lines",()) for s in line["spans"]]
        labels=[c for s in spans for c in s["chars"] if re.fullmatch("[一-鿿]",c["c"])]
        def pixels(c):
            x0,y0,x1,y1=[round(3*x) for x in c["bbox"]]
            return int(np.sum(values[max(y0,0):y1,max(x0,0):x1]<170))
        missing=[c for c in labels if pixels(c)<2]
        fonts=[dict(name=name,header=doc.extract_font(ref)[3][:4].hex()) for ref,_,_,name,*_ in page.get_fonts()]
        svg=file.with_suffix(".svg")
        num_labels=len(ET.parse(svg).findall(".//{http://www.w3.org/2000/svg}text")) if svg.exists() else 0
        proof="-".join(file.resolve().relative_to(RESEARCH).with_suffix("").parts)+".png"
        with (out/proof).open("xb") as stream:
            stream.write(page.get_pixmap(dpi=147,alpha=False).tobytes("png"))
        return dict(source_sha256=hash_file(file), min_pt=min(s["size"] for s in spans), pdf_runs=len(spans),
                    width_mm=page.rect.width*25.4/72,height_mm=page.rect.height*25.4/72,
                    cjk_characters=len(labels), empty_boxes=len(missing), examples=missing[:6],
                    embedded_fonts=fonts, svg_text_runs=num_labels, proof=proof,
                    passed=bool(labels) and not missing and num_labels>0 and min(s["size"] for s in spans)>=5)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--historical",action="append",type=Path,default=[])
    p.add_argument("--current",action="append",type=Path,required=True)
    args=p.parse_args()
    out=fresh(args.output)
    paths=args.historical+args.current
    records={}
    failures=[]
    for path in paths:
        name=path.resolve().relative_to(RESEARCH).as_posix()
        row=check(path,out)
        row["historical"]=path in args.historical
        records[name]=row
        if not row["historical"] and not row["passed"]:
            failures.append(name)
        print(name, row["cjk_characters"],row["empty_boxes"],row["passed"])
    save(out/"receipt.json",dict(context(__file__,*paths),pymupdf=pymupdf.__version__,
                    check="each Han character has at least two pixels darker than 170/255 at 216 dpi",
                    limit="Ink coverage cannot prove character identity. Visual review also required.",
                    records=records, failed_current=failures))
    index(out)
    if failures:
        raise SystemExit("review current rendered PDFs")


if __name__=="__main__":
    main()
