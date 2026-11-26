#!/usr/bin/env bash

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  printf '请使用 source 执行：source %s\n' "$0" >&2
  exit 2
fi

DNSCA_ENV_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DNSCA_RUNTIME_ROOT="${DNSCA_RUNTIME_ROOT:-$HOME/.cache/dn-sca-tus-arm64}"
export DNSCA_PACKAGE_ROOT="$DNSCA_ENV_ROOT"
export DNSCA_CEREBMODULE_PATH="${DNSCA_CEREBMODULE_PATH:-$DNSCA_ENV_ROOT/assets/nest_module/cerebmodule.so}"
export HDF5_USE_FILE_LOCKING=FALSE
export PYNEST_QUIET=1
export OPAL_PREFIX="$DNSCA_RUNTIME_ROOT"
export PATH="$DNSCA_RUNTIME_ROOT/bin:$PATH"
export PYTHONPATH="$DNSCA_ENV_ROOT/src:$DNSCA_RUNTIME_ROOT/lib64/python3.10/site-packages:$DNSCA_RUNTIME_ROOT/lib/python3.10/site-packages${PYTHONPATH:+:$PYTHONPATH}"
export LD_LIBRARY_PATH="$DNSCA_RUNTIME_ROOT/lib64/nest:$DNSCA_RUNTIME_ROOT/lib64:$DNSCA_RUNTIME_ROOT/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
unset DNSCA_ENV_ROOT DNSCA_RUNTIME_ROOT

printf 'DN-SCA-TUS ARM64 environment activated\n'
printf 'Python: %s\n' "$(python --version 2>&1)"
printf 'NEST module: %s\n' "$DNSCA_CEREBMODULE_PATH"
