"""Run the registered paired experiment. Resume only matching, intact records."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
from .run import CONFIG, ROOT, file_sha, run_id, run_trial, sources


def conditions(cfg):
    cases=[]
    for group in ('development','confirmation'):
        for seed in cfg[group+'_seeds']:
            for amp in cfg[group+'_mm']:
                for mode in cfg['mode_names']:
                    cases.append((seed,mode,amp,'base','live'))
            if group=='confirmation':
                cases.extend((seed,'MP',amp,'base','live') for amp in (-2,2))
    seed=cfg['development_seeds'][0]
    for clock_seed,amplitude in ((seed,2),(cfg['confirmation_seeds'][0],3)):
        for grid in ('legacy','neural','physics','exchange_ref','exchange_fine'):
            cases.extend((clock_seed,'MP',amp,grid,'live') for amp in (-amplitude,0,amplitude))
    cases.append((seed,'MP',2,'base','sensory_off'))
    cases.append((seed,'MP',2,'base','motor_replay'))
    return cases


def run_one(output,case):
    seed,mode,amplitude,grid,control=case
    donor=None
    if control=='motor_replay':
        donor=output/run_id(seed,mode,0,grid)
    return run_trial(output,seed,mode,amplitude,grid,control,donor)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jobs',type=int,default=4)
    p.add_argument('--output',type=Path,default=ROOT/'results')
    p.add_argument('--group',choices=['all','development','confirmation'],default='all')
    args=p.parse_args()
    if args.jobs<1:
        p.error("jobs must be positive")
    out=args.output.resolve()
    cfg=json.loads(CONFIG.read_text())
    hashes=sources()
    cases=conditions(cfg)
    if args.group!='all':
        cases=[x for x in cases if x[0] in cfg[args.group+'_seeds']]
    pending=[]
    for case in cases:
        target=out/run_id(*case)
        if not target.exists():
            pending.append(case)
        else:
            record=json.loads((target/'run.json').read_text())
            if (record['code_sha256']!=hashes or record['status']!='completed'
                or file_sha(target/'config_used.json')!=record['config_sha256']
                or any(file_sha(target/path)!=v for path,v in record['raw_sha256'].items())):
                raise ValueError(f'Stale or damaged prior run: {target}')
    # The motor replay consumes the completed zero condition.
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for replay in (False,True):
            futures={pool.submit(run_one,out,x):x for x in pending if (x[-1]=='motor_replay')==replay}
            for future in as_completed(futures):
                print(future.result(),flush=True)
    print(f"Verified or generated {len(cases)} conditions.",flush=True)

if __name__=='__main__':
    main()
