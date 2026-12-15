"""Index downloaded primary sources; duplicate captures are not independent studies. Run with lxml."""
import hashlib, re,csv,sys
from lxml import html,etree
from pathlib import Path
P=Path(__file__).resolve().parents[1]/'literature'
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def val(root,path):return ' '.join(root.xpath('string('+path+')').split())
def save(name,records):
    with (out/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=records[0].keys(),delimiter='\t',lineterminator='\n')
        w.writeheader();w.writerows(records)
out=Path(sys.argv[1]) if len(sys.argv)>1 else P
out.mkdir(exist_ok=True,parents=True)
allrows=[]
def add(path,txt,alias,author,title,doi,link):
    assert path.is_file() and txt.is_file(),str(path)
    d=doi.lower().strip()
    allrows.append(dict(key=d or title.casefold(),doi=doi,url=link,alias=alias,first_author=author,title=title,
                        original=str(path.relative_to(P)),text=str(txt.relative_to(P)),sha256=h(path),text_sha256=h(txt)))
for p in sorted((P/'main').glob('PMC*')):
    x=p.name.split('.')[0]
    if p.suffix=='.xml':
        root=etree.parse(str(p),etree.XMLParser(resolve_entities=False,no_network=True))
        title=val(root,'//article-meta/title-group/article-title')
        author=val(root,'//article-meta/contrib-group/contrib/name/surname')
        doi=val(root,'//article-meta/article-id[@pub-id-type="doi"]')
    elif p.suffix=='.html':
        root=html.parse(str(p),html.HTMLParser(encoding='utf-8',no_network=True))
        get=lambda tag:val(root,'//meta[@name="citation_'+tag+'"]/@content')
        title,author,doi=map(get,['title','author','doi'])
    else:continue
    assert title and author,(p,title,author)
    add(p,p.parent/(x+'.txt'),x,author,title,doi,'https://pmc.ncbi.nlm.nih.gov/articles/'+x+'/')
with (P/'role2/index.tsv').open(encoding='utf-8-sig') as f:
    for u in csv.DictReader(f,delimiter='\t'):
        p=P/'role2'/u['original'];assert h(p)==u['sha256']
        add(p,P/'role2'/u['extracted_text'],u['alias'],u['first_author'],u['title'],u['doi'],u['public_url'])
with (P/'role2/figures.tsv').open(encoding='utf-8-sig') as f:
    figs=list(csv.DictReader(f,delimiter='\t'))
    for u in figs: assert h(P/'role2'/u['file'])==u['sha256']
allrows=sorted(allrows,key=lambda r:(r['key'],r['alias']))
save('files.tsv',allrows)
unique={}
for r in allrows:
    x=unique.setdefault(r['key'],{k:r[k] for k in ('doi','url','first_author','title')})
    for k in ('alias','original','text','sha256'):
        x[k]=(x[k]+' | ' if k in x else '')+r[k]
save('index.tsv',list(unique.values()))
print('original captures',len(allrows),'unique keys',len(unique),'figure files',len(figs),'without DOI',[r['alias'] for r in allrows if not r['doi']])
