"""Secondary independent controls for decimal equality and split policy. Synthetic only."""
from probe08 import check,detect,expect_reject,make,mouse,reads,rule,unit
from fractions import Fraction as Q
from dn_sca_tus.full_network.measurements import SealedSpikeFiles

def boundary():
    # threshold equality at centered magnitude 10 exactly, same shape in both directions.
    rows=[]
    for sign,base,v in [(-1,16.4,6.4),(1,6.4,16.4)]:
        assert sign*(Q(str(v))-Q(str(base)))==10
        z=detect([base]*4+[base,v,v,base],rule(sign),1000)
        rows.append(dict(sign=sign,expected=1,recomputed=z["event_count"]))
    assert all(row["recomputed"]==0 for row in rows)
    check("decimal_both_polarities",rows)
    # An under-threshold raw literal and an over-threshold literal round to the same binary float.
    from decimal import Decimal
    below="9.9999999999999999"
    above="10.0000000000000001"
    assert Decimal(below)<10<Decimal(above)
    assert float(below)==float(above)==10
    check("decimal_literality",dict(below=below,above=above,collapsed_float=float(below),scope="conversion observation only"))
    xs=make("final_only",[mouse(unit(),split="final_confirmatory")]).release().bind()
    assert not reads
    single=xs.open("final_confirmatory")
    assert list(xs.keys)==["final_confirmatory"]
    check("single_partition",dict(splits=list(xs.keys),read=list(reads),final_estimable=single["endpoints"]["firing_rate_hz"]["n_estimable"]))
    reads.clear()
    normal=make("normal_order",[mouse(unit(1),times=[100,200,300]),mouse(unit(2),split="final_confirmatory",times=[100,200,301])],
            endpoints=("firing_rate_hz","long_pause_fraction","long_pause_time_fraction")).release().bind()
    assert not reads
    held=normal.open("held_out")
    assert reads==["normal_order/r0_1.csv"]
    again=expect_reject(lambda:normal.open("held_out"))
    assert reads==["normal_order/r0_1.csv"]
    final=normal.open("final_confirmatory")
    assert reads==["normal_order/r0_1.csv","normal_order/r1_1.csv"]
    dv=[score["endpoints"]["long_pause_fraction"]["animals"][0]["observed"] for score in (held,final)]
    dt=[score["endpoints"]["long_pause_time_fraction"]["animals"][0]["observed"] for score in (held,final)]
    assert dv==[0,.5] and dt==[0,101/201]
    check("normal_order",dict(duplicate_attempt=again,order=reads[:],pause_fraction=dv,pause_time_fraction=dt))
    reads.clear()
    malformed=make("slot_conflict",[mouse(times=[100.1,100.9,210])]).release().bind()
    err=expect_reject(lambda:malformed.open("held_out"))
    assert "same sampled interval" in err
    check("slot_conflict",dict(rejected=err,held_spent=(malformed.private/"held_out.failed.json").exists()))
    reads.clear()
    malformed=make("bad_sample_index",[mouse()],edits=lambda i,j,raw:raw["sample_index"].__setitem__(6,0))
    check("bad_sample_index",dict(rejected=expect_reject(malformed.release)))
    malformed=make("bad_width",[mouse()],edits=lambda i,j,raw:raw["current_pA"].pop())
    check("bad_width",dict(rejected=expect_reject(malformed.release)))
    assert not reads
    print("SECONDARY SYNTHETIC CONTROLS REPRODUCED")
if __name__=="__main__":boundary()
