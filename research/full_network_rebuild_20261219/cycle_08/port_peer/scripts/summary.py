"""Quantify declared evidence scope and readout sensitivity from the stored checks."""
import os,pathlib,json,numpy as np
out=pathlib.Path(os.environ['OUT'])/'results'
src=pathlib.Path(os.environ['SRC'])
def read(name):return json.loads((out/name).read_text())
offline=read('offline_checks.json')
summary=dict(commit=(out.parent/'commit').read_text().strip(),biological_validation=False,animal_count=0,
    artifact_files_checked=len(offline)*2,archive_conditions=len(offline),
    exact_stat_mismatches=sum(v for row in offline.values() for k,v in row.items() if k.endswith('_mismatches')),
    relative_tolerance=1e-10,absolute_tolerance=0.,
    approximate_mismatches=sum(v['mismatch'] for row in offline.values() for v in row.values() if type(v) is dict),
    max_relative_error_by_array={k:max(v[k]['max_rel_delta_nonzero'] for v in offline.values() if k in v) for k in ('arrivals','combined','delivered','fixed_g','fixed_v','terminal')},
    zero_changes=sum(v['zero_mismatch'] for row in offline.values() for v in row.values() if type(v) is dict),
    cross_source_overlaps_in_archive=sum(v['collisions'] for v in offline.values()),
    grid_checks={},clock=read('clock_probes.json'),adversarial=read('short_probes.json'))
for token in ['1000','500','250']:
    tags=['zero','tiny','standard']
    names=[f'20261219-{token}-{label}' for label in tags]
    d=[dict(np.load(src/(name+'.npz'),allow_pickle=False)) for name in names]
    m=[json.loads((src/(name+'.json')).read_text()) for name in names]
    z,t,s=d
    rows=[]
    for name,a,r in zip(names,d,m):
        stats=offline[name]
        rows.append(dict(file=name,dt_ms=r['dt_ms'],raster_same_as_zero=bool(np.array_equal(z['tick'],a['tick']) and np.array_equal(z['gid'],a['gid'])),
            graph_identical_to_zero=bool(np.array_equal(z['delivered'][0],a['delivered'][0])),
            graph_contacts=stats['graph_contacts'],external_positive_calls=stats['positive_calls'],graph_bins=stats['graph_bins'],
            external_bins=stats['injected_bins'],external_area_per_target_nS_ms=stats['injected_area_nS_ms']/225.,
            prewindow_contacts=stats['prewindow_positive_contacts'],exactly_at_start=stats['at_start_tick'],exactly_at_stop=stats['at_stop_tick']))
    summary['grid_checks'][token]=rows
assert summary['approximate_mismatches']==summary['exact_stat_mismatches']==summary['zero_changes']==0
(out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
print(json.dumps(summary['grid_checks'],indent=2))
