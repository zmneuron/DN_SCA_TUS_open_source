"""The research entry point must reject the system Python 3.9 runtime."""
from pathlib import Path
import os
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
WRAPPER = ROOT / "scripts" / "run_canonical_python.sh"


def test_wrapper_selects_canonical_runtime_and_sets_research_path():
    result = subprocess.run(
        [str(WRAPPER), "-c", "import os,sys; print(sys.version_info[:2]); print(os.environ['HDF5_USE_FILE_LOCKING']); print(os.environ['PYTHONPATH'].split(':')[:2])"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "(3, 10)" in result.stdout
    assert "FALSE" in result.stdout
    assert str(ROOT / "src") in result.stdout
    assert str(ROOT) in result.stdout


def test_wrapper_can_invoke_repository_local_research_script(tmp_path):
    output = tmp_path / "architecture_probe"
    result = subprocess.run(
        [str(WRAPPER), "scripts/research/audit_network_architecture.py", "--output", str(output)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "population_count" in result.stdout


def test_wrapper_rejects_explicit_system_python():
    result = subprocess.run(
        [str(WRAPPER), "-c", "print('must not execute')"],
        cwd=ROOT,
        env={**os.environ, "DNSCA_PYTHON_BIN": "/usr/bin/python3"},
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 78
    assert "requires Python 3.10.x" in result.stderr
    assert "must not execute" not in result.stdout


def test_wrapper_has_no_implicit_network_command():
    result = subprocess.run([str(WRAPPER)], cwd=ROOT, text=True, capture_output=True, check=False)
    assert result.returncode == 2
    assert "usage:" in result.stderr
