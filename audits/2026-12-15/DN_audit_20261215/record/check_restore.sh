#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AUDIT_PYTHON:?Python 3.10 environment}"
: "${AUDIT_REPO:?Original project path}"
: "${AUDIT_VERIFICATION_DIR:?New temp location}"
date -Iseconds
"$AUDIT_PYTHON" -B tests/restore.py --repo "$AUDIT_REPO" --out "$AUDIT_VERIFICATION_DIR"
"$AUDIT_VERIFICATION_DIR/reproduce.sh"
date -Iseconds
