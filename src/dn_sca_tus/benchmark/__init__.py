__all__ = [
    "build_dn_tus_nest_simulator",
    "calibrate_dn_tus_adapter",
    "calibrate_normal_v2",
    "run_dn_tus_benchmark",
    "run_normal_v2_benchmark",
]


def __getattr__(name: str):
    if name == "calibrate_normal_v2":
        from .calibration import calibrate_normal_v2

        return calibrate_normal_v2
    if name == "calibrate_dn_tus_adapter":
        from .dn_tus_calibration import calibrate_dn_tus_adapter

        return calibrate_dn_tus_adapter
    if name == "build_dn_tus_nest_simulator":
        from .dn_tus_nest import build_dn_tus_nest_simulator

        return build_dn_tus_nest_simulator
    if name == "run_dn_tus_benchmark":
        from .dn_tus_protocols import run_dn_tus_benchmark

        return run_dn_tus_benchmark
    if name == "run_normal_v2_benchmark":
        from .protocols import run_normal_v2_benchmark

        return run_normal_v2_benchmark
    raise AttributeError(name)
