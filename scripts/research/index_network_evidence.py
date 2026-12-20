"""Build or audit a path-complete Git snapshot of the independent research directory.

No access to untracked raw files. The one mutable index excludes itself.
Earlier manifests are ordinary archived bytes, never recursively expanded.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import subprocess

from scripts.research.network_artifacts import RESEARCH, ROOT, hash_file, save

DIRECTORY = RESEARCH.relative_to(ROOT).as_posix()
NAME = "receipt_index.json"
SCHEMA = "full-network-rebuild-receipt-index/2"


def git(*args):
    return subprocess.check_output(["git",*args], cwd=ROOT)


def commit_for(ref):
    if ref!="HEAD" and (len(ref)!=40 or any(c not in "0123456789abcdef" for c in ref)):
        raise ValueError("use HEAD or a complete commit id")
    return git("rev-parse","--verify",ref+"^{commit}").decode().strip()


def selected(ref):
    for line in git("ls-tree","-rz",ref,"--",DIRECTORY).split(b"\0"):
        if not line:
            continue
        meta, raw_path=line.split(b"\t",1)
        mode,kind,blob=meta.decode().split()
        path=PurePosixPath(raw_path.decode("utf-8")).relative_to(DIRECTORY)
        if str(path)==NAME or "raw" in path.parts:
            continue
        if kind!="blob" or mode not in ("100644","100755") or ".." in path.parts:
            raise ValueError(f"unexpected tracked object: {path}")
        yield str(path),mode,blob


def entries(ref):
    result=[]
    with subprocess.Popen(["git","cat-file","--batch"],stdout=subprocess.PIPE,stdin=subprocess.PIPE,
                          cwd=ROOT) as stream:
        for path,mode,oid in selected(ref):
            stream.stdin.write((oid+"\n").encode())
            stream.stdin.flush()
            blob,kind,size=stream.stdout.readline().decode().split()
            if (oid,"blob")!=(blob,kind):
                raise ValueError(f"missing Git blob for {path}")
            digest=sha256()
            remainder=int(size)
            while remainder:
                data=stream.stdout.read(min(1024*1024,remainder))
                if not data:
                    raise ValueError(f"short blob: {path}")
                digest.update(data)
                remainder-=len(data)
            if stream.stdout.read(1)!=b"\n":
                raise ValueError("invalid git batch boundary")
            result.append(dict(path=path,mode=mode,git_blob=blob,bytes=int(size),sha256=digest.hexdigest()))
        stream.stdin.close()
        if stream.wait()!=0:
            raise ValueError("git batch read failed")
    if not result:
        raise ValueError("no tracked network evidence")
    return result


def build(ref="HEAD"):
    commit=commit_for(ref)
    data=entries(commit)
    return dict(schema=SCHEMA, indexed_state_commit=commit, directory=DIRECTORY,
                snapshot_commit_time_utc=datetime.fromtimestamp(
                    int(git("show","-s","--format=%ct",commit)), timezone.utc).isoformat(),
                exclusions=[NAME, "directories named raw", "untracked or ignored local files"],
                file_count=len(data), total_bytes=sum(x["bytes"] for x in data),
                evidence_scope="Historical and current engineering records, including failed runs.",
                biological_validation=False, files=data)


def verify(payload, check_current):
    if payload.get("schema")!=SCHEMA:
        raise ValueError("unsupported evidence inventory")
    expected=build(payload["indexed_state_commit"])
    if payload!=expected:
        raise ValueError("index does not match the pinned Git snapshot")
    if check_current:
        stored=[(r["path"],r["mode"],r["git_blob"]) for r in payload["files"]]
        if stored!=list(selected(commit_for("HEAD"))):
            raise ValueError("current tracked evidence differs from the pinned snapshot")
        for r in payload["files"]:
            p=RESEARCH/r["path"]
            if (not p.is_file() or p.is_symlink() or p.resolve()!=p or p.stat().st_size!=r["bytes"]
                    or hash_file(p)!=r["sha256"]):
                raise ValueError("local evidence differs: "+r["path"])
    return True


def main():
    p=argparse.ArgumentParser(description=__doc__)
    selection=p.add_mutually_exclusive_group(required=True)
    selection.add_argument("--output",type=Path)
    selection.add_argument("--verify",type=Path)
    p.add_argument("--snapshot-only",action="store_true")
    p.add_argument("--commit",default="HEAD")
    a=p.parse_args()
    if a.verify:
        inv=json.loads(a.verify.read_bytes())
        verify(inv,not a.snapshot_only)
        print("matched snapshot" if a.snapshot_only else "matched snapshot, HEAD and working files")
    else:
        inv=build(a.commit)
        save(a.output,inv)
    print(inv["indexed_state_commit"], inv["file_count"], "files", inv["total_bytes"], "bytes")


if __name__=="__main__":
    main()
