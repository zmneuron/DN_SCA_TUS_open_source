from pathlib import Path
import base64, hashlib, ast, re, csv, json, h5py, numpy as np, zipfile, xml.etree.ElementTree as ET
from collections import Counter, defaultdict
root=Path('../disease/input/research')
def file(pattern):
    paths=list(root.glob(pattern))
    assert len(paths)==1,paths
    return paths[0]
def records(pattern):
    with file(pattern).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def save(name,rows):
    with open(name,'w') as f:
        w=csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
def load(pattern):return json.loads(file(pattern).read_text())
def unique_index(rows, key):
    idx={r[key]:r for r in rows}
    assert len(idx)==len(rows)
    return idx
def count(rows,name):return Counter(r[name] for r in rows)
def one(items):
    arr=set(items)
    assert len(arr)==1,arr
    return next(iter(arr))
if __name__=='__main__':
    nb=load('open_data_v30*/metadata/github_notebook*.json')
    cm=load('open_data_v30*/metadata/github_commit*.json')
    blob=base64.b64decode(nb['content'])
    digest=hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest()
    assert (len(blob),digest)==(nb['size'],nb['sha']) and nb['url'].endswith('?ref='+cm['sha'])
    print('Blob',digest,'commit',cm['sha'],cm['commit']['message'],'notebook path',nb['path'])
    cells=json.loads(blob)['cells']
    src=[''.join(c['source']) for c in cells]
    i=one(i for i,s in enumerate(src) if "adata.obs['genotype']=genotype" in s)
    assert i==6
    # Parse constant lists, never run cell code.
    nt={}
    for node in ast.parse(src[i]).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ['WT','SCA1']:
            label=node.targets[0].id
            for item in node.value.elts:
                assert isinstance(item,ast.Constant) and isinstance(item.value,str)
                assert item.value not in nt
                nt[item.value]=label
    assert len(nt)==30
    with open('notebook_extract.txt','w') as f:
        for ci in [0,5,6,7,8]:
            print('cell 0-index',ci,'execution_count',cells[ci].get('execution_count'),file=f)
            for lineno,l in enumerate(src[ci].splitlines(),1):
                if ci==6 or re.search('30wk|fname|write|read_h5ad|genotype',l):
                    print(lineno,l,file=f)
            for out in cells[ci].get('outputs',[]):
                for line in ''.join(out.get('text',[])).splitlines():
                    if re.search('Running MAGIC|AnnData object|saved @|Starting imputation|loaded @',line):print('saved output',line,file=f)
    geo={}
    txt=file('open_data_v12*/metadata/*soft').read_text()
    for block in re.split(r'^\^SAMPLE = ',txt,flags=re.M)[1:]:
        if '!Sample_organism_ch1 = Mus musculus' not in block: continue
        def find(pattern):return one(re.findall('^'+pattern+'$',block,re.M))
        batch=find(r'!Sample_description = (\d+)')
        assert batch not in geo
        genotype={'Wild-type':'WT','Atxn1 154Q/2Q knock-in':'SCA1'}[find('!Sample_characteristics_ch1 = genotype: (.+)')]
        geo[batch]=(block.splitlines()[0],genotype,find(r'!Sample_characteristics_ch1 = age: (\d+) weeks')+'wk')
    with zipfile.ZipFile(file('open_data_v25*/raw/*xlsx')) as z:
        shared=[''.join(t.text or '' for t in s.findall('.//{*}t')) for s in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        ss={}
        for s in [3,5]:
            ss[s]={}
            for row in ET.fromstring(z.read('xl/worksheets/sheet%d.xml'%s)).findall('.//{*}row'):
                ss[s][int(row.get('r'))]={re.sub(r'\d+$','',c.get('r')):shared[int(c.findtext('{*}v'))] if c.get('t')=='s' else c.findtext('{*}v') for c in row.findall('{*}c') if c.findtext('{*}v') is not None}
    table={}
    for nr,val in ss[3].items():
        if val.get('D')=='mouse':
            assert val['B'] not in table
            table[val['B']]=(nr,{'WT':'WT','SCA1 KI':'SCA1'}[val['F']],val['E']+'wk',int(val['G']))
    assert ss[5][4]['A']=='DCN'
    print('S1 genotype cluster summary, separate from sample table',ss[5][2],ss[5][4])
    codes={}; cats={}
    with h5py.File(file('open_data_v25*/raw/*h5ad'),'r') as F,open('obs_identity.txt','w') as fp:
        for k in ('batch','genotype','sub4','timepoint'):
            cats[k]=[x.decode() for x in F['obs/__categories/'+k][:]]
            codes[k]=F['obs/'+k][:]
            x=codes[k]
            print(k,len(x),x.dtype,hashlib.sha256(x.tobytes()).hexdigest(),json.dumps(cats[k]),file=fp)
            assert x.min()>=0 and x.max()<len(cats[k])
    g=unique_index(records('open_data_v30*/derived/*sample*.csv'),'batch')
    p28=records('open_data_v28*/derived/*gene_pseudobulk*.csv')
    p31=records('open_data_v31*/derived/*animal_coarse*.csv')
    assert set(nt)==set(table)==set(geo)==set(cats['batch'])==set(g)==set(count(p28,'batch'))==set(count(p31,'batch'))
    rows=[]
    for idx,b in enumerate(cats['batch']):
        mask=(codes['batch']==idx)
        get=lambda k:cats[k][one(codes[k][mask])]
        hg=get('genotype');ht=get('timepoint')
        n=int(mask.sum());dcn=int((codes['sub4'][mask]==cats['sub4'].index('DCN')).sum())
        gm,gg,gt=geo[b];sn,sg,st,sc=table[b];ng=nt[b]
        r28=[r for r in p28 if r['batch']==b];r31=[r for r in p31 if r['batch']==b]
        gen28=one(r['h5_genotype'] for r in r28);gen31=one(r['genotype'] for r in r31)
        assert one(r['table_genotype'] for r in r28)==sg
        assert one(r['h5_timepoint'] for r in r28)==one(r['table_timepoint'] for r in r28)==one(r['timepoint'] for r in r31)==ht==gt==st
        assert (g[b]['gsm'],g[b]['geo_genotype'],g[b]['table_genotype'],g[b]['h5_genotype'])==(gm,gg,sg,hg)
        assert g[b]['geo_timepoint']==g[b]['table_timepoint']==g[b]['h5_timepoint']==ht
        assert dcn==one(int(r['dcn_nuclei']) for r in r28)==one(int(r['total_dcn_nuclei']) for r in r31)
        rows.append(dict(batch=b,age=ht,GSM=gm,s1_row=sn,GEO=gg,S1=sg,notebook=ng,H5AD=hg,v28_main=gen28,v30_table_h5=g[b]['h5_genotype'],v31_main=gen31,s1_sample_nuclei=sc,H5AD_nuclei=n,DCN=dcn,below20=dcn<20))
    save('labels.csv',rows)
    for col in ['GEO','S1','H5AD','v28_main','v30_table_h5','v31_main']:
        print('Not matching notebook',col,[r['batch'] for r in rows if r[col]!=r['notebook']])
    print('Sample cell count mismatches',[(r['batch'],r['s1_sample_nuclei'],r['H5AD_nuclei']) for r in rows if r['s1_sample_nuclei']!=r['H5AD_nuclei']])
    for col in ['notebook','H5AD']:
        for group in ['WT','SCA1']:
            sub=[r for r in rows if r[col]==group]
            print(col,group,'n animals',len(sub),'all nuclei',sum(r['H5AD_nuclei'] for r in sub),'DCN',sum(r['DCN'] for r in sub),'under20',[(r['batch'],r['age'],r['DCN']) for r in sub if r['below20']])
