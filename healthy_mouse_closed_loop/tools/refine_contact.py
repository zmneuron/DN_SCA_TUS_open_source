"""Isolate body integration error with fixed real motor history and common TD0 command."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from model.body import Body
from model.protocol import ContactTracker,base_speed,displacement,integer_steps


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(2**20),b""):h.update(b)
    return h.hexdigest()


def read(path):return json.loads(path.read_text())


def event_summary(track,base_event,target,deadline,pitch):
    origin=base_event["confirm_ms"]
    old=[e for e in track.confirmed if e["confirm_ms"]<=origin]
    # A common physical actuator schedule need not remain synchronized with support on a refined grid.
    # Keep both raw first post-trigger contact and the contact after homologous TD0.
    near=[e for e in track.confirmed if abs(e["confirm_ms"]-origin)<=100 and e["rung"]==base_event["rung"]]
    matched=min(near,key=lambda e:abs(e["confirm_ms"]-origin)) if near else None
    first=next((e for e in track.confirmed if origin<e["confirm_ms"]<=deadline),None)
    following=next((e for e in track.confirmed if matched and max(matched["confirm_ms"],origin)<e["confirm_ms"]<=deadline),None)
    def decorate(e):
        if e is None:return None
        error=e["x_mm"]-(e["wheel_mm"]+target*pitch)
        return {**e,"error_to_fixed_target_mm":error}
    return dict(last_confirmed_at_or_before_original_trigger=old[-1] if old else None,
                homologous_td0_within_100_ms_same_rung=matched,
                first_confirmed_after_original_trigger=decorate(first),
                confirmed_td1_following_homologous_support=decorate(following),
                first_release_after_original_trigger_ms=next((v for v in track.release_times if v>origin),None),
                has_post_trigger_support=first is not None)


def replay_for_grid(args):
    results,dt=args
    exchange=.5;stop=18000.
    result={}
    for motor in ("zero","pos2"):
        donor=results/f"s101_MP_{motor}_base"
        cfg=read(donor/"config_used.json")
        check=read(donor/"run.json")["code_sha256"]
        for key in ("model/body.py","model/body_kernel.c","model/body_parameters.json","model/protocol.py"):
            if sha(ROOT/key)!=check[key]:raise ValueError(f"Frozen body does not match {key}")
        events=read(donor/"raw/events.json")
        p=cfg["protocol"]
        trigger=events["td0"];origin=trigger["confirm_ms"];target=events["target_rung"]
        with np.load(donor/"raw/signals.npz") as f:
            commands=f["applied_counts"][:integer_steps(stop,exchange)]
        trajectories={}
        for amp in (0,2):
            official_name={("zero",0):"s101_MP_zero_base",("zero",2):"s101_MP_pos2_base_motor_replay",
                           ("pos2",2):"s101_MP_pos2_base"}.get((motor,amp))
            body=Body(dt_ms=dt,parameters=cfg["body"])
            track=ContactTracker(p,exchange)
            obs=body.observe();sequence=[obs["wheel_mm"]]
            base_verify=None; load_at_trigger=None
            if dt==.25 and official_name:
                ref=results/official_name
                re=read(ref/"raw/events.json")
                with np.load(ref/"raw/signals.npz") as f:
                    keys=("x_mm","z_mm","q_rad","rung_id","contact","load_N","wheel_mm","emg")
                    saved={k:f[k][:int(stop/p["trace_ms"])+1] for k in keys}
                    assert np.array_equal(commands,f["applied_counts"][:len(commands)])
                base_verify={k:True for k in keys}
            for i,counts in enumerate(commands):
                t=i*exchange
                cmd=base_speed(t+exchange/2,p)
                if t>=origin:
                    lag=t-origin
                    delta=displacement(lag+exchange,amp,p["transition_ms"])-displacement(lag,amp,p["transition_ms"])
                    cmd-=1000*delta/exchange
                obs=body.advance(exchange,counts,cmd)
                track.update(i+1,obs)
                sequence.append(obs["wheel_mm"])
                if (i+1)*exchange==origin:load_at_trigger=dict(contact=[bool(x) for x in obs["contact"]],LF_load_N=float(obs["load_N"][0]))
                if base_verify is not None and (i+1)%integer_steps(p["trace_ms"],exchange)==0:
                    j=round((i+1)*exchange/p["trace_ms"])
                    for k in keys:
                        base_verify[k]&=bool(np.array_equal(np.asarray(obs[k]).astype(saved[k].dtype),saved[k][j]))
            summary=event_summary(track,trigger,target,origin+p["outcome_horizon_ms"],p["rung_pitch_mm"])
            if base_verify is not None:
                assert all(base_verify.values()) and summary["homologous_td0_within_100_ms_same_rung"]==re["td0"]
                followed=summary["confirmed_td1_following_homologous_support"]
                assert re["td1"]==({k:followed[k] for k in re["td1"]} if followed is not None else None)
            result[motor+str(amp)]={"motor_donor":donor.name,"amplitude_mm":amp,"physical_grid_ms":dt,
                                "official_comparator":official_name if dt==.25 else None,"base_sample_exact_fields":base_verify,
                                "exchange_ms":exchange,"command_trigger_ms":origin,"target_rung":target,
                                "physical_state_at_original_trigger":load_at_trigger,**summary}
            trajectories[amp]=np.array(sequence)
        diff=trajectories[2]-trajectories[0]
        when=np.arange(len(diff))*exchange
        i=int(np.flatnonzero((when>=origin)&(diff>=.02))[0])
        idx=round((origin+100)/exchange)
        p2=result[motor+"2"]
        p2["paired_mechanical_onset"]={"threshold_mm":.02,"first_sample_ms":float(when[i]),
                     "bracket_ms":[float(when[i-1]),float(when[i])],
                     "paired_zero_same_applied_motor_counts":True,
                     "offset_100ms_mm":float(diff[idx]),"offset_120ms_mm":float(diff[round((origin+120)/exchange)])}
        a=result[motor+"0"]["confirmed_td1_following_homologous_support"]
        b=p2["confirmed_td1_following_homologous_support"]
        p2["wave_minus_zero_td1_mm"]=None if not a or not b else b["error_to_fixed_target_mm"]-a["error_to_fixed_target_mm"]
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--results",type=Path,default=ROOT/"results")
    parser.add_argument("--output",type=Path,default=ROOT/"results/contact_refinement.json")
    args=parser.parse_args(); grids=(.25,.125,.0625,.03125)
    with ProcessPoolExecutor(max_workers=4) as pool: rows=list(pool.map(replay_for_grid,[(args.results,dt) for dt in grids]))
    files={"script":sha(Path(__file__)),"body.py":sha(ROOT/"model/body.py"),"body_kernel.c":sha(ROOT/"model/body_kernel.c"),
           "body_parameters.json":sha(ROOT/"model/body_parameters.json"),"model/protocol.py":sha(ROOT/"model/protocol.py")}
    for name in ("s101_MP_zero_base","s101_MP_pos2_base","s101_MP_pos2_base_motor_replay"):
        for fn in ("model","raw"):
            rel="run.json" if fn=="model" else "raw/signals.npz"
            files[name+"/"+rel]=sha(args.results/name/rel)
    out=dict(method="18 s forward body integration from zero, fixed frozen applied motor counts versus integrated donors; same 0.5 ms exchange with original TD0 pulse schedule across grids. No recomputation of neural output. Settled wheel offset threshold of 0.02 mm is an engineering observation threshold, not animal measurement resolution. ContactTracker uses the frozen published dwell/unload rules.",
             diagnostic="Scores supplied both for first support after original trigger and for TD1 after matching TD0 by same rung within 100 ms. New threshold or matching choices are diagnostic only.",
             physics_grids_ms=grids,inputs_sha256=files,by_grid=[list(r.values()) for r in rows])
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(out,allow_nan=False,indent=2)+"\n")


if __name__=="__main__":main()
