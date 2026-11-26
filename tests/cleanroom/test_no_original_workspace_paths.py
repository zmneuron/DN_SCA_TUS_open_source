import subprocess
import sys
from pathlib import Path


def run_closure(root: Path) -> subprocess.CompletedProcess[str]:
    script = Path(__file__).resolve().parents[2] / "scripts" / "check_dependency_closure.py"
    return subprocess.run(
        [sys.executable, str(script), "--root", str(root)],
        cwd=root,
        capture_output=True,
        text=True,
    )


def test_dependency_closure_has_no_original_workspace_paths():
    root = Path(__file__).resolve().parents[2]
    completed = run_closure(root)
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_dependency_closure_ignores_embedded_runtime(tmp_path):
    runtime_file = tmp_path / "runtime" / "conda" / "example.py"
    runtime_file.parent.mkdir(parents=True)
    runtime_file.write_text("example = 'C" + ":" + r"\\Program Files'", encoding="utf-8")
    completed = run_closure(tmp_path)
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_dependency_closure_still_rejects_source_paths(tmp_path):
    source_file = tmp_path / "src" / "example.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text("source = 'C" + ":" + r"\\private\\model'", encoding="utf-8")
    completed = run_closure(tmp_path)
    assert completed.returncode == 1
