from __future__ import annotations

import importlib.abc
import os
import re
import sys
from pathlib import Path


_APPLIED = False


def apply_runtime_compatibility() -> None:
    global _APPLIED
    if _APPLIED:
        return
    _sanitize_external_paths()
    _patch_numpy_aliases()
    _patch_bsb_hdf5_mpi4py_communicator()
    _install_bsb_nest_single_rank_patch()
    _APPLIED = True


def _sanitize_external_paths() -> None:
    pattern = re.compile(r"/usr/lib/python\d+\.\d+/site-packages/?$")
    if "/anaconda3/envs/" not in str(sys.prefix):
        return
    sys.path[:] = [path for path in sys.path if not pattern.search(str(path))]
    raw = os.environ.get("PYTHONPATH", "")
    if raw:
        kept = [path for path in raw.split(os.pathsep) if not pattern.search(path)]
        if kept:
            os.environ["PYTHONPATH"] = os.pathsep.join(kept)
        else:
            os.environ.pop("PYTHONPATH", None)


def _patch_numpy_aliases() -> None:
    try:
        import numpy as np
    except Exception:
        return
    if not hasattr(np, "float_") and hasattr(np, "float64"):
        np.float_ = np.float64


def _patch_bsb_hdf5_mpi4py_communicator() -> None:
    """Adapt mpi4py's upper-case communicator API for BSB-HDF5."""
    try:
        import bsb.services.mpilock as mpilock
    except Exception:
        return
    controller = getattr(mpilock, "MockedWindowController", None)
    if controller is None or getattr(controller, "_dn_sca_mpi4py_patched", False):
        return
    original_init = controller.__init__

    def compatible_init(self, comm=None, master=0):
        if comm is not None and not hasattr(comm, "get_size") and hasattr(comm, "Get_size"):
            class CommunicatorAdapter:
                def __init__(self, wrapped):
                    self._wrapped = wrapped

                def get_size(self):
                    return self._wrapped.Get_size()

                def get_rank(self):
                    return self._wrapped.Get_rank()

                def barrier(self):
                    return self._wrapped.Barrier()

            comm = CommunicatorAdapter(comm)
        return original_init(self, comm=comm, master=master)

    controller.__init__ = compatible_init
    controller._dn_sca_mpi4py_patched = True


def _patch_bsb_nest_single_rank_communicator(module) -> None:
    try:
        adapter_class = module.NestAdapter
    except Exception:
        return
    if getattr(adapter_class, "_dn_sca_single_rank_comm_patched", False):
        return

    def _set_settings(self, simulation):
        nest = module.nest
        nest.set_verbosity(simulation.verbosity)
        nest.resolution = simulation.resolution
        nest.overwrite_files = True
        communicator = getattr(self, "comm", None)
        communicator_size = None
        if communicator is not None:
            for method_name in ("get_size", "Get_size"):
                try:
                    communicator_size = int(getattr(communicator, method_name)())
                    break
                except Exception:
                    continue
        if communicator is not None and (communicator_size is None or communicator_size > 1):
            if "mpi4py" in sys.modules:
                native_communicator = getattr(communicator, "_comm", communicator)
                nest.set_communicator.__func__(native_communicator)
        if simulation.seed is not None:
            nest.rng_seed = simulation.seed

    adapter_class.set_settings = _set_settings
    adapter_class.load_modules = _load_nest_modules_once
    adapter_class._dn_sca_single_rank_comm_patched = True


def _cerebmodule_loaded(nest) -> bool:
    try:
        nest.GetDefaults("eglif_cond_alpha_multisyn_ca")
        return True
    except Exception:
        return False


def _resolved_nest_module(module: str) -> str:
    if Path(module).stem != "cerebmodule":
        return module
    bundled = os.environ.get("DNSCA_CEREBMODULE_PATH")
    if not bundled:
        raise RuntimeError("DNSCA_CEREBMODULE_PATH is required for cerebmodule")
    path = Path(bundled).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Bundled cerebmodule is missing: {path}")
    return str(path)


def _load_nest_modules_once(self, simulation) -> None:
    import nest

    for configured_module in simulation.modules:
        if Path(str(configured_module)).stem == "cerebmodule" and _cerebmodule_loaded(nest):
            continue
        resolved = _resolved_nest_module(str(configured_module))
        nest.Install(resolved)
        self.loaded_modules.add(resolved)


def _patch_bsb_nest_simulation(module) -> None:
    simulation_class = module.NestSimulation
    if getattr(simulation_class, "_dn_sca_module_boot_patched", False):
        return

    def _boot(self):
        import nest

        for configured_module in self.modules:
            nest.Install(_resolved_nest_module(str(configured_module)))

    simulation_class.__boot__ = _boot
    simulation_class._dn_sca_module_boot_patched = True


class _BSBNestAdapterPatchLoader(importlib.abc.Loader):
    def __init__(self, wrapped):
        self._wrapped = wrapped
        self._dn_sca_wrapped = True

    def create_module(self, spec):
        if hasattr(self._wrapped, "create_module"):
            return self._wrapped.create_module(spec)
        return None

    def exec_module(self, module) -> None:
        self._wrapped.exec_module(module)
        if module.__name__ == "bsb_nest.adapter":
            _patch_bsb_nest_single_rank_communicator(module)
        elif module.__name__ == "bsb_nest.simulation":
            _patch_bsb_nest_simulation(module)


class _BSBNestAdapterPatchFinder(importlib.abc.MetaPathFinder):
    _targets = {"bsb_nest.adapter", "bsb_nest.simulation"}
    _dn_sca_bsb_nest_patch_finder = True

    def find_spec(self, fullname, path, target=None):
        if fullname not in self._targets:
            return None
        for finder in sys.meta_path:
            if finder is self or getattr(finder, "_dn_sca_bsb_nest_patch_finder", False):
                continue
            spec = finder.find_spec(fullname, path, target) if hasattr(finder, "find_spec") else None
            if spec is not None:
                break
        else:
            return None
        if spec.loader is not None and not getattr(spec.loader, "_dn_sca_wrapped", False):
            spec.loader = _BSBNestAdapterPatchLoader(spec.loader)
        return spec


def _install_bsb_nest_single_rank_patch() -> None:
    if "bsb_nest.adapter" in sys.modules:
        _patch_bsb_nest_single_rank_communicator(sys.modules["bsb_nest.adapter"])
    if "bsb_nest.simulation" in sys.modules:
        _patch_bsb_nest_simulation(sys.modules["bsb_nest.simulation"])
    if not any(getattr(finder, "_dn_sca_bsb_nest_patch_finder", False) for finder in sys.meta_path):
        sys.meta_path.insert(0, _BSBNestAdapterPatchFinder())
