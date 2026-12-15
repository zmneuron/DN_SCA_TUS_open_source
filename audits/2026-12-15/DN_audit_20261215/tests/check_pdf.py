"""Report release check. Needs PyMuPDF. Re-render inspection pages only when asked."""
from pathlib import Path
import json,pymupdf,difflib,re,sys
A=Path(__file__).resolve().parents[1]
def norm(txt):return re.sub(r'\s+','',txt)
report=pymupdf.open(A/'独立科研审查报告.pdf')
browser=json.loads((A/'record/browser_qa.json').read_text())
assert len(report)==len(browser['metrics'])==6
details=[]
for i,(page,m) in enumerate(zip(report,browser['metrics']),1):
    text=page.get_text(); p=norm(text)
    assert '独立科研审查' in p and p.endswith('0%d/06'%i)
    assert '�' not in p and '□' not in p
    assert 594<page.rect.width<596 and 841<page.rect.height<843
    expect=norm(m['body'])
    changes=[]
    for tag,a,b,c,d in difflib.SequenceMatcher(None,expect,p,autojunk=False).get_opcodes():
        if tag=='equal':continue
        assert tag=='insert' and (c==0 or d==len(p) or p[c:d] in {'1.','2.','3.'}),(i,expect[a:b],p[c:d])
        changes.append(p[c:d])
    box=pymupdf.Rect()
    for block in page.get_text('blocks'):
        box|=pymupdf.Rect(block[:4])
    assert page.rect.contains(box)
    assert m['bottom']<m['foot'] and m['overW']==0
    assert all(a.get('uri','').startswith('https://') for a in page.get_links())
    details.append(dict(page=i,chars_body=len(expect),bbox=list(box),external_links=len(page.get_links()),body_text_in_pdf=True))
    if '--preview' in sys.argv:
        dest=A/'proof';dest.mkdir(exist_ok=True)
        page.get_pixmap(matrix=pymupdf.Matrix(1.28,1.28),alpha=False).save(dest/f'p{i}.png')
assert sum(r['external_links'] for r in details)==5
print(json.dumps(dict(pages=details,toc=len(report.get_toc()),library=pymupdf.__version__),ensure_ascii=False,indent=2))
