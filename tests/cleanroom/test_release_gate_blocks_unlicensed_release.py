import subprocess
import sys
from pathlib import Path


def test_public_release_gate_is_blocked_until_licensing_is_resolved():
    root = Path(__file__).resolve().parents[2]
    completed = subprocess.run(
        [sys.executable, str(root / "scripts" / "release_gate.py")],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert completed.returncode != 0
    assert '"public_release_allowed": false' in completed.stdout

