"""Direct interface tests. No network objects or in-place changes to archived receipts."""
import ast
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
import sys
import warnings

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from numerics import SRC, SMALL, DT, emit, neural, ports, sp, ep


def extract(filename,name,context):
    path = SRC/filename
    node, = [n for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name]
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),context)
    return context[name],node


def pack():
    raw = np.zeros((5,3,7))
    raw[0,0]=[3,3.,.35,4,3.,5.,1.]
    data=dict(delivered=np.zeros((3,5,3,7)),arrivals=np.zeros((2,5,4,2)))
    data['delivered'][0]=raw
    data['arrivals'][0,0,0]=[3.,3.]
    return raw,data


def probe(test,mode,func,should_reject=True):
    with warnings.catch_warnings(record=True) as logs:
        warnings.simplefilter('always')
        try:
            value=func()
            rejected=False
            detail=str(value)
        except (ValueError,TypeError,ArithmeticError,RuntimeError,IndexError) as exc:
            rejected=True
            detail=f"{type(exc).__name__} {exc}"
        emit(test,mode=mode,rejected=rejected,expected_reject=should_reject,
             pass_check=rejected==should_reject,detail=detail,warnings=[str(w.message) for w in logs])


def clocks():
    ticks,_=extract('runner.py','_declared_ticks',{'Fraction':Fraction,'_ticks':neural._ticks})
    fn, = [n for n in ast.parse((SRC/'mechanism.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='four_network_exchange_raw']
    calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
            and n.func.id in ('port_endpoints','source_endpoints')]
    assert len(calls)==2 and all(ast.unparse(n.args[-1])=='duration_ms - start_ms' for n in calls)
    span=compile(ast.Expression(calls[0].args[-1]),'mechanism.py','eval')
    for start,stop,block in [(0.,.1,.1),(.2,.3,.1),(.5,1.,.5)]:
        begin=ticks(start,DT) if start else 0
        end=ticks(stop,DT)
        assert (ticks(start,block) if start else 0) * ticks(block,DT)==begin
        assert ticks(stop,block)*ticks(block,DT)==end
        assert ep._grid(stop,DT)-ep._grid(start,DT)==end-begin
        width=eval(span,dict(duration_ms=stop,start_ms=start))
        honest=(end-begin)*DT
        raw,data=pack()
        raw.fill(0.)
        for array in data.values():
            array.fill(0.)
        assert ports.port_endpoints(raw,SMALL,DT,honest)['ex_positive_bin_rate_hz'][0]==0.
        assert sp.source_endpoints(data,SMALL,DT,honest)['graph_ex_positive_bin_rate_hz'][0]==0.
        emit('window',start=start,stop=stop,block=block,begin=begin,end=end,width=width,grid_duration=honest)
        probe('port_window','declared_grid',lambda:ports.port_endpoints(
            raw,SMALL,DT,width)['ex_positive_bin_rate_hz'][0],False)
        probe('source_window','declared_grid',lambda:sp.source_endpoints(
            data,SMALL,DT,width)['graph_ex_positive_bin_rate_hz'][0],False)


def direct():
    for label,col,value,key in [
        ('clock_outside_span',4,8.,'interval_mean_ms'),
        ('fractional_clock',3,3.5,'interval_mean_ms'),
        ('unattainable_second_moment',5,6.,'interval_cv'),
        ('impossible_peak',6,4.,'mean_peak_per_positive_bin_nS'),
        ('fractional_count',0,2.5,'positive_bins'),
        ('masked_positive_count',0,3.,'positive_bins'),
        ('masked_negative_area',2,-1.,'area_nS_ms')]:
        raw,_=pack()
        raw[0,0,col]=value
        if label=='clock_outside_span':
            raw[0,0,5]=32.
        if label.startswith('masked'):
            raw=np.ma.array(raw,mask=False)
            raw.mask[0,0,col]=True
        probe(label,'direct_port',lambda:ports.port_endpoints(raw,SMALL,DT,.5)['ex_'+key][0])
    for label in ('negative_graph_count','fractional_graph_count','masked_graph_count',
                  'surrogate_outside_vl','injected_on_wrong_port','unsupported_lat_contact',
                  'discard_extra_origin'):
        _,data=pack()
        key='graph_ex_contacts'
        if label=='negative_graph_count':
            data['arrivals'][0,0,0,0]=-2.
        if label=='fractional_graph_count':
            data['arrivals'][0,0,0,0]=3.5
        if label=='masked_graph_count':
            data['arrivals']=np.ma.array(data['arrivals'],mask=False)
            data['arrivals'].mask[0,0,0,0]=True
        if label=='surrogate_outside_vl':
            data['delivered'][2,0,0]=data['delivered'][0,0,0]
            key='surrogate_ex_positive_bins'
        if label=='injected_on_wrong_port':
            data['delivered'][1,0,1]=data['delivered'][0,0,0]
            data['arrivals'][1,0,1]=[3.,3.]
            key='injected_in_calls'
        if label=='unsupported_lat_contact':
            data['arrivals'][0,0,3]=[3.,3.]
            key='graph_latin_contacts'
        if label=='discard_extra_origin':
            data['delivered']=np.concatenate([data['delivered'],data['delivered'][:1]])
        probe(label,'direct_source',lambda:sp.source_endpoints(data,SMALL,DT,.5)[key][0])
    for label,x in [('masked_cell',np.ma.array([1.,9.,3.,4.,5.],mask=[False,True,False,False,False])),
                    ('overflow_mean',np.full(5,1e308)),('infinite_cell',np.full(5,np.inf))]:
        cells={'active_fraction':np.zeros(5),'ex_area_nS_ms':x}
        def summary():
            row=ep.summarize_cells(cells,SMALL)['total']
            return row['ex_area_nS_ms'],row['n_ex_area_nS_ms']
        probe(label,'direct_aggregate',summary)


def exported():
    # Test the actual equality boundary against a fixture with a fixed reference copy.
    # There is no native handle and the test cannot stand for an end-to-end run.
    original,data=pack()
    ref=SimpleNamespace(_observation_start=0,_source_start=0,_observation=original,
                        _read_source_stats=lambda:data)
    for mode in ('intact','altered_stat','altered_source','masked_source','stale_start'):
        arrays={k:v.copy() for k,v in data.items()}
        merged=original.copy()
        if mode=='altered_stat':
            merged[0,0,5]=6.
        elif mode=='altered_source':
            arrays['arrivals'][0,0,0,0]=3.5
        elif mode=='masked_source':
            arrays['delivered']=np.ma.array(arrays['delivered'],mask=False)
        probe(mode,'export_boundary_fixture',lambda:neural.NeuralCircuit.verify_port_export(
            ref,merged,arrays,int(mode=='stale_start')),mode!='intact')


def denominators():
    describe,_=extract('mechanism.py','describe_readout',{})
    states={}
    key='ex_interval_cv'
    for state,ids in zip(('DD','UD','DU','UU'),((0,1),(0,2),(0,1),(0,2))):
        raw,_=pack()
        raw[ids[1]]=raw[0]
        states[state]={key:ports.port_endpoints(raw,SMALL,DT,.5)[key]}
    results=ep.decompose_cells(states,SMALL)
    for sample in ('all','common'):
        row=describe(results,'total',key,sample,5)
        assert row['n_common']==1 and set(row['state_denominators'].values())=={2}
        assert not row['same_available_gids'] and row['comparable_as_same_cells']==(sample=='common')
        emit('same_size_different_gids',sample=sample,n_common=row['n_common'],
             n_available=row['state_denominators'],n_selected=row['selected_denominators'],
             same_available_gids=row['same_available_gids'],comparable=row['comparable_as_same_cells'])


if __name__=='__main__':
    clocks()
    direct()
    exported()
    denominators()
