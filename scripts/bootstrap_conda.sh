#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_NAME="${DNSCA_ENV_NAME:-dn-sca-tus}"

conda env create -n "$ENV_NAME" -f "$ROOT/environment.yml"
PREFIX="$(conda run -n "$ENV_NAME" python -c 'import sys; print(sys.prefix)')"
SYSROOT_USR="$PREFIX/x86_64-conda-linux-gnu/sysroot/usr"
if [[ -d "$SYSROOT_USR/lib64" ]]; then
  SYSROOT_LIB="$SYSROOT_USR/lib64"
else
  SYSROOT_LIB="$SYSROOT_USR/lib"
  mkdir -p "$SYSROOT_LIB"
fi
PTHREAD_LINKER_SCRIPT="$SYSROOT_LIB/libpthread.so"
if [[ ! -e "$PTHREAD_LINKER_SCRIPT" ]]; then
  printf 'INPUT(-lc)\n' > "$PTHREAD_LINKER_SCRIPT"
fi
conda run -n "$ENV_NAME" python -m pip install --no-deps -e "$ROOT"
conda run -n "$ENV_NAME" env -u PYTHONPATH -u LD_LIBRARY_PATH \
  DNSCA_PACKAGE_ROOT="$ROOT" python "$ROOT/scripts/build_nest_module.py" --output-dir "$ROOT/.local/nest_module"
conda run -n "$ENV_NAME" env DNSCA_PACKAGE_ROOT="$ROOT" HDF5_USE_FILE_LOCKING=FALSE \
  DNSCA_CEREBMODULE_PATH="$ROOT/.local/nest_module/cerebmodule.so" dnsca doctor
