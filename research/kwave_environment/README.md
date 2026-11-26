# k-Wave CPU environment status

The environment is pinned to `k-wave-python` commit `8e738e140b3002a2d97d76c1681490462089f64c`.

On the current Linux ARM64 host, the import attempted a platform-binary download before the documented Python/NumPy backend could start. The attempt was stopped after 90 seconds. Therefore this environment is **blocked**, not validated.

`scripts/acoustic/prepare_kwave_environment.sh` remains the reproducible installer. Do not mark a field as `real_imaging_kwave` until `scripts/acoustic/kwave_smoke_test.py` completes and the environment manifest is updated with its output.
