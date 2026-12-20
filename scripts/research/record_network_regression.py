"""Capture the current full-network test invocation and historical input availability."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save

REFERENCE = RESEARCH/"cycle_02/checks/legacy_timing.json"


def test_files():
    return sorted(p.relative_to(ROOT).as_posix() for p in (ROOT/"tests/unit").glob("test_full_network_*.py"))


def assets():
    info = json.loads(REFERENCE.read_text())
    result = []
    for entry in info["files"]:
        path = ROOT/entry["path"]
        match = path.is_file() and not path.is_symlink() and path.stat().st_size == int(entry["bytes"])
        match = match and hash_file(path)==entry["sha256"]
        result.append(dict(path=entry["path"], expected_sha256=entry["sha256"], verified=match))
    return result


def run(out):
    tests = test_files()
    if not tests:
        raise ValueError("no network tests")
    meta = context(__file__, REFERENCE, *(ROOT/p for p in tests))
    before = assets()
    args = [sys.executable,"-m","pytest","-p","no:cacheprovider","-q",*tests,"--tb=short"]
    env = dict(os.environ, PYTHONPATH=".:src", PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTEST_ADDOPTS="", PYTEST_PLUGINS="")
    log = out/"pytest.txt"
    with log.open("xb") as stream:
        status = subprocess.run(args, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT).returncode
    lines = log.read_text().splitlines()
    tail = lines[-1] if lines else ""
    counts = {key:int(num) for num,key in re.findall(r"(\d+) (passed|failed|errors?|skipped|deselected|xfailed|xpassed)",tail)}
    unchanged = (test_files()==tests and assets()==before and
                 context(__file__,REFERENCE,*(ROOT/p for p in tests))==meta)
    all_present = len(before)==12 and all(x["verified"] for x in before)
    ok = status==0 and set(counts)=={"passed"} and counts["passed"]>0 and all_present and unchanged
    save(out/"full_network_test_receipt.json",dict(meta,schema="full-network-test-receipt/2",
        python_command=args, shell_equivalent="python -m pytest -p no:cacheprovider -q tests/unit/test_full_network_*.py --tb=short",
        pytest=importlib.metadata.version("pytest"), pytest_addopts="", pytest_plugins="",
        thread_limits={k:env[k] for k in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS")},
        scope="unit files matching test_full_network_*.py only", test_files=len(tests),
        returncode=status, summary=tail, counts=counts, log_sha256=hash_file(log),
        inputs_unchanged=unchanged, historical_assets=before, historical_assets_verified=all_present,
        historical_signed_inhibitory_gate_passed=json.loads(REFERENCE.read_text())["signed_inhibitory_gate_passed"],
        passed=ok, claim_boundary="Engineering and regression tests. No biological or therapeutic validation."))
    index(out)
    print("files",len(tests),"assets",len(before),all_present,"unchanged",unchanged,"returncode",status)
    print("\n".join(lines[-15:]))
    return int(not ok)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(fresh(p.parse_args().output)))
