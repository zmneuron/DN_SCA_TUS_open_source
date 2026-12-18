from pathlib import Path
import pymupdf
pdf=pymupdf.open('literature/raw/dmm936pdf.pdf')
figures=pdf[4].get_images()
assert len(figures)==1
d=pdf.extract_image(figures[0][0]);print(d['ext'],d['width'],d['height'])
root=Path('results/public/dmm1')
with (root/('original.'+d['ext'])).open('xb') as f:f.write(d['image'])
with (root/'body.txt').open('x') as f:
    for i,page in enumerate(pdf):
        f.write(f'Page {i+1}\n')
        f.write(page.get_text()+'\n')
