"""Independent checks over synthetic receipts and restricted known CSV shape, without project imports."""
from pathlib import Path
import hashlib,json,sys
from decimal import Decimal
root=Path(__file__).resolve().parent
out=Path(sys.argv[1]).resolve()
assert out.is_relative_to(root)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def load_field(path):
    # Complete grammar for these synthetic rows: 22 simple unquoted fields
    # followed by one quoted numeric JSON array. A csv reader's field limit is irrelevant here.
    header,line,after=path.read_bytes().split(b"\r\n")
    assert not after and len(header.split(b","))==23 and header.endswith(b",spike_count,spike_times_ms_json")
    columns=line.split(b",",22)
    assert len(columns)==23 and not any(b'"' in c for c in columns[:-1])
    field=columns[-1]
    assert field.startswith(b'"[') and field.endswith(b']"') and field.count(b'"')==2
    values=json.loads(field[1:-1],parse_float=Decimal,parse_int=Decimal)
    assert len(values)==int(columns[-2])==14400
    assert all(t*2==25*k for k,t in enumerate(values,1))
    return columns[:-1],values,len(field)-2
a,b,n=load_field(out/"format"/"compact"/"one.csv")
zero=read(out/"format"/"result.json")
verified_held=verified_fail=0
for k,r in zero["records"].items():
    d=out/"format"/k
    meta,vals,n=load_field(d/"one.csv")
    assert (a,b)==(meta,vals) and n==r["json_chars"]
    assert r["accepted"]==(n<=zero["csv_limit"])
    assert r["second_attempt"]["accepted"] is False
    assert (d/"samples.csv").read_bytes().count(digest(d/"one.csv").encode())==1
for ledger in sorted(out.rglob("ledger")):
    for split in ("held_out","final_confirmatory"):
        prefix=ledger/split
        def fn(s):return prefix.with_name(prefix.name+"."+s+".json")
        if not fn("opened").exists(): continue
        opened=read(fn("opened"))
        assert digest(fn("freeze"))==opened["freeze_sha256"]
        assert digest(ledger/"joint.json")==opened["joint_sha256"]
        assert digest(ledger/"protocol.json")==opened["protocol_sha256"]
        assert fn("failed").exists() != fn("scores").exists()
        if fn("scores").exists():
            complete=read(fn("completion"))
            assert complete["scores_sha256"]==digest(fn("scores"))
            assert complete["opened_sha256"]==digest(fn("opened"))
            assert all(read(fn("scores")).get(k)==v for k,v in opened.items())
            verified_held+=1
        else:
            assert not fn("completion").exists()
            assert read(fn("failed"))["error"]=="ValueError"
            verified_fail+=1
        private=ledger.parent/("private" if (ledger.parent/"private").exists() else "custody")
        for kind in ("opened","failed","scores","completion"):
            if fn(kind).exists():
                target,=private.glob("*/"+fn(kind).name)
                assert digest(fn(kind))==digest(target)
for name in ["raw","uniform_numeric_format","mixed_numeric_format"]:
    d=out/"conditional"/name
    if name=="raw":
        waveform=digest(d/"feature.json")
    assert waveform==digest(d/"feature.json")
    cols=(d/"feature.csv").read_text().splitlines()
    data=[line.split(",") for line in cols[1:]]
    assert all(Decimal(row[cols[0].split(",").index("duration_ms")])==100 for row in data)
    for row in data: row[cols[0].split(",").index("duration_ms")]="100"
    if name=="raw":first=data
    assert first==data
print(json.dumps(dict(verified_completed_splits=verified_held,verified_failed_splits=verified_fail,
                      private_public_receipts_identical=True,source_csvs_valid=True,
                      all_four_timestamp_arrays_identical=True,all_three_waveforms_identical=True,
                      feature_records_differ_only_by_duration_spelling=True),indent=2))
