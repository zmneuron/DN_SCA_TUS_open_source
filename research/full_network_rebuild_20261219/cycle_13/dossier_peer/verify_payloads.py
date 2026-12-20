from pathlib import Path
from hashlib import sha256
import json,sys
base=Path(__file__).resolve().parent
p=base/"verified"
other=base/(sys.argv[1] if len(sys.argv)>1 else "repeat")
sources={x.relative_to(p) for x in p.rglob("*") if x.is_file()}
assert sources=={x.relative_to(other) for x in other.rglob("*") if x.is_file()}
for name in sources:
    assert (p/name).read_bytes()==(other/name).read_bytes(),name
n=0
for file in (p/"metadata_only").glob("*inventory.json"):
    for row in json.loads(file.read_bytes())["rows"]:
        for field,token in [("original_sha256","source"),("source_sha256","export")]:
            path=file.parent/(row["sample_id"]+"."+token+".json")
            assert row[field]==sha256(path.read_bytes()).hexdigest()
            n+=1
print("VERIFIED_EQUAL_FILES",len(sources),"CHECKED_SOURCE_DIGEST_ENTRIES",n)
