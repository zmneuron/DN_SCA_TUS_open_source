from pathlib import Path as P
from openpyxl import load_workbook
from xml.etree import ElementTree as ET
import statistics as st,hashlib,json,csv,math
def read(p):return json.loads(P(p).read_text())
def write(p,rr):
 with open(p,'w') as f:
  w=csv.DictWriter(f,list(rr[0]));w.writeheader();w.writerows(rr)
def digest(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
def select(name):
 wb=load_workbook(name,read_only=True,data_only=True)
 v=list(wb.worksheets[0].values)
 return [dict(zip(v[0],line)) for line in v[1:]]
def close(a,b):return math.isclose(a,b,rel_tol=1e-7,abs_tol=1e-9)
ref=read('ataxia_cn_state_constraints.json')
for k,d in ref['source_hashes'].items():
 if k.endswith('.xlsx'):assert digest(P(k).name)==d
for j in ['sca_state_open_data_audit.json','state_hypothesis_audit.json']:
 for k,d in read(j)['source_hashes'].items():
  if k.endswith('.json'):assert digest(P(k).name)==d
ar=ET.parse('PMC11286262.1.xml')
p=next(e for e in ar.iter('p') if any(i.get('id')=='equ6' for i in e.iter('disp-formula')))
P('original_equations.xml').write_text(ET.tostring(p,encoding='unicode'))
xlsx1=select('elife-91483-fig1-data1.xlsx')
xlsx2=select('elife-91483-fig2-data1.xlsx')
a=[]
for i,x in enumerate(xlsx1,2):
 F=x['Firing Rate'];R=x['Median ISI^-1'];v=x['Skewness']
 w=2*(R-F)/(R+F)
 a.append(dict(row=i,mouse=x['MouseID'],group=x['Group'],firing=F,med=R,observed=v,eq6=w,diff=w-v,match=close(w,v),rate_times_30_is_integer=close(30*F,round(30*F))))
write('fig1_eq6.csv',a)
print('fig1',len(a),'match',sum(q['match'] for q in a),'max_abs_diff',max(abs(q['diff']) for q in a),'integer times 30',sum(q['rate_times_30_is_integer'] for q in a))
print(a[:2]);print('unmatched',[x for x in a if not x['match']][:2])
fields=['CV2','Skewness','ISI_25']
tab1=[]
for g in sorted(set(x['Group'] for x in xlsx1)):
 group=[x for x in xlsx1 if x['Group']==g]
 mids=sorted(set(x['MouseID'] for x in group))
 med={k:st.median([st.median([x[k] for x in group if x['MouseID']==m]) for m in mids]) for k in fields}
 tab1.append(dict(group=g,mice=len(mids),cells=len(group),**med))
tab2=[]
for g in sorted(set(x['Group'] for x in xlsx2)):
 group=[x for x in xlsx2 if x['Group']==g]
 med={k:st.median([x[k] for x in group]) for k in fields}
 tab2.append(dict(group=g,cells=len(group),**med))
for tab,name in [(tab1,'fig1_by_mouse'),(tab2,'fig2_by_cell')]:
 print(name,tab);write(name+'.csv',tab)
 control=next(row for row in tab if row['group']=='Control')
 group=next(row for row in tab if row['group'] in ['Ataxia','Sca1'])
 print('diff', {f:group[f]-control[f] for f in fields})
