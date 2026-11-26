#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_DIR="${1:-$HOME/.cache/dn-sca-tus-kwave-runtime}"
COMMIT="8e738e140b3002a2d97d76c1681490462089f64c"
SOURCE_DIR="$ROOT/research/kwave_environment/k-wave-python"
PYTHON_BIN="${PYTHON_BIN:-}"

if [[ -z "$PYTHON_BIN" ]]; then
  for candidate in python3.10 "$ROOT/.venv/bin/python"; do
    if command -v "$candidate" >/dev/null 2>&1; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
fi
if [[ -z "$PYTHON_BIN" ]] || ! "$PYTHON_BIN" -c 'import sys; raise SystemExit(sys.version_info[:2] != (3, 10))'; then
  echo "Python 3.10 is required; set PYTHON_BIN to a Python 3.10 executable." >&2
  exit 2
fi

"$PYTHON_BIN" -m venv "$ENV_DIR"
"$ENV_DIR/bin/python" -m pip install --upgrade pip setuptools wheel
"$ENV_DIR/bin/python" -m pip install numpy==1.26.4 scipy==1.13.1 h5py==3.16.0 matplotlib==3.8.4
if [[ ! -d "$SOURCE_DIR/.git" ]]; then
  git clone https://github.com/waltsims/k-wave-python.git "$SOURCE_DIR"
fi
git -C "$SOURCE_DIR" fetch origin "$COMMIT"
git -C "$SOURCE_DIR" checkout --detach "$COMMIT"
"$ENV_DIR/bin/python" -m pip install --no-deps "$SOURCE_DIR"
timeout "${KWAVE_SMOKE_TIMEOUT_SECONDS:-180}" env PYTHONPATH="$ROOT/src" \
  "$ENV_DIR/bin/python" "$ROOT/scripts/acoustic/kwave_smoke_test.py"
