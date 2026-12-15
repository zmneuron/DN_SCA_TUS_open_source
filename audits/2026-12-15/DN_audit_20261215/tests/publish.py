"""Build the six-page brief plus the local self-contained evidence reader. No network."""
from pathlib import Path
import csv, hashlib, html as HT, json, os, re, shutil, subprocess
from urllib.parse import unquote
from lxml import html as H
A=Path(__file__).resolve().parents[1]
PANDOC=os.environ.get('PANDOC') or shutil.which('pandoc') or str(A.parent/'DN_SCA_TUS_open_source/.micromamba/envs/rdata-audit/bin/pandoc')
docs=[A/'独立科研审查报告.md']+[next(A.glob(f'0{i}_*.md')) for i in range(1,6)]
labels=['裁决摘要','健康与因果','疾病与刺激','原始文献','29 项问题与修正','执行与复现']
prefixes=['report','health','disease','papers','decisions','audit']
titles={f.name:'#'+k for f,k in zip(docs,prefixes)}
def fmt(p):
    return H.tostring(p,encoding='unicode',method='html')
def render(raw):
    # Keep a quantity with its unit when the line is wrapped on paper.
    raw=re.sub(r'(?<=\d) (?=(?:mm|ms|s|mN|Hz|kPa|pA|nS)(?![A-Za-z]))','\u00a0',raw) if len(raw)<4800 else raw
    x=subprocess.run([PANDOC,'--from=gfm','--to=html5','--wrap=none'],input=raw,text=True,stdout=subprocess.PIPE,check=True)
    return H.fragment_fromstring(x.stdout,create_parent='div')
def readrows(rel,sep=','):
    with (A/rel).open(encoding='utf8',newline='') as fh:return list(csv.DictReader(fh,delimiter=sep))
def getdata():
    rows=readrows('record/outputs.tsv','\t')
    assert len(rows)==117
    for rel in ['record/comparison6.tsv','record/outputs.tsv','literature/index.tsv','literature/files.tsv','literature/role2/figures.tsv','tests/stat/strata.csv','tests/stat/static_control.csv','tests/stat/timeline.tsv','tests/repro2/fig1_eq6.csv']:
        rows.append(dict(audit_output=rel,comparison_key=rel,section='附录',sha256=hashlib.sha256((A/rel).read_bytes()).hexdigest()))
    data={}
    for x in rows:
        rel=x['audit_output'];p=A/rel
        assert hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256']
        o={'key':x['comparison_key'],'section':x['section'],'digest':x['sha256']}
        if p.suffix in {'.csv','.tsv'}:
            with p.open(encoding='utf-8-sig',newline='') as f:values=list(csv.reader(f,delimiter=',' if p.suffix=='.csv' else '\t'))
            assert all(len(r)==len(values[0]) for r in values),rel
            if x.get('csv_data_rows'):assert int(x['csv_data_rows'])==len(values)-1
            o['columns']=values[0];o['rows']=values[1:]
        else:o['text']=p.read_text()
        data[rel]=o
    return data
def figure():
    rows=readrows('tests/main/results/joint_bounds.csv')
    def xp(n):return 129+6.75*n
    out=['<figure class="timing"><svg viewBox="0 0 700 198" role="img" aria-label="8 对模拟的屈肌首差全部早于两条时间下限中的较晚一条，单位为毫秒" xmlns="http://www.w3.org/2000/svg">']
    def label(x,y,label,anchor='start',bold=False,fill='#244253',size='12.5'):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{700 if bold else 400}">{HT.escape(label)}</text>')
    def point(x,y):
        out.append(f'<circle cx="{x}" cy="{y}" r="4.1" fill="#0c6b69"/>')
    def tick(x,y):
        out.append(f'<path d="M{x} {y-6}v12" stroke="#ac4e27" stroke-width="3.3"/>')
    label(5,15,'计算条件',bold=True);point(136,11);label(147,15,'屈肌模拟肌电首差',bold=True)
    tick(287,11);label(299,15,'指定通路返回的必要下限',bold=True)
    label(597,15,'毫秒',anchor='end');label(693,15,'提前量 (ms)',anchor='end',bold=True)
    for x in range(0,71,10):
        pos=xp(x)
        out.append(f'<path d="M{pos} 25V174" stroke="#d9e3e6" stroke-width="1"/>')
        label(pos,191,str(x),'middle',False,'#516875')
    for i,row in enumerate(rows):
        y=34+i*19
        t=float(row['flex']);b=max(float(row['Lat_first_diff'])+14,float(row['first_l5'])+9)
        m=b-t
        assert m>0 and abs(m-float(row['margin_ms']))<1e-8
        left=xp(t);right=xp(b)
        label(5,y+4,('常规' if row['grid']=='base' else '细化')+'  '+row['seed']+'   '+('负移' if float(row['cmd'])<0 else '正移'))
        out.append(f'<g><title>实假首差 {t:.3f} ms　必要下限 {b:.3f} ms</title><path d="M{left} {y}H{right}" stroke="#8db3b1" stroke-width="2.5"/>')
        point(left,y);tick(right,y);out.append('</g>')
        label(690,y+4,f'{m:.3f}'.rstrip('0').rstrip('.'),'end',i==7,('#973b21' if i==7 else '#244253'))
    out.append('</svg></figure>')
    return ''.join(out)
def document_head(title,style):
    return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta name="color-scheme" content="light"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; img-src data:; base-uri \'none\'; connect-src \'none\'; form-action \'none\'"><title>'+title+'</title><style>'+(A/'tests/report.css').read_text()+style+'</style></head>'
def prep(d):
    for element in d.xpath('.//colgroup'):element.drop_tree()
    for e in d.xpath('.//p'):
        if e.text_content().startswith(('证据　','复核入口　')):e.set('class','trail')
        if e.text_content().startswith('一句话问题'):e.set('class','question')
    for tr in d.xpath('.//table//tbody/tr'):
        f=tr.findall('td')
        if len(f)==3 and f[1].text_content().strip() in ['保留 Keep','修改 Revise','重建 Rebuild','终止 Stop','暂缓']:
            f[1].set('class','vote '+{'保留':'keep','修改':'revise','重建':'rebuild','终止':'stop','暂缓':'defer'}[f[1].text_content()[:2]])
            tr.getparent().getparent().set('class','verdict')
def withchart(s):
    return s.replace('<h3 id="如果核心假设错了流程还能给出相同结果吗">','%%CAUSAL_CHART%%<h3 id="如果核心假设错了流程还能给出相同结果吗">').replace('%%CAUSAL_CHART%%',figure())
def reader():
    data=getdata(); first='DN–SCA–TUS　科研审查与证据表'
    s=[document_head(first,(A/'tests/reader.css').read_text()),'<body class="reader"><div class="layout">']
    panels=[];nav=[]
    for index,(doc,key,name) in enumerate(zip(docs,prefixes,labels)):
        d=render(doc.read_text());prep(d)
        for j,h in enumerate(d.xpath('.//h1|.//h2|.//h3|.//h4')):
            h.set('id',key+'-'+str(j))
        if index==0:
            for h in d.xpath('.//h3'):
                if h.text_content().startswith('如果核心假设'):h.set('id','如果核心假设错了流程还能给出相同结果吗')
        for a in d.xpath('.//a[@href]'):
            href=a.get('href');address=unquote(href)
            if address in titles:a.set('href',titles[address])
            elif address in data:
                a.set('data-src',address);a.set('title','打开内嵌表　'+data[address]['key'])
            elif href.startswith(('https://','http://')):
                a.set('target','_blank');a.set('rel','noreferrer noopener');a.set('title','原始资料　'+address)
            else:
                full=address.startswith(('snapshot/','../','/root/','literature/role2/text/','literature/role2/figures/')) or (address.startswith('literature/main/') and '.txt' in address)
                if address.startswith('/root/work/'):a.set('href',href.replace('/root/work/','../',1))
                a.set('title',('仅本机完整目录　' if full else '同目录文件　')+address)
                if full:a.set('class','local')
        nav.append(f'<a class="section" href="#{key}"><small>0{index}</small>{name}</a>')
        mini=''.join('<a href="#'+e.get("id")+'">'+HT.escape(e.text_content())+'</a>' for e in d.xpath('.//h2'))
        content=''.join(fmt(c) for c in d)
        content=content.replace('<table','<div class="tframe"><table').replace('</table>','</table></div>')
        if index==0:content=withchart(content);assert '<figure ' in content
        panels.append(f'<article id="{key}"><div class="mini">{mini}</div>{content}<div class="ret"><a href="#top">回到目录 ↑</a></div></article>')
    s.append('<aside id="top"><div class="brand">DN / SCA / TUS</div><div class="stamp">独立科研审查　2026.12.15</div><nav>'+''.join(nav)+'</nav><div class="tools"><button id="open" type="button" disabled>查阅 117 份结果</button><p>离线可读全文。带下划线的表名可直接打开。虚线链接指向本机原件，其他附件需同目录轻量包。</p><a href="独立科研审查报告.pdf">六页裁决简报 PDF ↗</a></div><noscript>嵌入表需要启用 JavaScript。原表保存在压缩包内。</noscript></aside>')
    s.append('<main>'+''.join(panels)+'</main></div>')
    s.append('''<dialog id="desk" aria-labelledby="heading"><div class="hub"><div class="ctl"><h2 id="heading">查阅证据</h2><button type="button" id="dismiss">关闭 ×</button></div>
<div class="bars"><label>结果与索引 <select id="pick"></select></label><label>筛选行 <input type="search" placeholder="例如 18042 或 Gabra4" id="q" autocomplete="off"></label></div>
<div class="pager"><span id="counter" aria-live="polite"></span><button type="button" id="prev">上一页</button><button type="button" id="next">下一页</button></div>
<div id="rows" tabindex="0"></div><div id="foot"></div></div></dialog>''')
    s.append('<script type="application/json" id="source">'+json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('&',r'\u0026').replace('<',r'\u003c').replace('>',r'\u003e')+'</script>')
    s.append('<script>'+(A/'tests/reader.js').read_text()+'</script></body></html>')
    (A/'全篇与证据.html').write_text(''.join(s))
def brief():
    s=[document_head('DN–SCA–TUS　独立科研审查报告',(A/'tests/brief.css').read_text()),'<body class="brief">']
    parts=re.split(r'(?m)(?=^## )',docs[0].read_text())
    assert len(parts)==6
    for i,part in enumerate(parts):
        d=render(part);prep(d)
        if i==0:d.find('p').drop_tree()
        for a in d.xpath('.//a[@href]'):
            if not a.get('href').startswith(('https://','http://')):
                a.tag='span';a.set('class','local-caption');a.attrib.pop('href')
        page=['去留裁决','研究终点','因果判别','疾病身份','直接刺激','停止与恢复'][i]
        lead=d.find('p');lead.set('class','lead')
        content=''.join(fmt(c) for c in d)
        if i==2:
            if '如果核心假设错了流程还能给出相同结果吗' in content:content=withchart(content)
            else:content=content.replace('<h3 ',figure()+'<h3 ',1)
            assert '<figure ' in content
        s.append(f'<section id="p{i+1}" class="page"><header><span><b>DN / SCA / TUS</b>　独立科研审查</span><span>{page}　·　2026.12.15</span></header><div class="body"><div class="story">{content}</div></div><footer><span>材料版本　1fdd324423f9　 /　证据表与原文定位见同目录审查专题</span><span>0{i+1}　/　06</span></footer></section>')
    (A/'独立科研审查报告.html').write_text(''.join(s)+'</body></html>')
if __name__=='__main__':
    reader();brief()
