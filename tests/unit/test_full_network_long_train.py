"""A longer equivalent spike array must not make an observation unavailable."""
from concurrent.futures import ThreadPoolExecutor
import csv
import io
import json

import pytest

from dn_sca_tus.full_network import conditional
from dn_sca_tus.full_network.measurements import SPIKE_HEADER, exact_rows
from scripts.research.audit_network_clamp import fixture as sampled
from scripts.research.audit_network_conditional import fixture as summary


VALUES = [12.5*k for k in range(1,14401)]
COMPACT = json.dumps(VALUES,separators=(",",":"))
STANDARD = json.dumps(VALUES)
LONG = "["+" "*135000+"1, 2, 3]"
SINGLE = "["+" "*135000+"1]"


def encoded(text, end="\r\n", bom=False):
    buf=io.StringIO(newline="")
    w=csv.writer(buf,lineterminator=end or "\r\n")
    w.writerow(SPIKE_HEADER)
    w.writerow(['quoted, "unit"']+["1"]*(len(SPIKE_HEADER)-2)+[text])
    x=buf.getvalue()
    if not end:
        x=x.removesuffix("\r\n")
    return x.encode("utf-8-sig" if bom else "utf-8")


@pytest.mark.parametrize("end", ["\n","\r","\r\n",""])
@pytest.mark.parametrize("text", [COMPACT, STANDARD, SINGLE, LONG, LONG.replace(" ", "\n",5)],
                         ids=["compact","standard","one","long","linebreak"])
def test_long_tail_only_and_no_mixed_metadata(text,end):
    data=encoded(text,end,True)
    row,=exact_rows(data,SPIKE_HEADER)
    assert row["spike_times_ms_json"]==text and row["sample_id"]=='quoted, "unit"'
    assert len(row)==len(SPIKE_HEADER)


def test_parallel_parser_leaves_the_process_limit_alone(monkeypatch):
    original=csv.field_size_limit
    current=original()
    def observe(*args):
        assert not args
        return original()
    monkeypatch.setattr(csv,"field_size_limit",observe)
    ordinary=b"a,b\n1,"+b"2"*135000+b"\n"
    def one_run(field):
        record,=exact_rows(encoded(field),SPIKE_HEADER)
        assert record["spike_times_ms_json"]==field
        with pytest.raises(ValueError):
            list(exact_rows(ordinary,("a","b")))
        return original()
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert set(pool.map(one_run,[LONG,SINGLE,COMPACT,STANDARD]*2))=={current}
    assert original()==current


def invalid_cases():
    payload=encoded(LONG,"\n")
    field=('"'+LONG+'"').encode()
    return {"absent_quote":payload.replace(field,LONG.encode()),
            "unclosed":payload.replace(field,field[:-1]),
            "bad_end":payload.replace(field,field+b'"'),
            "tail":payload.replace(field,field+b"X"),
            "extra_field":payload.replace(field,field+b",1"),
            "short_metadata":payload.replace(b",1,",b",",1),
            "after_quote_space":payload.replace(field,field+b" "),
            "before_quote_space":payload.replace(field,b" "+field),
            "extra_row":payload+payload.split(b"\n",1)[1],
            "huge_other_column":payload.replace(b"quoted",b"q"*135000)}


@pytest.mark.parametrize("kind",list(invalid_cases()))
def test_long_field_cannot_hide_bad_csv(kind):
    with pytest.raises(ValueError):
        row,=exact_rows(invalid_cases()[kind],SPIKE_HEADER)


@pytest.mark.parametrize("raw", [True, False])
@pytest.mark.parametrize("variant", ["equivalent","different","identifier","duplicate","count"])
def test_equivalent_numeric_metadata_only(tmp_path,raw,variant):
    def update(rows):
        rows[1].update(duration_ms="1e2" if raw else "1e3",sampling_rate_hz="10000.00" if raw else "2e4",
                       temperature_C="3.4e1",holding_mV="-6.0e1")
        if variant=="different":
            rows[1]["temperature_C"]="34.0000000000000001"
        elif variant=="identifier":
            rows[1]["sample_id"]="other"
        elif variant=="duplicate":
            rows[1]["feature"]=rows[0]["feature"]
        elif variant=="count":
            rows[1]["event_count"]=str(rows[1]["event_count"])+".0"
    def edit(i,j,*args):
        if i==j==0:
            update(args[-1])
    r,opts,shared,*_=(sampled if raw else summary)(tmp_path,edit=edit)
    token=conditional.freeze_inputs(r,**opts,**shared)
    def issue():
        return conditional.issue_inputs(r,**shared,plan_sha256=token,files=opts["feature_files"],
                                        clamp_files=opts.get("clamp_files"))
    if variant=="equivalent":
        assert len(issue()["rows"])==4
    else:
        with pytest.raises(ValueError):
            issue()
        assert (shared["custody"].location/"inputs.failed.json").exists()
    with pytest.raises(ValueError):
        issue()
