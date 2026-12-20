"""Decimal declarations at sample and acquisition equality boundaries."""
from decimal import Decimal
import math
import pytest
from dn_sca_tus.full_network.clamp import detect
from scripts.research.audit_network_clamp import fixture, make_rule
from dn_sca_tus.full_network.conditional import freeze_inputs,issue_inputs


@pytest.mark.parametrize("sign",[-1,1])
@pytest.mark.parametrize("offset",["6.4","-6.4","0.3","-0.3"])
@pytest.mark.parametrize("side",[-1,0,1])
def test_corrected_decimal_threshold(sign,offset,side):
    r=make_rule("EPSC" if sign<0 else "IPSC")
    center=Decimal(offset)
    x=float(center+sign*10)
    if side!=0:
        x=math.nextafter(x,math.inf*sign*side)
    data=[float(center-Decimal(".1")),float(center+Decimal(".1"))]*10+[x,x,float(center)]
    result=detect(data,r,10000.)
    expect=int((Decimal(str(x))-center)*sign>=10)
    assert result["event_count"]==expect
    if side==0:
        assert result["events"][0]["peak_pA"]==sign*10


def test_equal_baseline_contamination_is_rejected():
    with pytest.raises(ValueError):
        detect([6.4]*19+[16.4,6.4],make_rule("IPSC"),10000.)


def test_decimal_quality_boundaries(tmp_path):
    def edit(i,j,raw,rows):
        # 9.6/8.0 - 1 is exactly 20 percent. 6.4 minus 6.4 is the 0 mV holding condition.
        raw["series_before_MOhm"]=8.
        raw["series_after_MOhm"]=9.6
        if j:
            raw.update(command_mV=6.4,junction_mV=6.4)
    reg,options,shared,*_=fixture(tmp_path,edit=edit)
    pin=freeze_inputs(reg,**options,**shared)
    assert issue_inputs(reg,**shared,plan_sha256=pin,files=options["feature_files"],
                        clamp_files=options["clamp_files"])["rows"]


@pytest.mark.parametrize("token",["9.9999999999999999","10.0000000000000001","1e-400","1e309","NaN"])
def test_ambiguous_literal_cannot_be_rounded_across_boundary(token):
    from dn_sca_tus.full_network.clamp import _literal
    with pytest.raises(ValueError):
        _literal(token)


def test_nonrepresentable_json_integer_is_not_recast():
    from dn_sca_tus.full_network.clamp import _integer_literal
    with pytest.raises(ValueError):
        _integer_literal("9007199254740993")
