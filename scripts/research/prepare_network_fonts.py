"""Make small static TrueType fonts for the Chinese diagnostic plates. SIL OFL 1.1."""
import argparse
from pathlib import Path

import fontTools
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from scripts.research.network_artifacts import fresh, save, index, hash_file

URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssc/"
FILE_SHA = "a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da"
OFL_SHA = "1c05c68c34f9708415aada51f17e1b0092d2cea709bf4a94cd38114f9e73d7d9"


def prepare(source, dest, scripts=None):
    font = source/"NotoSansSC.ttf"
    license_path = source/"OFL.txt"
    if hash_file(font) != FILE_SHA or hash_file(license_path) != OFL_SHA:
        raise ValueError("verify the specified upstream font and license")
    if scripts is None:
        scripts = [Path(__file__).with_name("plot_network_"+s+".py") for s in ("boundaries","integrators","detection")]
    chars = set(range(32,127)) | {ord(c) for c in "–—±×μΩα→−"}
    for script in scripts:
        chars.update(ord(c) for c in script.read_text(encoding="utf8") if ord(c)>127)
    base = TTFont(font,recalcTimestamp=False)
    if "glyf" not in base or chars.difference(base.getBestCmap()):
        raise ValueError("missing TrueType outlines or required glyphs")
    options=subset.Options()
    options.name_IDs=["*"]
    options.name_languages=["*"]
    cut=subset.Subsetter(options)
    cut.populate(unicodes=chars)
    cut.subset(base)
    for weight,name in ((400,"Regular"),(700,"Bold")):
        face=instantiateVariableFont(base, {"wght":weight}, inplace=False, updateFontNames=True)
        family = "Network Plot SC"
        postscript = "NetworkPlotSC-"+name
        labels = {1:family,2:name,3:postscript,4:family+" "+name,6:postscript,16:family,17:name}
        names=face["name"]
        for id,value in labels.items():
            names.removeNames(nameID=id)
            names.setName(value,id,3,1,0x409)
        face.recalcTimestamp=False
        face.save(dest/(name+".ttf"))
    with (dest/"OFL.txt").open("xb") as f:
        f.write(license_path.read_bytes())
    save(dest/"source.json",dict(license="SIL Open Font License 1.1", family="Network Plot SC",
        source_family="Noto Sans SC", source_url=URL+"NotoSansSC%5Bwght%5D.ttf", license_url=URL+"OFL.txt",
        original_sha256=FILE_SHA, license_sha256=OFL_SHA, change="static 400/700 TrueType subsets, renamed",
        fonttools=fontTools.__version__, characters="".join(map(chr,sorted(chars))),
        code={s.name:hash_file(s) for s in [Path(__file__), *scripts]}))
    index(dest)
    print("characters",len(chars))


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--script",type=Path,action="append",help="Limit font coverage to one or more plot scripts")
    args=cli.parse_args()
    prepare(args.source,fresh(args.output),args.script)
