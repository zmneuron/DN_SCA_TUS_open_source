from pathlib import Path
import csv,hashlib
main=Path('../disease/derived')
def index(p,*keys):
    with open(p) as f:rows=list(csv.DictReader(f))
    ix={tuple(r[k] for k in keys):r for r in rows}
    assert len(rows)==len(ix)
    return ix
a=index('labels.csv','batch');b=index(main/'batch.csv','batch')
assert a.keys()==b.keys()
for k,r in a.items():
    for peer,lead in [('GSM','gsm'),('age','timepoint'),('GEO','GEO'),('notebook','notebook'),('H5AD','h5'),('S1','S1'),('s1_sample_nuclei','S1_nuclei'),('DCN','dcn'),('H5AD_nuclei','all_nuclei')]:
        assert r[peer]==b[k][lead]
print('Matched samples',len(a))
a=index('effects.csv','mapping','exclude_lt20','gene','age')
b=index(main/'pseudobulk.csv','metadata_mapping','low_nucleus_exclusion','gene','timepoint')
assert a.keys()=={k for k,r in b.items() if r['delta']}
print('Matched estimated effects',len(a),'not estimated',len(b)-len(a))
for peer,lead in [('wt','mean_wt'),('sca','mean_sca1'),('effect','delta'),('exact_p','p'),('bh_q','q'),('p_lower_bound','possible_min')]:
    maximum=max(abs(float(r[peer])-float(b[k][lead])) for k,r in a.items())
    print(peer,'max absolute difference',maximum)
    assert maximum<1e-8
for peer,lead in [('both','robust'),('single','one_total'),('trend_both','large')]:
    diff=sum(r[peer]!=b[k][lead] for k,r in a.items())
    print(peer,'discrepancies',diff)
a=index('missing_and_agreement.csv','gene','age');b=index(main/'concordance.csv','gene','timepoint')
assert a.keys()==b.keys()
for k,r in a.items():
    assert r['source_direction']==b[k]['source_direction']
    assert r['strict']==b[k]['strict_publisher_style_signal']
    for p,m in [('h5','h5'),('author','table')]:
        assert str(bool(r[p+'_log2_match']))==b[k][m+'_estimable']
        assert str(r[p+'_log2_match']=='True')==b[k][m+'_agree']
print('Concordance source flags and finite matches',len(a))
a=index('marker_coverage.csv','family','outcome','age')
b=index(main/'markers.csv','mapping','filter','outcome_family','outcome','timepoint')
for k,r in a.items():
    for p,m in [('h5','h5'),('author','table')]:
        row=b[(m,'original',*k)]
        assert r[p+'_WT']==row['wt_animal_count'] and r[p+'_SCA1']==row['sca1_animal_count']
        assert str(bool(row['delta']))==r['archived' if p=='h5' else 'author_n_ge2']
print('Original marker denominators and eligibility',len(a),'x 2 mappings')
import base64,json
j=json.loads(Path('../../record/author_github.json').read_text())
raw=next(Path('../disease/input/research').glob('open_data_v30*/metadata/github_notebook*.json'))
nb=json.loads(raw.read_text())
b64=base64.b64decode(nb['content'])
s=b64.decode().splitlines()
assert j['sha']==nb['sha']==hashlib.sha1(b'blob '+str(len(b64)).encode()+b'\0'+b64).hexdigest()
for r in j['records']:
    assert s[r['line']-1].strip()==r['source'].strip(),(r,s[r['line']-1])
print('Author GitHub blob and',len(j['records']),'snippets match',j['sha'])
