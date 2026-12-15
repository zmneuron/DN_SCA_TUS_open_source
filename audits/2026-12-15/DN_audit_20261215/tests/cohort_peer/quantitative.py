from metadata import records, save, load, one, unique_index, count
from collections import Counter, defaultdict
from math import log2, isfinite, comb, fsum
from statistics import mean
from itertools import combinations,product
import csv
tol=1e-12
def sign(v):
    return 'up' if v>tol else 'down' if v<-tol else 'zero'
def exact(x,y):
    m,n=len(x),len(y)
    d=mean(y)-mean(x)
    pool=x+y
    ds=[]
    for ids in combinations(range(m+n),m):
        perm=mean(v for i,v in enumerate(pool) if i not in ids)-mean(pool[i] for i in ids)
        ds.append(perm)
    assert len(ds)==comb(m+n,m)
    if n==m:
        assert max(abs(a+b) for a,b in zip(sorted(ds),sorted(ds,reverse=True)))<tol
    p=sum(abs(dd)>=abs(d)-tol for dd in ds)/len(ds)
    xomit=[x[:i]+x[i+1:] for i in range(m)]
    yomit=[y[:i]+y[i+1:] for i in range(n)]
    def stable(sets):
        return sign(d)!='zero' and all(sign(mean(b)-mean(a))==sign(d) for a,b in sets)
    losingle=stable([(xx,y) for xx in xomit]+[(x,yy) for yy in yomit])
    loboth=stable(product(xomit,yomit))
    return dict(wt=mean(x),sca=mean(y),effect=d,direction=sign(d),exact_p=p,permutations=len(ds),
                p_lower_bound=(1+int(n==m))/len(ds),single=losingle,both=loboth,
                trend_single=abs(d)>=log2(1.5) and losingle,trend_both=abs(d)>=log2(1.5) and loboth)
def bh(rows):
    current=1.0
    order=sorted(rows,key=lambda r:r['exact_p'])
    for j in reversed(range(len(rows))):
        current=min(current,order[j]['exact_p']*len(rows)/(j+1))
        order[j]['bh_q']=current
def key(rows,cols):
    d={tuple(r[c] for c in cols):r for r in rows}
    assert len(d)==len(rows)
    return d
def summarize(rows):
    return dict(estimable=len(rows),zero=sum(r['direction']=='zero' for r in rows),
                min_p=min((r['exact_p'] for r in rows),default=None),
                min_q=min((r['bh_q'] for r in rows),default=None),
                p05=sum(r['exact_p']<=.05 for r in rows),q05=sum(r['bh_q']<=.05 for r in rows),
                **{s:sum(r[s] for r in rows) for s in ['single','both','trend_single','trend_both']})
ages=['5wk','12wk','18wk','24wk','30wk']
with open('labels.csv') as f:labels=unique_index(list(csv.DictReader(f)),'batch')
families=load('open_data_v26*/derived/*contract*.json')['prespecified_gene_families']
genes={g:fam for fam,gs in families.items() for g in gs}
assert len(genes)==sum(map(len,families.values()))
rows28=records('open_data_v28*/derived/*gene_pseudobulk*.csv')
byanimal=key(rows28,['batch','gene'])
assert set(byanimal)==set(product(labels,genes))
assert all(v!='' for r in rows28 for v in r.values())
assert all(one(r['dcn_raw_library_size'] for r in rows28 if r['batch']==b) for b in labels)
values={};err=[]
for (b,g),r in byanimal.items():
    assert r['family']==genes[g]
    c,L=int(r['raw_count']),int(r['dcn_raw_library_size'])
    assert 0<=c<=L and L>0
    v=log2(1+1000000*c/L)
    assert isfinite(float(r['log2_cpm_plus_1']))
    err.append(abs(float(r['log2_cpm_plus_1'])-v))
    values[b,g]=v
assert max(err)<1e-8
print('v28 animal rows',len(values),'batches',len(labels),'genes',len(genes),'max log2 error',max(err),'zeros',sum(x==0 for x in values.values()))
eff=key(records('open_data_v28*/derived/*effects*.csv'),['metadata_mapping','low_nucleus_exclusion','timepoint','gene'])
results={};summary=[];deltas=[]
for m,field in [('h5','H5AD'),('table','notebook')]:
    for excl in [False,True]:
        this=[]
        for age in ages:
            keep=[b for b,v in labels.items() if v['age']==age and (not excl or int(v['DCN'])>=20)]
            wt=[b for b in keep if labels[b][field]=='WT']
            sc=[b for b in keep if labels[b][field]=='SCA1']
            for g in sorted(genes):
                k=(m,str(excl),age,g)
                if min(len(wt),len(sc))<2:
                    assert k not in eff
                    continue
                r=dict(mapping=m,exclude_lt20=excl,age=age,gene=g,n_wt=len(wt),n_sca=len(sc),
                       **exact([values[b,g] for b in wt],[values[b,g] for b in sc]))
                this.append(r);results[k]=r
        bh(this)
        for age in ages+['all']:
            pool=[r for r in this if age=='all' or r['age']==age]
            keep=[v for v in labels.values() if (age=='all' or v['age']==age) and (not excl or int(v['DCN'])>=20)]
            nt=Counter(v[field] for v in keep)
            total=len(genes)*(len(ages) if age=='all' else 1)
            summary.append(dict(mapping=m,exclude_lt20=excl,age=age,n_wt=nt['WT'],n_sca=nt['SCA1'],not_estimated=total-len(pool),**summarize(pool)))
assert set(results)==set(eff)
save('effects.csv',list(results.values()));save('summary.csv',summary)
for k,r in results.items():
    z=eff[k]
    assert int(z['wt_animal_count'])==r['n_wt'] and int(z['sca1_animal_count'])==r['n_sca']
    d=dict(mapping=k[0],exclude_lt20=k[1],age=k[2],gene=k[3])
    for field,orig in [('wt','mean_log2_cpm_plus_1_wt'),('sca','mean_log2_cpm_plus_1_sca1'),('effect','effect_sca1_minus_wt_log2'),('exact_p','exact_permutation_p'),('bh_q','bh_q')]:
        d[field+'_absdiff']=abs(r[field]-float(z[orig]))
    for test in ['single','both']:
        d['robust_disagrees_'+test]=(str(r[test])!=z['leave_one_out_direction_robust'])
        d['trend_disagrees_'+test]=(str(r['trend_'+test])!=z['large_robust_trend'])
    d['orig_direction']=z['direction'];d['direction']=r['direction']
    deltas.append(d)
save('vs_archived.csv',deltas)
print('Matched keys',len(results),'archived',len(eff))
for f in deltas[0]:
    if 'absdiff' in f:print(f,'max',max(r[f] for r in deltas),'over tol',sum(r[f]>1e-8 for r in deltas))
    if 'disagrees' in f:print(f,sum(r[f] for r in deltas))
print('direction vs archived',Counter((r['direction'],r['orig_direction']) for r in deltas))
changes=[]
for age in ages:
    for g in sorted(genes):
        h,n=[results[m,'False',age,g] for m in ['h5','table']]
        relation=('zero' if 'zero' in (h['direction'],n['direction']) else ('same' if h['direction']==n['direction'] else 'flip'))
        changes.append(dict(age=age,gene=g,h5_effect=h['effect'],author_effect=n['effect'],abs_difference=abs(n['effect']-h['effect']),relation=relation,
                          h5_robust=h['both'],author_robust=n['both'],h5_large=h['trend_both'],author_large=n['trend_both'],h5_p=h['exact_p'],author_p=n['exact_p'],h5_q=h['bh_q'],author_q=n['bh_q']))
save('direction_changes.csv',changes)
for age in ages+['all']:
    these=[r for r in changes if age=='all' or r['age']==age]
    print(age,Counter(r['relation'] for r in these),'max delta',max(these,key=lambda r:r['abs_difference'])['gene'],max(r['abs_difference'] for r in these))
for condition in ['flip','zero']:
    print(condition,[(r['age'],r['gene']) for r in changes if r['relation']==condition])
for term in ['large','robust']:
    for h,t in [(True,False),(False,True),(True,True)]:
        print(term,'30wk H5',h,'author',t,[r['gene'] for r in changes if r['age']=='30wk' and r['h5_'+term]==h and r['author_'+term]==t])
pub=key(records('open_data_v26*/derived/*trends*.csv'),['age_weeks','gene'])
v30=key(records('open_data_v30*/derived/*concordance*.csv'),['age_weeks','gene'])
assert set(pub)==set(v30)
print('Publication missing',set(product([a[:-2] for a in ages],genes))-set(pub))
concord=[]
for (aw,g),p in pub.items():
    age=aw+'wk'
    h,n=[results[m,'False',age,g] for m in ['h5','table']]
    v=v30[aw,g]
    assert p['source_direction']==v['source_direction'] and p['strict_publisher_style_signal']==v['strict_publisher_style_signal']
    assert abs(float(v['effect_sca1_minus_wt_log2'])-h['effect'])<1e-8
    assert str(h['both'])==v['leave_one_out_direction_robust'] and str(h['trend_both'])==v['large_robust_trend']
    if str(h['direction']==p['source_direction'])!=v['direction_concordant']:print('discordance flag mismatch',age,g,p['source_direction'],p['log2_fold_change_sca1_vs_wt'],h['effect'],v['direction_concordant'])
    concord.append(dict(age=age,gene=g,published=p['source_direction'],strict=p['strict_publisher_style_signal']=='True',
                        h5_dir=h['direction'],h5_effect=h['effect'],author_dir=n['direction'],author_effect=n['effect'],
                        h5_match=h['direction']==p['source_direction'],author_match=n['direction']==p['source_direction'],
                        h5_robust=h['both'],author_robust=n['both'],h5_large=h['trend_both'],author_large=n['trend_both']))
save('concordance.csv',concord)
for mode in ['h5','author']:
    for subset in ['all','strict',mode+'_robust',mode+'_large']:
        sample=[r for r in concord if subset=='all' or r[subset]]
        print('Source matching',mode,subset,sum(r[mode+'_match'] for r in sample),'/',len(sample),'zero',sum(r[mode+'_dir']=='zero' for r in sample))
print('strict subset',[(r['age'],r['gene'],r['published'],r['author_dir'],r['author_large']) for r in concord if r['strict']])
v31=key(records('open_data_v31*/derived/*animal_comparisons*.csv'),['outcome_family','outcome','timepoint'])
v31val=records('open_data_v31*/derived/*animal_coarse*.csv')
v31keys=key(v31val,['outcome_family','outcome','batch'])
dim=set(k[:2] for k in v31keys)
assert len(v31keys)==len(dim)*len(labels)
v31den=[]
for (fam,out),age in product(sorted(dim),ages):
    data=[r for r in v31val if (r['outcome_family'],r['outcome'],r['timepoint'])==(fam,out,age)]
    assert len(data)==6
    missing=[r for r in data if not r['value'] or not isfinite(float(r['value']))]
    valid=[r for r in data if r not in missing and int(r['category_nuclei'])>=5]
    h=Counter(r['genotype'] for r in valid)
    a=Counter(labels[r['batch']]['notebook'] for r in valid)
    tc=v31.get((fam,out,age))
    if tc:
        assert (int(tc['wt_animal_count']),int(tc['sca1_animal_count']))==(h['WT'],h['SCA1'])
    assert bool(tc)==(min(h['WT'],h['SCA1'])>=2)
    lower=lambda c: (1+int(c['WT']==c['SCA1']))/comb(sum(c.values()),c['WT']) if min(c['WT'],c['SCA1'])>=2 else None
    v31den.append(dict(family=fam,outcome=out,age=age,missing_n=len(missing),under5_n=sum(int(r['category_nuclei'])<5 for r in data),valid_n=len(valid),
                    h5_WT=h['WT'],h5_SCA1=h['SCA1'],archived=bool(tc),h5_p_lower=lower(h),
                    author_WT=a['WT'],author_SCA1=a['SCA1'],author_n_ge2=min(a['WT'],a['SCA1'])>=2,author_p_lower=lower(a)))
save('marker_coverage.csv',v31den)
print('v31 animal rows',len(v31val),'outcomes',len(dim),'age-outcome grid',len(v31den),'nonfinite or empty',sum(r['missing_n'] for r in v31den),'under5',sum(r['under5_n'] for r in v31den),'eligible',sum(r['valid_n'] for r in v31den))
print('v31 archived',len(v31),'p',min(float(r['exact_permutation_p']) for r in v31.values()),'q',min(float(r['bh_q_within_family']) for r in v31.values()),'q05',sum(float(r['bh_q_within_family'])<=.05 for r in v31.values()),'pair sizes',Counter((r['wt_animal_count'],r['sca1_animal_count']) for r in v31.values()))
print('v31 author group-size eligibility only',sum(r['author_n_ge2'] for r in v31den),'min p lower',min(r['author_p_lower'] for r in v31den if r['author_n_ge2']))
print('v31 eligibility changes',[(r['family'],r['outcome'],r['age'],r['archived'],r['author_n_ge2']) for r in v31den if r['archived']!=r['author_n_ge2']])
extra=[]
for r in concord:
    keyp=(r['age'][:-2],r['gene'])
    v=v30[keyp];p=pub[keyp]
    field=p['log2_fold_change_sca1_vs_wt']
    fd=sign(float(field)) if field and isfinite(float(field)) else 'missing'
    dr=dict(gene=r['gene'],age=r['age'],strict=r['strict'],source_direction=p['source_direction'],log2fc=field,
            emd=p['emd_sca1_vs_wt'],log2sign=fd,archived_match=v['direction_concordant']=='True')
    for mode in ['h5','author']:
        dr[mode+'_animal']=r[mode+'_dir']
        dr[mode+'_field_match']=r[mode+'_match']
        dr[mode+'_log2_match']=None if fd=='missing' else r[mode+'_dir']==fd
        dr[mode+'_robust']=r[mode+'_robust']
    extra.append(dr)
save('missing_and_agreement.csv',extra)
print('Source missing log2FC',[(r['age'],r['gene']) for r in extra if r['log2sign']=='missing'])
print('Source direction vs finite log2FC disagreements',[(r['age'],r['gene']) for r in extra if r['log2sign']!='missing' and r['source_direction']!=r['log2sign']])
print('Archived v30 match count',sum(r['archived_match'] for r in extra),'n',len(extra),'failures to reproduce using missing=false',sum(r['archived_match']!=bool(r['h5_log2_match']) for r in extra))
for mode in ['h5','author']:
    for subset in ['all','strict',mode+'_robust']:
        a=[r for r in extra if subset=='all' or r[subset]]
        b=[r for r in a if r['log2sign']!='missing']
        print('Source log2 mapping',mode,subset,'finite agreement',sum(r[mode+'_log2_match'] for r in b),'/',len(b),'absent',len(a)-len(b),'of',len(a))
