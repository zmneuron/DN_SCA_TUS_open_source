#!/usr/bin/env bash
set -euo pipefail

# Canonical entry for research scripts and tests. It refuses Python 3.9 so
# receipts cannot silently mix interpreters or fail during dataclass import.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "$#" -eq 0 ]]; then
  printf 'usage: %s <python arguments...>\n' "$0" >&2
  exit 2
fi

declare -a CANDIDATES=()
if [[ -n "${DNSCA_PYTHON_BIN:-}" ]]; then
  CANDIDATES+=("$DNSCA_PYTHON_BIN")
else
  CANDIDATES+=(
    "$ROOT/.venv/bin/python"
    "$ROOT/../DN_SCA_TUS_open_source/.venv/bin/python"
    "${DNSCA_RUNTIME_ROOT:-$HOME/.cache/dn-sca-tus-arm64}/bin/python3.10"
  )
fi

PYTHON_BIN=""
for candidate in "${CANDIDATES[@]}"; do
  if [[ -x "$candidate" ]]; then
    PYTHON_BIN="$candidate"
    break
  fi
done
if [[ -z "$PYTHON_BIN" ]]; then
  printf 'canonical Python 3.10.12 interpreter not found\n' >&2
  exit 127
fi

VERSION="$($PYTHON_BIN -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"
case "$VERSION" in
  3.10.*) ;;
  *)
    printf 'canonical entry requires Python 3.10.x, found %s at %s\n' "$VERSION" "$PYTHON_BIN" >&2
    exit 78
    ;;
esac

# Keep both the installable package tree and repository-local research helpers
# importable when a script is invoked directly through this canonical entry.
export PYTHONPATH="$ROOT/src:$ROOT${PYTHONPATH:+:$PYTHONPATH}"
export HDF5_USE_FILE_LOCKING="${HDF5_USE_FILE_LOCKING:-FALSE}"
exec "$PYTHON_BIN" "$@"
