# k-Wave ARM64 CPU runtime

Validated on 2026-07-16 using the official `k-wave-python` source at commit `8e738e140b3002a2d97d76c1681490462089f64c`.

## Result

- Backend: official `backend="python", device="cpu"` NumPy solver.
- Platform: Linux ARM64/aarch64.
- Uniform-medium smoke test: passed.
- Two repeated runs produced byte-identical NPZ output.
- C++ fallback was not compiled because the preferred official Python CPU backend passed.

## Reproduce

```bash
cd /root/work/DN_SCA_TUS_open_source
scripts/acoustic/kwave_backend/run_python_backend.sh
```

The command prepares import-only placeholders for upstream's unused OMP/CUDA download bootstrap, then explicitly runs the Python CPU solver. The placeholders terminate with exit code 126 if accidentally executed and are not an ARM64 C++ backend.

## Outputs

- `outputs/uniform_medium_python_cpu_pressure.npz`
- `outputs/uniform_medium_python_cpu_report.json`
- `outputs/reproducibility_report.json`
- `runtime_manifest.json`
- `logs/04_uniform_medium_python_cpu.log`
- `logs/05_import_trace.log` records the original unconditional-download failure.

This result validates runtime feasibility only. It does not constitute a real CT/MRI skull pressure field.
