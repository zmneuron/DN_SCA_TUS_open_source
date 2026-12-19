"""Restore verified offline historical fixtures into an isolated tree and independently recount.

Use only the two historical timing artifacts and the ten archived simulated repeats.
No code, data or links are written to the source tree.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path
import h5py
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / 'research/open_data_v14_full_network_timing/derived/full_network_timing_audit.json'
INDEX = ROOT / 'data/archive-files.tsv'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore(source: Path):
    audit = json.loads(AUDIT.read_text())
    contract_path = ROOT / audit['contract']
    if sha(contract_path) != audit['contract_sha256']:
        raise ValueError('historical contract drift')
    contract = json.loads(contract_path.read_text())
    paths = [audit['result'], contract['scaffold_relative_path']]
    with INDEX.open() as f:
        index = {row['path']: row for row in csv.DictReader(f, delimiter='\t')}
    paths += sorted(k for k in index if Path(k).match(contract['repeat_glob']))
    if len(paths) != 12 or index[paths[0]]['sha256'] != audit['result_sha256']:
        raise ValueError('unexpected timing archive')
    entries = []
    for rel in paths:
        row = index[rel]
        src = (source / rel).resolve()
        dst = ROOT / rel
        if not src.is_relative_to(source.resolve()) or not dst.resolve().is_relative_to(ROOT / 'results'):
            raise ValueError('fixture path leaves the permitted tree')
        # Require a byte-for-byte match before accepting *either* copy.
        for p in (src, dst) if dst.exists() else (src,):
            if p.stat().st_size != int(row['bytes']) or sha(p) != row['sha256']:
                raise ValueError(f'archive digest mismatch for {p}')
        if not dst.exists():
            dst.parent.mkdir(exist_ok=True, parents=True)
            with dst.open('xb') as handle:
                handle.write(src.read_bytes())
            dst.chmod(0o400)
        if sha(dst) != row['sha256']:
            raise ValueError('fixture changed during copy')
        entries.append(row)
    return contract, paths, entries


def spikes(h, pop):
    keys = [k for k in h['recorders'] if k.startswith(pop['recorder_prefix'])]
    if len(keys) != 1:
        raise ValueError(keys)
    block = h['recorders'][keys[0]]
    gid = block['senders'][:].astype(int) - pop['gid_start']
    t = block['times'][:]
    if set(np.unique(gid)) != set(range(pop['count'])) or not np.isfinite(t).all() or t.min() < 0:
        raise ValueError('incomplete simulated roster or timing')
    return gid, t


def recount(cfg, scaffold, repeats):
    """Use incoming BSB chunks and population-wide discrete occupancy, independently of the legacy script."""
    conn = cfg['connectivity']
    pop = cfg['populations']
    a = cfg['analysis']
    if (a['time_resolution_ms'], a['event_window_ms'], a['baseline_window_ms'],
        a['primary_response_window_ms'], a['minimum_connected_pc_count']) != (1, 10, [-20,-5], [2,5],13):
        raise ValueError('unexpected frozen analysis')
    with h5py.File(scaffold, 'r') as h:
        g = h['connectivity'][conn['tag']]['inc']['0']
        pc = g['global_locs'][:,0].astype(int)
        dn = g['local_locs'][:,0].astype(int)
        # global_locs are local to each remote BSB chunk. Check displacements from placement.
        cuts = sorted((int(g.attrs[k]), k) for k in conn['source_chunk_ids'])
        for (offset, k), end in zip(cuts, [i for i,_ in cuts[1:]]+[len(pc)]):
            if not np.all((pc[offset:end] >= 0) & (pc[offset:end] < conn['source_chunk_sizes'][k])):
                raise ValueError('chunk address out of range')
            pc[offset:end] += sum(v for tag,v in conn['source_chunk_sizes'].items() if int(tag)<int(k))
    wires = np.zeros((pop['dn_e']['count'], pop['purkinje']['count']), dtype=np.float64)
    np.add.at(wires, (dn, pc), 1)
    if wires.max()!=1 or wires.sum()!=11250 or not np.all(wires.sum(axis=1)==50) or not np.all(wires.sum(axis=0)>0):
        raise ValueError('incomplete 50-to-1 mapping')
    rows = []
    for path in repeats:
        with h5py.File(path,'r') as h:
            src, st = spikes(h, pop['purkinje'])
            tgt, tt = spikes(h, pop['dn_e'])
        size = int(np.ceil(st.max())) + 2
        hist = np.zeros((len(wires.T),size+10),dtype=np.int32)
        hist[src, np.floor(st).astype(int)] = 1
        integral = np.pad(hist.cumsum(axis=1), ((0,0),(1,0)))
        counts = wires @ ((integral[:,10:] - integral[:,:-10]) > 0)
        until_onset = wires @ ((integral[:,2:] - integral[:,:-2]) > 0)
        latest = np.zeros(len(wires.T))
        np.maximum.at(latest, src, st)
        stop = np.floor(np.max(wires*latest,axis=1) - 10).astype(int)
        next_bin = np.zeros(len(wires),dtype=int)
        anchor = np.zeros_like(counts, dtype=bool)
        for tick in range(size):
            selected = (stop>=tick) & (next_bin<=tick) & (counts[:,tick]>=13)
            anchor[selected,tick] = True
            next_bin[selected] = tick+10
        indices, t = np.where(anchor)
        target_hist = np.zeros((len(wires),size+40),dtype=int)
        # ticks at exactly the boundary belong to the following interval
        np.add.at(target_hist, (tgt, np.floor(tt).astype(int)+20), 1)
        cumulative = np.pad(target_hist.cumsum(axis=1), ((0,0),(1,0)))
        effect = ((cumulative[indices,t+25]-cumulative[indices,t+22])/0.003
                  -(cumulative[indices,t+15]-cumulative[indices,t])/0.015)
        rows.append({'repeat':path.name,'events':int(len(t)),
                     'difference_hz':float(effect.mean()),'left_truncated':int((t<20).sum()),
                     'complete_baseline_difference_hz':float(effect[t>=20].mean()),
                     'threshold_satisfied_before_response':int((until_onset[indices,t]>=13).sum()),
                     'unobserved_future_needed_for_trigger_fraction':float((until_onset[indices,t]<13).mean())})
    return rows


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source-root',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    cfg, paths, entries=restore(args.source_root)
    ref=json.loads((ROOT/paths[0]).read_text())
    if ref['scaffold_sha256']!=entries[1]['sha256'] or ref['contract_sha256']!=sha(ROOT/ref['contract']):
        raise ValueError('source hash mismatch')
    rows=recount(cfg,ROOT/paths[1],[ROOT/k for k in paths[2:]])
    bs=cfg['analysis']['bootstrap']
    values=np.array([r['difference_hz'] for r in rows])
    rng=np.random.default_rng(bs['seed'])
    ci=np.quantile(rng.choice(values,(bs['replicates'],len(values))).mean(1),[.025,.975])
    old=ref['seed_metrics']
    checks={'count': len(old)==len(rows)==10,
            'event_count': all(r['events']==o['event_count'] for r,o in zip(rows,old)),
            'repeats': all(r['repeat']==Path(o['path']).name for r,o in zip(rows,old)),
            'effects': bool(np.allclose(values,[r['seed_effect_hz'] for r in old],rtol=0,atol=1e-9)),
            'bootstrap': bool(np.allclose(ci,ref['bootstrap_ci_hz'],rtol=0,atol=1e-9))}
    result={'schema':'network-archive-recount/1','evidence_label':'historical_simulated',
            'contract_sha256':ref['contract_sha256'],'archive_index_sha256':sha(INDEX),'files':entries,
            'rows':rows,'checks':checks,'bootstrap_ci_hz':ci.tolist(),'same_sign_seeds':int((np.sign(values)==np.sign(np.median(values))).sum()),
            'left_truncated_events':sum(r['left_truncated'] for r in rows),
            'total_events':sum(r['events'] for r in rows),
            'known_by_response_onset':sum(r['threshold_satisfied_before_response'] for r in rows),
            'signed_inhibitory_gate_passed':bool(all(checks.values()) and ci[1]<0 and np.count_nonzero(values<0)>=7),
            'biological_validation':False,'claim_boundary':'Historical replay check. The trigger uses up to 10 ms of PC history relative to an anchor before a 2-5 ms response. No direct pathway identification.'}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x') as handle:
        json.dump(result,handle,indent=2,allow_nan=False)
        handle.write('\n')
    print(checks,ci,result['left_truncated_events'],result['total_events'],result['known_by_response_onset'])
    return int(not all(checks.values()))

if __name__=='__main__':
    raise SystemExit(main())
