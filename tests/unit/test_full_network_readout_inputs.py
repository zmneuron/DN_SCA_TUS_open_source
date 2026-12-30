"""External neural events and endpoint arrays must remain attached to their clocks and GIDs."""
from fractions import Fraction
from hashlib import sha256
import math

import numpy as np
import pytest

from dn_sca_tus.full_network.endpoints import (
    STATES, cell_endpoints, decompose_cells, roster, summarize_cells,
)
from dn_sca_tus.full_network.interval_support import interval_support
from dn_sca_tus.full_network.refinement import matched_refinement
from dn_sca_tus.full_network.readout_checks import registered_groups
from dn_sca_tus.full_network.spec import build_default_manifest

IDS = {"total":np.arange(3), "first":np.array([0,1]), "other":np.array([2])}


def raw():
    return dict(n_cells=3,duration_ms=200.,spike_times=np.array([10.,20.,20.,40.,180.]),
                spike_ids=np.array([0,0,1,0,1]),receipt=dict(dt_ms=.1),
                population_gids={k:v.copy() for k,v in IDS.items() if k!="total"})


@pytest.mark.parametrize("k", ["spike_ids","spike_times"])
@pytest.mark.parametrize("fault", ["masked","mixed","np_bool","all_bool","masked_scalar"])
def test_validation_before_cast(k,fault):
    d = raw()
    a = d[k]
    if fault == "masked":
        a = np.ma.array(a,mask=[False,True,False,False,False])
    elif fault == "all_bool":
        a = np.ones(5,dtype=bool)
    else:
        a = list(a)
        a[0] = {"mixed":True, "np_bool":np.bool_(True),"masked_scalar":np.ma.masked}[fault]
    with pytest.raises(ValueError):
        cell_endpoints(dict(d,**{k:a}),30.)


@pytest.mark.parametrize("bad", [0,False,True,3.0,-1,2**31])
def test_empty_events_still_require_nonempty_integer_roster(bad):
    # Keep the array constructor from allocating a model-sized bitmap on the old implementation.
    if bad==2**31:
        with pytest.raises(ValueError):
            cell_endpoints(dict(raw(),n_cells=bad,spike_ids=np.array([-1]),
                                spike_times=np.array([.1])))
    else:
        with pytest.raises(ValueError):
            cell_endpoints(dict(raw(),n_cells=bad,spike_ids=np.array([],dtype=int),
                                spike_times=np.array([])))


@pytest.mark.parametrize("fault",["full_count","receipt_total","true_as_count","receipt_duration",
                                  "bad_digest","wrong_group","missing_group","fractional_group",
                                  "unequal_n","clock"])
def test_entire_raster_is_checked_before_slicing(fault):
    d = raw()
    r = d["receipt"]
    tr = {"first":5,"other":0}
    events = np.column_stack([np.rint(d["spike_times"]/.1),d["spike_ids"]]).astype("<i4")
    r.update(n_spikes=5,spike_sha256=sha256(events).hexdigest(),duration_ms=200.,
             numerics={"dt_ms":.1},manifest_total_cells=3,dynamic_backend_cells=3,population_spike_counts=tr)
    d["spike_count"]=5
    assert cell_endpoints(d,30.,100.)["spike_count"].tolist() == [1,0,0]
    if fault=="full_count": d["spike_count"]=1
    if fault=="receipt_total": r["n_spikes"]=1
    if fault=="true_as_count": d["spike_count"]=True
    if fault=="receipt_duration": r["duration_ms"]=100.
    if fault=="bad_digest": d["spike_times"][-1]=179.
    if fault=="wrong_group": tr.update(first=4,other=1)
    if fault=="missing_group": del tr["other"]
    if fault=="fractional_group": tr.update(first=5.,other=False)
    if fault=="unequal_n": r["dynamic_backend_cells"]=4
    if fault=="clock": r["numerics"]["dt_ms"]=.05
    with pytest.raises(ValueError):
        cell_endpoints(d,30.,100.)


@pytest.mark.parametrize("h", [.1,.05,.025,.06,1.e-11,1.])
@pytest.mark.parametrize("t", [3,29,10241])
def test_dual_exact_representations_and_no_jitter(h,t):
    decimal = float(Fraction(str(h))*t)
    binary = t*h
    lower = math.nextafter(min(decimal,binary),-math.inf)
    higher = math.nextafter(max(decimal,binary),math.inf)
    d = dict(n_cells=2, duration_ms=(t+2)*h, receipt=dict(dt_ms=h),
             spike_ids=np.array([1,0]), spike_times=np.array([max(decimal,binary),min(decimal,binary)]))
    # Permuted GIDs and the two legal encodings of one physical tick.
    assert cell_endpoints(d,0,decimal)["spike_count"].tolist()==[1,1]
    assert cell_endpoints(d,binary)["spike_count"].tolist()==[0,0]
    for drift in (lower,higher):
        with pytest.raises(ValueError):
            cell_endpoints(dict(d,spike_times=[drift,drift]))
        with pytest.raises(ValueError):
            cell_endpoints(d,start_ms=drift)
        with pytest.raises(ValueError):
            cell_endpoints(d,stop_ms=drift)


@pytest.mark.parametrize("u", [np.float16,np.float32,np.float64,np.int16])
def test_exact_typed_arrays_and_silent_units(u):
    d = raw()
    d["spike_times"]=d["spike_times"].astype(u)
    assert cell_endpoints(d)["spike_count"].tolist() == [3,2,0]
    d.update(spike_times=np.array([],dtype=u),spike_ids=np.array([],dtype=np.uint16))
    s = summarize_cells(cell_endpoints(d),roster(d))["total"]
    assert s["n_silent"]==3 and s["n_isi_cv"]==0 and s["firing_rate_hz"]==0


@pytest.mark.parametrize("what", ["mask","bool","duplicate","unsorted","negative","fractional",
                                    "unknown","out","all","no_total"])
@pytest.mark.parametrize("path", ["summary","decompose","support","refinement"])
def test_roster_validation_is_shared(what,path):
    groups = {k:v.copy() for k,v in IDS.items()}
    if what=="mask": groups["first"]=np.ma.array([0,1],mask=[0,1])
    if what=="bool": groups["first"]=[0,True]
    if what=="duplicate": groups["first"]=np.array([1,1])
    if what=="unsorted": groups["first"]=np.array([1,0])
    if what=="negative": groups["first"]=np.array([-1,1])
    if what=="fractional": groups["first"]=np.array([0.,1.])
    if what=="unknown": groups[True]=groups.pop("first")
    if what=="out": groups["other"]=np.array([3])
    if what=="all": groups["total"]=np.array([0,2,2])
    if what=="no_total": del groups["total"]
    cells = cell_endpoints(raw())
    with pytest.raises(ValueError):
        evaluate(path,cells,groups)


def evaluate(path,cells,groups):
    states = dict.fromkeys(STATES,cells)
    grid = {("a",dt):states for dt in (.1,.05,.025)}
    if path=="summary": return summarize_cells(cells,groups)
    if path=="decompose": return decompose_cells(states,groups)
    if path=="refinement": return matched_refinement(grid,groups)
    if path=="support": return interval_support(grid,groups)
    raise NotImplementedError


@pytest.mark.parametrize("bad", [np.ma.array([0,1],mask=[0,1]),[0,True],[1,0]])
def test_population_ingestion_does_not_erase_bad_membership(bad):
    d = raw()
    d["population_gids"]["first"] = bad
    with pytest.raises(ValueError):
        roster(d)


def test_known_model_rejects_cross_population_gid_swap():
    manifest = build_default_manifest()
    expected = registered_groups(manifest)
    names = [p.name for p in manifest.populations]
    supplied = {name: expected[name].copy() for name in names}
    supplied[names[0]], supplied[names[1]] = supplied[names[1]], supplied[names[0]]
    packet = dict(n_cells=manifest.total_cells, duration_ms=1., spike_times=np.array([]),
                  spike_ids=np.array([], dtype=np.int32), population_gids=supplied,
                  receipt={"dt_ms": .1, "model_id": manifest.model_id})
    with pytest.raises(ValueError, match="registered model blocks"):
        roster(packet)


def test_single_gap_pause_fraction_and_time_fraction_must_match():
    values = {s: {"spike_count": np.array([2]),
                  "long_pause_fraction": np.array([1.]),
                  "long_pause_time_fraction": np.array([1.])}
              for s in STATES}
    values["UU"]["long_pause_time_fraction"] = np.array([.5])
    with pytest.raises(ValueError, match="single-gap pause fractions"):
        decompose_cells(values, {"total": np.arange(1)})


@pytest.mark.parametrize("path", ["summary", "decompose"])
def test_named_populations_must_partition_the_complete_roster(path):
    groups = {"total": np.arange(3), "first": np.array([0, 1]),
              "other": np.array([1, 2])}
    cells = cell_endpoints(raw())
    with pytest.raises(ValueError, match="partition"):
        evaluate(path, cells, groups)


@pytest.mark.parametrize("fault", ["masked","negative","fractional","missing","boolean",
            "inf","cv_missing","cv2_extra","cv2_limit","cv_limit","mismatch","bad_dims"])
@pytest.mark.parametrize("path", ["summary","decompose","support","refinement"])
def test_unobservable_unit_is_not_silently_lost(fault,path):
    cells = cell_endpoints(raw())
    if fault=="masked": cells["cv2"]=np.ma.array(cells["cv2"],mask=[1,0,0])
    if fault=="negative": cells["spike_count"][0]=-1
    if fault=="fractional": cells["spike_count"]=np.array([3.1,2.,0.])
    if fault=="missing": cells["spike_count"]=np.array([3.,2.,np.nan])
    if fault=="boolean": cells["spike_count"]=np.array([True,True,False])
    if fault=="inf": cells["cv2"][0]=math.inf
    if fault=="cv_missing": cells["isi_cv"][0]=math.nan
    if fault=="cv2_extra": cells["cv2"][1]=0.
    if fault=="cv2_limit": cells["cv2"][0]=2.
    if fault=="cv_limit": cells["isi_cv"][0]=1.5
    if fault=="mismatch": cells["cv2"]=np.zeros(2)
    if fault=="bad_dims": cells["spike_count"]=np.zeros((3,2))
    with pytest.raises((ValueError,FloatingPointError)):
        evaluate(path,cells,IDS)


@pytest.mark.parametrize("fault", ["active_mask","active_false","pause_silent","pause_out","bad_rate",
                                    "empty_rate","missing_activation","wrong_prefix","double_count"])
@pytest.mark.parametrize("path", ["summary","decompose","refinement"])
def test_consistency_of_count_derived_measures(fault,path):
    cells = cell_endpoints(raw())
    if fault=="active_mask": cells["active_fraction"]=np.ma.array([1.,1.,0.],mask=[1,0,0])
    if fault=="active_false": cells["active_fraction"][0]=0.
    if fault=="pause_silent": cells["long_pause_fraction"][2]=0.
    if fault=="pause_out": cells["long_pause_time_fraction"][1]=1.5
    if fault=="bad_rate": cells["firing_rate_hz"][2]=1.
    if fault=="empty_rate": cells["firing_rate_hz"][1]=np.nan
    if fault=="missing_activation": cells["active_fraction"][2]=np.nan
    if fault=="wrong_prefix": cells["n_cv2"]=np.array([1,0,0])
    if fault=="double_count": cells["n_cells"]=np.array([1,1,1])
    with pytest.raises((ValueError,FloatingPointError)):
        evaluate(path,cells,IDS)
