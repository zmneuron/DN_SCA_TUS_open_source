"""Private, independent cycle 09 probes. Every scored trial is generated here."""
import hashlib, json, math, sys, tempfile, os
from dataclasses import asdict, replace
from pathlib import Path
from fractions import Fraction
from dn_sca_tus.full_network.beam import BeamPolicy, TrialSlot, beam_plan, evaluate_beam
from dn_sca_tus.full_network.body import frame_summary
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.file_access import SourceHandoff, handoff_bytes, stage_sources

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'research/full_network_rebuild_20261219/cycle_09/beam_01'
COMMIT='413a4bd9305b65b9de8b7d7e2ac898cd8695f683'
evidence=[]
def sha(b):
    return hashlib.sha256(b).hexdigest()
def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def check(name, verdict, **facts):
    evidence.append({'case':name,'verdict':verdict, **facts})
def same(a,b):
    if isinstance(b,dict):
        return isinstance(a,dict) and all(k in a and same(a[k],v) for k,v in b.items())
    if isinstance(b,(tuple,list)):
        return isinstance(a,(tuple,list)) and len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if type(b) in (float,Fraction): return type(a) in (float,int) and abs(a-float(b))<=1e-10
    return type(a) is type(b) and a==b
def compare(name, observed, expected):
    check(name, 'pass' if same(observed,expected) else 'failure',observed=observed,expected=expected)

def policy(n):
    return BeamPolicy(n,n,83,2,12,1,81,3,6,25,.1,.01,sha(b'phantom-metric'),sha(b'synthetic_manual-09'))
def make_step(index,tag,t):
    s=tag in 'CS'
    return dict(step_id=index,limb='LH' if index%2 else 'RH',attempt_s=t,
           contact_s=t+.1 if s else None,off_s=t+.4 if s else None,
           outcome={'C':'secure','X':'unjudgeable','S':'slip','M':'miss'}[tag],
           slip_times_s=[t+.2,t+.3] if tag=='S' else [],
           missing_reason='camera_blocked' if tag=='X' else None)
def make_doc(slot,owner,tag,digest,p):
    term,pattern=tag.split('/')
    t=11+12*(slot.ordinal-1)+(50 if slot.phase=='post' else 0)
    started=term not in ('refused','not_collected','technical_failure')
    absent=term in ('not_collected','technical_failure')
    details=dict(clock_id='rig-'+owner.animal_id,intervention_start_s=35,intervention_stop_s=55,
                 sync_error_s=.003,observer_id='rater-X',blinded=True,release_s=t-1,
                 start_s=t if started else None,end_s=t+(6 if term=='timeout' else 3),
                 progress_cm=80 if term=='completed' else 12 if started else None)
    if absent: details=dict.fromkeys(details)
    return dict(**asdict(slot),schema='beam-trial/1',plan_sha256=digest,
          original_sha256=sha(('fabricated-original-'+slot.sample_id).encode()),
          condition=owner.condition,split=owner.split,identity_status='confirmed',preparation='synthetic',
          evidence_label='synthetic',calibration_sha256=p.calibration_sha256,
          annotation_manual_sha256=p.annotation_manual_sha256,terminal=term,
          status_reason='synthetic-reason' if absent or term in ('incomplete','other_failure') else None,
          steps=[make_step(i+1,x,t+i*.5) for i,x in enumerate(pattern)],frames=[],intervals=[],**details)
def make_frame(d,i,t,contact,vel=3,limb='LH'):
    key={k:d[k] for k in ('animal_id','sample_id','unit_id','phase','ordinal')}
    return dict(**key,frame=i,time_s=t,limb=limb,position_cm=3 if contact is not None else None,
                velocity_cm_s=vel if contact is not None else None,contact=contact,
                missing_reason='blocked' if contact is None else None)
DEFAULT=(('Q','H_sham',('completed/C','completed/S')),)
def prepare(folder,table=DEFAULT,edit=None,policy_edit=None):
    p=policy(len(table[0][2])//2)
    if policy_edit: p=policy_edit(p)
    cohort=Cohort(tuple(Animal(a,'litter-'+a,'pilot',c,'B0') for a,c,_ in table), 'synthetic')
    slots=[TrialSlot(a,f'{a}-{phase}-{i}',f'{a}-{phase}-run{i}',phase,i)
           for a,_,_ in table for phase in ('pre','post') for i in range(1,p.pre_trials+1)]
    plan=beam_plan(cohort,p,slots,split='pilot',action='synthetic_audit')
    digest=sha(encode(plan))
    files={}
    samples=[]
    for i,(slot,spec) in enumerate(zip(slots,[x for _,_,lst in table for x in lst])):
        owner=cohort.resolve(slot.animal_id)
        doc=make_doc(slot,owner,spec,digest,p)
        if edit: edit(i,doc)
        payload=encode(doc)
        path=folder/(slot.sample_id+'.json')
        path.write_bytes(payload)
        files[slot.sample_id]=path
        samples.append(Sample(slot.sample_id,slot.animal_id,'beam_trial','synthetic',sha(payload),
            doc['identity_status'],'synthetic',slot.unit_id,original_sha256=doc['original_sha256']))
    reg=cohort.register(samples)
    inventory=handoff_bytes(reg,beam_files=files)
    return reg,dict(plan=plan,plan_sha256=digest,files=files,handoff=SourceHandoff(inventory,sha(inventory)))

def run(folder,*args,**kwargs):
    reg,opts=prepare(folder,*args,**kwargs)
    return evaluate_beam(reg,**opts)

def independent_ratios(folder):
    table=(
        ('R1','H_sham',('completed/M','completed/CCC','fall/CX','incomplete/S')),
        ('R2','H_sham',('timeout/S','refused/','completed/C','technical_failure/')),
        ('R3','H_sham',('completed/CC','not_collected/','completed/XX','not_collected/')),
        ('J1','H_TUS',('refused/','refused/','technical_failure/','not_collected/')),
        ('J2','H_TUS',('completed/C','fall/CM','completed/M','timeout/S')),
        ('J3','H_TUS',('other_failure/','incomplete/','refused/','refused/')))
    report=run(folder,table)
    animals={r['animal_id']:r for r in report['animals']}
    sham=report['by_condition']['H_sham']
    active=report['by_condition']['H_TUS']
    def project(d,keys):
        return {k:d[k] for k in keys.split()}
    compare('phase_pooling_R1',project(animals['R1']['pre'],'valid_steps affected_steps affected_bounds'),
            dict(valid_steps=4,affected_steps=1,affected_bounds=[.25,.25]))
    compare('fall_incomplete_slips_R1',project(animals['R1']['post'],'valid_steps affected_steps unjudgeable affected_bounds counts'),
        dict(valid_steps=2,affected_steps=1,unjudgeable=1,affected_bounds=[1/3,2/3],counts={'slip_events':2,'slipped_steps':1}))
    compare('sham_mouse_weights',sham['metrics']['affected_fraction'],
        dict(n_paired=2,n_unpaired=1,paired_ids=['R1','R2'],pre={'n':3,'mean':5/12,'paired_mean':5/8},
             post={'n':2,'mean':.25,'paired_mean':.25},mean_paired_change=-3/8,
             unpaired={'R3':{'post':'all_hind_candidates_unjudgeable'}}))
    compare('sham_bounds_different_support',project(sham,'n_with_bounds bounded_ids affected_change_bounds'),
        dict(n_with_bounds=3,bounded_ids=['R1','R2','R3'],affected_change_bounds=[-11/36,5/36]))
    compare('paired_endpoint_denominators',
       {k:sham['metrics'][k]['n_paired'] for k in sham['metrics']},
       {'affected_fraction':2,'completion_fraction':3,'refusal_fraction':3,'fall_given_start':3,
        'judgeable_fraction':3,'median_crossing_s':1,'median_speed_cm_s':1,
        'pause_s_per_start':3,'drag_union_s_per_start':3})
    compare('rate_denominators',animals['R2']['pre']['metrics'],
            {'completion_fraction':0.,'refusal_fraction':.5,'fall_given_start':0.,'affected_fraction':1.})
    compare('fall_denominator_and_crossing',animals['R1']['post']['metrics'],
            {'completion_fraction':0.,'refusal_fraction':0.,'fall_given_start':.5,
             'median_crossing_s':None,'median_speed_cm_s':None})
    compare('all_hidden_proportion',animals['R3']['post']['metrics'],
            {'affected_fraction':None,'judgeable_fraction':0.})
    compare('no_observation',animals['J1']['post']['metrics'],dict.fromkeys(sham['metrics']))
    compare('no_start',animals['J1']['pre']['metrics'],
            {'fall_given_start':None,'completion_fraction':0.,'refusal_fraction':1.,'affected_fraction':None})
    compare('no_candidates',animals['J3']['pre']['metrics'],
            {'affected_fraction':None,'judgeable_fraction':None,'fall_given_start':0.})
    compare('active_unpaired_reasons',active['metrics']['affected_fraction']['unpaired'],
            {'J1':{'pre':'no_started_trials','post':'no_observed_trials'},
             'J3':{'pre':'no_hind_candidates','post':'no_started_trials'}})
    compare('contrast',report['contrasts']['H']['affected_fraction'],
            {'n_active':1,'n_sham':2,'active_minus_sham_change':25/24})
    compare('absent_contrast',report['contrasts']['D']['affected_fraction'],
            {'n_active':0,'n_sham':0,'active_minus_sham_change':None})
    compare('no_elevation',project(report,'generated neural_prediction biological_validation verified_origin'),
            {'generated':False,'neural_prediction':False,'biological_validation':False,'verified_origin':None})

def time_windows():
    key=dict(animal_id='P',sample_id='Tiny',unit_id='Trial',phase='pre',ordinal=1)
    # Only the first two intervals survive. The last adjacent interval exceeds the threshold by 1 microsecond.
    for shift in (0,10000):
        rows=[make_frame(key,i,shift+t,c,v) for i,t,c,v in [
             (0,0.,1,-3),(1,.03,0,1),(2,.09,1,-1),(3,.13,None,0),
             (4,.18,0,7),(6,.23,1,3),(7,.330001,1,3)]]
        q=frame_summary(rows,identity=key,begin_s=shift,stop_s=shift+.5,max_gap_s=.1)
        compare('gap_clock_'+str(shift),q['LH'],dict(valid_intervals=2,visible_samples=6,
            covered_s=.09,uncovered_s=.41,contact_fraction=1/3,mean_velocity_cm_s=-1/3))
        compare('unseen_leg_'+str(shift),q['RH'],dict(covered_s=0.,uncovered_s=.5,
            contact_fraction=None,mean_velocity_cm_s=None))
    for label,series in [('one',[(0,0,1)]),('occlusion',[(0,0,1),(1,.05,None),(2,.10,0)]),
                         ('gap',[(0,0,1),(2,.05,0)])]:
        q=frame_summary([make_frame(key,*x) for x in series],identity=key,begin_s=0,stop_s=.3,max_gap_s=.1)
        compare(label+'_no_interpolation',q['LH'],dict(covered_s=0.,uncovered_s=.3,
            contact_fraction=None,mean_velocity_cm_s=None))

def probes(folder):
    def probe(name,edit,kind='reject',table=DEFAULT):
        def first(i,d):
            if i==0: edit(d)
        try:
            r=run(folder,table,edit=first)
        except ValueError as e:
            check(name,'pass' if kind in ('reject','conflict') else ('boundary' if kind=='boundary' else 'failure'),
                  accepted=False,message=str(e))
            return
        row=r['trials'][0]
        check(name,{'accept':'pass','reject':'failure','conflict':'conflict','boundary':'boundary'}[kind],
              accepted=True,trial={k:row[k] for k in ('terminal','start_s','end_s','valid_steps','affected_steps',
                                                     'slipped_steps','slip_events','missed_contacts')},
              LH=row['trajectory']['LH'] if row['trajectory'] else None,
              pre=r['animals'][0]['pre']['metrics']['affected_fraction'],
              input=json.loads((folder/'Q-pre-1.json').read_bytes()))
    probe('secure_consistent',lambda d:d.update(frames=[make_frame(d,i,11.2+.05*i,1) for i in (0,1)]),'accept')
    probe('secure_vs_visible_zero_contact',lambda d:d.update(frames=[make_frame(d,i,t,0) for i,t in enumerate((11.2,11.25))]),'conflict')
    def miss_in_stance(d):
        d.update(steps=[make_step(1,'M',11.2)],frames=[make_frame(d,i,t,1) for i,t in enumerate((11.15,11.2,11.25))])
    probe('miss_vs_continuous_visible_contact',miss_in_stance,'conflict')
    probe('secure_with_only_invisible_frames',lambda d:d.update(frames=[make_frame(d,i,t,None) for i,t in enumerate((11.2,11.25))]),'boundary')
    probe('slip_at_contact',lambda d:d['steps'][0].update(outcome='slip',slip_times_s=[11.1]),'boundary')
    probe('slip_at_off',lambda d:d['steps'][0].update(outcome='slip',slip_times_s=[11.4]),'boundary')
    probe('slip_after_off',lambda d:d['steps'][0].update(outcome='slip',slip_times_s=[11.40001]))
    probe('slip_before_contact',lambda d:d['steps'][0].update(outcome='slip',slip_times_s=[11.09999]))
    probe('slip_repetition',lambda d:d['steps'][0].update(outcome='slip',slip_times_s=[11.2,11.2]))
    probe('unclear_step_without_reason',lambda d:d['steps'][0].update(outcome='unjudgeable',off_s=None,contact_s=None))
    probe('timeout_before_threshold',lambda d:d.update(terminal='timeout',progress_cm=18))
    probe('incomplete_at_timeout',lambda d:d.update(terminal='incomplete',progress_cm=14,status_reason='still_walking',end_s=17),'boundary')
    probe('incomplete_after_timeout',lambda d:d.update(terminal='incomplete',progress_cm=14,status_reason='still_walking',end_s=17.01))
    probe('wrong_intervention',lambda d:d.update(intervention_start_s=13.999))
    probe('frame_after_end',lambda d:d.update(frames=[make_frame(d,4,14.001,1)]))
    probe('frame_clock_cross_feet',lambda d:d.update(frames=[make_frame(d,4,11.25,1),make_frame(d,4,11.26,1,limb='RH')]))
    probe('wrong_phase',lambda d:d.update(phase='post'))
    probe('wrong_animal',lambda d:d.update(animal_id='J'))
    probe('shared_original',lambda d:d.update(original_sha256=sha(b'fabricated-original-Q-post-1')))
    probe('overlap_drag',lambda d:d.update(intervals=[dict(kind='drag',limb='LH',start_s=t,stop_s=t+.5) for t in (11,11.25)]))
    def intervals(i,d):
        if i==0:
            d.update(intervals=[dict(kind='drag',limb=leg,start_s=a,stop_s=b)
                 for leg,a,b in [('LH',11,12.5),('RH',11.125,11.5),('RH',12.25,13),('LF',12.5,13.25)]])
    q=run(folder,edit=intervals)['trials'][0]
    compare('drag_union',{k:q[k] for k in ('drag_union_s','drag_limb_s','drags')},
            dict(drag_union_s=2.25,drag_limb_s=3.375,drags=4))

def permissions(folder):
    reg,opts=prepare(folder)
    tracked={os.fspath(x) for x in opts['files'].values()}
    opened=[]
    def monitor(event,args):
        if event=='open' and args[0] in tracked: opened.append(Path(args[0]).name)
    sys.addaudithook(monitor)
    for label,split,group,action in [
        ('synthetic','held_out','H_sham','synthetic_audit'),
        ('synthetic','final_confirmatory','D_TUS','synthetic_audit'),
        ('animal','pilot','D_TUS','pilot'),('public-neighbor','train','D_TUS','fit'),
        ('pending','pilot','H_sham','synthetic_audit'),
        ('animal','pilot','H_sham','synthetic_audit'),
        ('synthetic','pilot','D_TUS','pilot'),('synthetic','train','H_sham','select')]:
        name='denied_'+'.'.join((label,split,group,action))
        co=Cohort((Animal('Q','litter-Q',split,group,'B0'),),label)
        trialreg=co.register([replace(s,evidence_label=label,preparation='synthetic' if label=='synthetic' else 'behavior') for s in reg.samples])
        plan=dict(opts['plan'],cohort_sha256=sha(encode(asdict(co))),origin=label,split=split,action=action)
        test=dict(opts,plan=plan,plan_sha256=sha(encode(plan)))
        opened.clear()
        try:
            evaluate_beam(trialreg,**test)
        except ValueError as error:
            check(name,'pass' if not opened else 'failure',opens=list(opened),message=str(error))
        else:
            check(name,'failure',opens=list(opened),message='unexpected success')
        if label=='pending':
            try:
                pins,origin=stage_sources(trialreg,None,beam_files=opts['files'])
            except ValueError as error:
                check('pending_low_level_staging','pass',message=str(error))
            else:
                check('pending_low_level_staging','boundary',pins=len(pins),mode=origin['mode'],opens=list(opened))
    opened.clear()
    try:
        evaluate_beam(reg,**dict(opts,handoff=SourceHandoff(b'{}',sha(b'{}'))))
    except ValueError as e:
        check('wrong_handoff','pass' if not opened else 'failure',opens=list(opened),message=str(e))
    else: check('wrong_handoff','failure')
    opened.clear()
    evaluate_beam(reg,**opts)
    compare('authorized_positive_control',sorted(opened),['Q-post-1.json','Q-pre-1.json'])

def archive_spot():
    met=json.loads((BASE/'sha256.json').read_bytes())
    def fetch(key):
        content=(BASE/key).read_bytes()
        assert sha(content)==met[key]['sha256'] and len(content)==met[key]['bytes']
        return json.loads(content)
    record=fetch('baseline/annotations/A-pre-2.json')
    summary=fetch('baseline/summary.json')
    item=next(r for r in summary['trials'] if r['sample_id']==record['sample_id'])
    step=record['steps'][0]
    frame=record['frames'][1]
    assert step['limb']==frame['limb']=='LH'
    assert step['contact_s']+record['sync_error_s']<frame['time_s']<step['off_s']-record['sync_error_s']
    assert step['outcome']=='secure' and frame['contact']==0
    check('archived_joint_label_check','conflict',file='baseline/annotations/A-pre-2.json',
          verified_manifest_entries=2,step=step,frame=frame,sync_error_s=record['sync_error_s'],
          archived_valid_steps=item['valid_steps'],archived_affected_steps=item['affected_steps'],
          archived_contact_fraction=item['trajectory']['LH']['contact_fraction'])

def numeric_edge(folder):
    def edit(i,d):
        d.update(progress_cm=1e308,end_s=d['start_s']+1)
    r=run(folder,(('Q','H_sham',('completed/C',)*4),),edit=edit,
            policy_edit=lambda p:replace(p,start_line_cm=0,finish_line_cm=1e308,length_cm=1e308))
    speed=r['animals'][0]['pre']['metrics']['median_speed_cm_s']
    check('extreme_finite_median','pass' if math.isfinite(speed) else 'numeric_limit',
          input_speed=[t['speed_cm_s'] for t in r['trials'][:2]],median=str(speed),
          scope='deliberately nonphysical numerical stress only')

with tempfile.TemporaryDirectory(dir=HERE) as temp:
    work=Path(temp)
    independent_ratios(work)
    time_windows()
    probes(work)
    numeric_edge(work)
    permissions(work)
    archive_spot()
from collections import Counter
totals=dict(Counter(item['verdict'] for item in evidence))
result=dict(commit=COMMIT,synthetic_only=True,archive_evaluations=0,counts=totals,results=evidence)
(HERE/'results.json').write_text(json.dumps(result,indent=2,allow_nan=False,ensure_ascii=False)+'\n')
(HERE/'failures.json').write_text(json.dumps([x for x in evidence if x['verdict']!='pass'],indent=2,allow_nan=False,ensure_ascii=False)+'\n')
print(COMMIT)
print(f'{len(evidence)} checks',totals)
for x in evidence:
    print(x['verdict'],x['case'])
