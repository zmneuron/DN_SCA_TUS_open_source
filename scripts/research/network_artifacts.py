"""Shared, immutable evidence writers for the isolated reduced-network audit."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/"src/dn_sca_tus/full_network"
RESEARCH = ROOT/"research/full_network_rebuild_20261219"


def hash_file(path):
    sha=sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""):
            sha.update(chunk)
    return sha.hexdigest()


def source_hashes(*extra):
    paths=[p for p in SOURCE.rglob("*") if p.suffix in {".c",".py",".json",".npz"}]
    paths += [Path(__file__), *(Path(p) for p in extra)]
    return {p.resolve().relative_to(ROOT).as_posix():hash_file(p) for p in sorted(set(paths))}


def context(*extra):
    return {"evidence_label":"engineering","animal_count":0,"biological_validation":False,
            "git_base":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
            "command":sys.argv,"python":platform.python_version(),"numpy":np.__version__,
            "platform":platform.platform(),"source_sha256":source_hashes(*extra)}


def fresh(folder):
    path=Path(folder)
    path.mkdir(parents=True,exist_ok=False)
    return path


def save(path,payload):
    encoded=json.dumps(payload,indent=2,ensure_ascii=False,allow_nan=False)
    with Path(path).open("x",encoding="utf-8") as handle:
        handle.write(encoded+"\n")


def npz(path,**arrays):
    with Path(path).open("xb") as handle:
        np.savez_compressed(handle,**arrays)


def index(folder,filename="sha256.json"):
    folder=Path(folder)
    entries={p.relative_to(folder).as_posix():{"sha256":hash_file(p),"bytes":p.stat().st_size}
             for p in sorted(folder.rglob("*")) if p.is_file() and p!=folder/filename}
    save(folder/filename,entries)
    return entries
