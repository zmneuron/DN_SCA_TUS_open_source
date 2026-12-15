"""Read-only check of the review package, report values and cross-references.
Python 3.10+, standard library only. Does not run any model or replay code.
The --full option is only for the original on-site review, with its source tree.
"""
from pathlib import Path
import argparse,csv,hashlib,html,json,math,re,statistics,sys
from collections import Counter
from urllib.parse import urlsplit,unquote
from restore import expected,needed,digest
if not __debug__:raise RuntimeError('Do not disable checks')
A=Path(__file__).resolve().parents[1]
docs=[A/'独立科研审查报告.md']+[next(A.glob(f'0{i}_*.md')) for i in range(1,6)]
def read(rel):
    p=A/rel
    with p.open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f,delimiter='\t' if p.suffix=='.tsv' else ','))
def main_table(rel):
    return read('tests/main/results/'+rel+'.csv')
def yes(rows,k):
    assert all(r[k] in {'True','False'} for r in rows)
    return sum(r[k]=='True' for r in rows)
def get(data,**kw):
    out=[r for r in data if all(r[q]==str(v) for q,v in kw.items())]
    assert len(out)==1,kw
    return out[0]
def sha(x):return hashlib.sha256(x).hexdigest()
def catalog(full):
    inp=read('record/inputs.tsv')
    assert len(set((r['repo_path'],r['audit_copy'],r['expected_sha256']) for r in inp))==len(inp)==7949
    assert len({r['audit_copy'] for r in inp})==7949
    assert {(r['repo_path'],r['audit_copy'],r['expected_sha256']) for r in inp}=={(str(s),str(t),h) for s,t,h in expected()}
    nv=len({r['repo_path'] for r in inp});nh=len({r['expected_sha256'] for r in inp});size=sum(int(r['bytes']) for r in inp)
    assert (nv,nh,size)==(7939,4510,36077601041)
    assert all((A/p).is_file() and not (A/p).is_symlink() for p in set(needed()))
    out=read('record/outputs.tsv')
    src=(A/'全篇与证据.html').read_text()
    d=json.loads(src.split('<script type="application/json" id="source">',1)[1].split('</script>',1)[0])
    cases=read('record/comparison6.tsv')
    assert len(out)==len(cases)==len({r['file'] for r in cases})==len({r['comparison_key'] for r in out})==117
    sections=Counter()
    for r in out:
        p=A/r['audit_output'];h=digest(p)
        assert p.stat().st_size==int(r['bytes'])
        ex=get(cases,file=r['comparison_key'])
        assert h==ex['reference']==ex['replay']==r['sha256'] and ex['identical']=='True',p
        assert r['audit_output'] in d
        sections[r['section']]+=1
        if p.suffix=='.csv':assert int(r['csv_data_rows'])==len(read(p))
    assert dict(sections)==dict(main=61,prehistory=5,disease=13,legacy=15,acoustic=9,robustness=9,pc_calibration=5)
    for name,ob in d.items():
        p=A/name;assert digest(p)==ob['digest']
        if 'text' in ob:assert p.read_text()==ob['text']
        else:
            with p.open(encoding='utf-8-sig',newline='') as f:
                assert list(csv.reader(f,delimiter=',' if p.suffix=='.csv' else '\t'))==[ob['columns']]+ob['rows'],p
    assert len(d)==126
    history=[]
    for i,n in enumerate([61,79,103,103,112,117],1):
        t=read(f'record/comparison{i}.tsv')
        assert len(t)==yes(t,'identical')==n and all(x['reference']==x['replay'] for x in t)
        assert int((A/f'record/reproduction{i}.exit').read_text())==0
        history.append(n)
    assert (A/'record/final_run/V0.log').read_bytes()==(A/'record/V0.log').read_bytes()
    assert (A/'record/final_run/env.json').read_bytes()==(A/'record/packages.json').read_bytes()
    assert int((A/'record/recheck.exit').read_text())==int((A/'record/root_hash_check.exit').read_text())==0
    assert not (A/'record/source_after/process_match.txt').read_text().strip()
    assert (A/'record/source_after/status.txt').read_bytes()==(A/'record/status_before.txt').read_bytes()
    assert len((A/'record/untracked_before.sha256').read_text().splitlines())==21
    assert int((A/'record/source_after/count.txt').read_text().split()[0])==33207
    manifest=[]
    for fname,n in [('registration.txt',32),('supplement.sha256.txt',5),('first_round.sha256.txt',7),('round2.sha256.txt',6),('addenda.sha256.txt',2),('addendum_acoustic.sha256.txt',1)]:
        ledger=re.findall('^([0-9a-f]{64})  (.+)$',(A/'record'/fname).read_text(),re.M)
        assert len(ledger)==n
        for h,rel in ledger:assert digest(A/rel)==h
        manifest.append(n)
    titles=read('literature/index.tsv');files=read('literature/files.tsv');fig=read('literature/role2/figures.tsv')
    assert len(titles)==len({x['doi'] for x in files})==59 and len(fig)==28 and len(files)==63
    if full:
        for x in files:
            for f,h in [('original','sha256'),('text','text_sha256')]:
                if x[f]:assert digest(A/'literature'/x[f])==x[h],x[f]
        for x in fig:assert digest(A/'literature/role2'/x['file'])==x['sha256']
        assert all((A/x['audit_copy']).stat().st_size==int(x['bytes']) for x in inp)
    return dict(replay_rounds=history,final_sections=sections,reader_datasets=len(d),roster_checks=manifest,restoration_suite=len(set(needed())),input_roster=dict(copies=len(inp),paths=nv,hashes=nh,bytes=size),article_roster=[len(titles),len(files),len(fig)],full_local_article_hashes=full)
def numbers():
    t=main_table('landing');clock=main_table('clocks');pre=main_table('start_target_pairs')
    assert len(t)==24 and sum(int(r['n']) for r in t)==144024
    assert len({(r['grid'],r['seed'],r['td0']) for r in t})==4
    assert len(pre)==12 and yes(pre,'parent_hit')==2 and yes(pre,'frozen_hit')==7 and yes(pre,'gain')==7 and yes(pre,'loss')==2
    assert sum(x['gain']=='True' and x['parent_td1_rung']==x['frozen_td1_rung']=='36' and x['parent_target_rung']=='38' and x['frozen_target_rung']=='36' for x in pre)==6
    acute=main_table('matched_check')
    assert len(acute)==12 and yes(acute,'in_time')==3 and yes(acute,'joint')==12
    for arm,hits,real,same,joint,err in [('native',7,5,7,2,6.161),('nominal',6,4,8,5,13.102)]:
        part=[r for r in t if r['arm']==arm]
        assert len(part)==12 and sum(x['target']==x['first'] for x in part)==hits
        assert len({(r['grid'],r['seed'],r['cmd']) for r in part})==12
        assert all(int(x['target'])==int(x['start'])+2 for x in part)
        assert sum(x['first']==x['target'] and float(x['cmd'])!=0 for x in part)==real
        assert round(statistics.median(abs(float(x['err'])) for x in part if x['grid']=='fine'),3)==err
        p=[r for r in main_table('pairs') if r['arm']==arm]
        assert len(p)==8 and sum(x['sham']==x['real'] for x in p)==same
        assert sum(x['sham']==x['real'] and abs(float(x['delta_e']))<=1 and abs(float(x['delta_t']))<=10 for x in p)==joint
        test=[r for r in clock if r['arm']==arm];assert len(test)==6 and yes(test,'strict')==0
        assert all(abs(float(r['dt']))>10 or abs(float(r['de']))>1 for r in test)
        for method in ('B1','B2'):
            score=[r for r in read('tests/prehistory/derived/scores.csv') if r['arm']==arm and r['method']==method]
            assert len(score)==12 and yes(score,'same')==6 and yes(score,'time_pass')==yes(score,'err_pass')==0
    ep=read('tests/prehistory/derived/episodes.csv')
    assert len(ep)==24 and yes(ep,'any_goal')==24 and yes(ep,'later_goal_after_miss')==11 and sum(int(r['n']) for r in ep)==128
    li=get(main_table('loco_counts'),radius=3,split='all',condition='all_windows')
    assert [int(li[k]) for k in ['mice','n','two','unknown']]==[11,95,18,35]
    graphs=main_table('graphs');assert len(graphs)==4 and all(x['units']=='16574' and x['edges']=='301932' and float(x['min_ms'])==14 for x in graphs)
    pairs=main_table('joint_bounds');assert len(pairs)==8
    n_case=[sum(float(r['flex'])<float(r[k])+delay for r in pairs) for k,delay in [('Lat_first_diff',14),('first_l5',9)]]
    margins=[max(float(r['Lat_first_diff'])+14,float(r['first_l5'])+9)-float(r['flex']) for r in pairs]
    assert n_case==[7,7] and sum(m>0 for m in margins)==8 and math.isclose(min(margins),7.4)
    em=read('tests/robustness/derived/mn_emg.csv')
    maximum=max(float(r['reconstruction_max_abs_error']) for r in em)
    assert sum(int(r['n_samples']) for r in em)==48008 and f'{maximum:.2e}'=='3.61e-16' and yes(em,'confirmed')==8
    th=read('tests/robustness/derived/threshold_counts.csv')
    assert [int(get(th,unit_fraction=k,span_ms='1')['before_original']) for k in ['0.01','0.1','0.5','1.0']]==[8,4,2,2]
    sw=main_table('projection')
    assert len(sw)==8 and all(float(x['swap_minus_own_rod'])==0 for x in sw)
    assert [round(max(abs(float(r[k])) for r in sw),3) for k in ['de','dl']]==[.272,3.375]
    a=get(main_table('ablation'),arm='silent_and_cut_cortex',seed='18042',grid='fine')
    assert (a['real'],a['sham'])==('36','35')
    neu=[float(x['cut']) for x in main_table('g2_effects') if x['common_mf']=='True']
    assert len(neu)==3 and round(min(neu),2)==26.67 and max(neu)==40
    ev=main_table('sca_raw');assert len(ev)==25 and len({x['full_events'] for x in ev})==15
    form=main_table('figure1_formula')
    assert len(form)==105 and all(abs(float(x['eq6'])-float(x['Skewness']))<1e-12 for x in form)
    assert yes(read('tests/repro2/fig1_eq6.csv'),'rate_times_30_is_integer')==0
    effects=main_table('sca_pathway')
    assert [round(float(get(effects,metric='firing_rate_hz',term=k)['median']),3) for k in ['W_minus_N','SW_minus_W','SW_minus_N']]==[-1.538,9.231,6.923]
    assert [round(float(get(effects,metric=k,term='SW_minus_N')['median']),4) for k in ['skewness','eq6']]==[-.1231,-.0413]
    assert float(get(effects,metric='cv2',term='W_minus_N')['median'])>0
    fig=main_table('figure2_cells');assert float(get(fig,Group='Sca1')['CV2'])<float(get(fig,Group='Control')['CV2'])
    batch=read('tests/disease/derived/batch.csv')
    assert len(batch)==30 and all(b['notebook']==b['S1']==b['GEO'] for b in batch)
    assert {(x['batch'],x['h5'],x['notebook'],x['dcn']) for x in batch if x['h5']!=x['notebook']}=={('5822','SCA1','WT','18'),('58231','WT','SCA1','62')}
    assert [sum(int(x[k]) for x in batch) for k in ['all_nuclei','S1_nuclei','dcn']]==[318312,313447,2513]
    assert {b['batch']:int(b['all_nuclei'])-int(b['S1_nuclei']) for b in batch if b['all_nuclei']!=b['S1_nuclei']}=={'65731':1,'65732':4864}
    genes=read('tests/disease/derived/gene30_all.csv')
    assert len(genes)==34 and sum(float(b['original_delta'])*float(b['other_delta'])<0 for b in genes)==13 and yes(genes,'changed_value')==32
    assert [round(float(get(genes,gene='Gabra4')[k]),3) for k in ['original_delta','other_delta']]==[1.541,-.258]
    assert 2/math.comb(6,3)==.10
    g2=read('tests/disease/derived/gene30_filtered.csv')
    assert len(g2)==34 and all(x['other_wt_animal_count']=='1' and x['other_sca1_animal_count']=='3' and x['other_delta']=='' for x in g2)
    m=get(read('tests/robustness/derived/s1_margins.csv'),mapping='notebook',group='WT',swap_S1_cluster_headers='True')
    assert [int(m[k]) for k in ['initial_deficit','initial_surplus','cluster_counts_different']]==[236,236,14]
    assert not any(x['joint_possible']=='True' for x in read('tests/robustness/derived/s1_margins.csv'))
    p=read('tests/acoustic/derived/positions.csv')
    assert [(int(get(p,case=k)['misplaced']), int(get(p,case=k)['points'])) for k in ['factor2','factor12_v2']]==[(32086,32088),(45694,45696)]
    c=read('tests/acoustic/derived/convergence.csv')
    test=[r for r in c if r['primary_finest']=='True']
    assert len(test)==2 and yes(test,'all_ok')==0
    assert round(float(get(test,order='conditional_C')['area_delta_pct']),2)==11.56
    cv=read('tests/acoustic/derived/coverage.csv')
    assert [(int(get(cv,region=k)['recoverable']),int(get(cv,region=k)['voxel_count'])) for k in ['all_anatomy_grid','dn_proxy','pc_proxy']]==[(19681,29988),(4,4),(408,479)]
    ratio,=read('tests/acoustic/derived/ratio_bound.csv')
    assert round(float(ratio['ratio_lower']),5)==.24681 and float(ratio['ratio_upper'])>float(ratio['cutoff'])==.25 and ratio['decision']=='unknown'
    out,=read('tests/acoustic/derived/outside.csv')
    assert out['region']=='air' and float(out['outside_retained_value'])>float(out['max_of_all_dn'])
    pc=read('tests/pc_calibration/derived/pc_domain.csv');assert len(pc)==2
    assert all(r['pc_n']==r['nonzero_request']=='360' and r['bins']=='1' for r in pc)
    assert get(pc,arm='healthy_tus')['beyond_pressure_range']=='360'
    s=get(read('tests/pc_calibration/derived/pc_clock.csv'),arm='healthy_tus')
    assert (s['requested_onsets'],s['starts'])==('280','286')
    assert yes(read('tests/legacy/derived/dn26_pairs.csv'),'strict_dni')==1
    dn=read('tests/legacy/derived/dn30.csv')
    assert (len(dn),yes(dn,'full'),yes(dn,'negative'))==(258,61,124)
    pr=read('tests/legacy/derived/dn30_precision.csv')
    assert len(pr)==yes(pr,'explained_by_8g')==2322 and len(pr)-yes(pr,'strict')==493
    r=get(read('tests/legacy/derived/enhancement_vs_sham.csv'),group='dn_excitatory_glutamatergic')
    assert [round(float(r[k]),3) for k in ['stim_change','sham_change','adjusted']]==[31.369,20.533,10.836]
    mf=get(read('tests/legacy/derived/network.csv'),mode='suppression',group='mossy_fibers')
    assert float(mf['first_halfsecond_from1000'])==16 and float(mf['second_halfsecond_from1000'])==0
    ids=main_table('tus_raw_identity')
    assert len(ids)==270 and len({r['dn_pairs_hash'] for r in ids})==170
    assert sum(int(x['files']) for x in main_table('tus_revision') if x['action']=='requires_selective_rerun')==120
    tr=main_table('tus_summary')
    tt=lambda p,x:float(get(tr,protocol=p,condition=x)['during'])
    ratios=[round(abs(tt(p,'sensory-only')/tt(p,'direct-only')),3) for p in ['enhancement','suppression','biphasic']]
    assert ratios==[1.312,5.075,3.168]
    assert [round(tt('suppression',k),3) for k in ['direct-only','direct-plus-sensory']]==[-2.568,10.415]
    ctrl=[x for x in read('tests/legacy/derived/source_check.csv') if x['arm']=='direct-only' and x['reference']=='all-off']
    assert len(ctrl)==3 and sum(int(r['seed']) for r in ctrl)==30 and sum(int(r['during_mf_same']) for r in ctrl)==0
    assert len(main_table('provenance_check'))==yes(main_table('provenance_check'),'match')==1236
    return dict(reported_values_checked=True,examples=dict(early_margin_ms=[round(m,3) for m in margins],conflict_batches=['5822','58231'],gene_sign_reversals=yes(genes,'strict_sign_change'),condition_ratios=ratios))
def references(full):
    counts=Counter();byfile={};save=[]
    body=docs[0].read_text()
    for needle in ['7/12','6/12','5/8','0/6','11 次','7.4','48,008','3.61','13 个反号','32,086','32,088','19,681','29,988','4,865','236','1.312、5.075、3.168','120/270','117','7,949']:
        assert needle in body,needle
    for p in docs:
        col=0;cnt=Counter()
        for line_no,ln in enumerate(p.read_text().splitlines(),1):
            if ln.startswith('|'):
                n=ln.count('|')
                if not col:col=n;cnt['tables']+=1
                assert n==col and ln.endswith('|'),(p,line_no)
                cnt['table_lines']+=1
            else:col=0
            for href in re.findall(r'\]\(([^)]+)\)',ln):
                ref=urlsplit(href)
                if ref.scheme:
                    assert ref.scheme=='https'
                    cnt['external_links']+=1
                    continue
                x=(p.parent/unquote(ref.path)).resolve()
                cnt['local_links']+=1
                isexternal=not x.is_relative_to(A) or x.is_relative_to(A/'snapshot') or (x.is_relative_to(A/'literature') and not x.name.endswith(('.jsonl','.log','.tsv')))
                if not isexternal or full:
                    assert x.exists(),(p,line_no,href)
                    if ref.fragment:
                        m=re.fullmatch('L([0-9]+)',ref.fragment)
                        assert m and x.is_file() and 0<int(m[1])<=len(x.read_bytes().splitlines()),(p,line_no,href)
                        cnt['line_locations_checked']+=1
                else:cnt['requires_full_archive']+=1
                save.append((p.name,line_no,href,'full' if isexternal else 'package'))
        counts.update(cnt);byfile[p.name]=dict(cnt)
    issue=docs[4].read_text()
    hits=re.findall(r'^(?:### |\| )((?:F|M|G|L)\d+)　',issue,re.M)
    assert hits==(['F'+str(i+1) for i in range(6)]+['M'+str(i+1) for i in range(14)]+['G0'+str(i+1) for i in range(6)]+['L0'+str(i+1) for i in range(3)])
    extra=read('record/links.tsv') if (A/'record/links.tsv').exists() else []
    if extra:
        assert [(x['report'],int(x['line']),x['href'],x['availability']) for x in extra]==save
    return dict(counts=counts,issues=len(hits),per_file=byfile),save
def main():
    flags=argparse.ArgumentParser(description=__doc__)
    flags.add_argument('--full',action='store_true')
    flags.add_argument('--write-links',action='store_true',help='one-time new file for the source review directory')
    args=flags.parse_args()
    v=catalog(args.full);checks=numbers();links,save=references(args.full)
    if args.write_links:
        assert args.full
        with (A/'record/links.tsv').open('x',newline='') as f:
            w=csv.writer(f,delimiter='\t',lineterminator='\n')
            w.writerow(['report','line','href','availability']);w.writerows(save)
    print(json.dumps(dict(checks=checks,inventory=v,links=links),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
