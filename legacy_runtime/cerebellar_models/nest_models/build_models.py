import shutil
import os
from os import makedirs
from os.path import abspath, dirname, exists, isdir, join

import appdirs
# from pynestml.frontend.pynestml_frontend import generate_target

_cereb_dirs = appdirs.AppDirs("cerebellar_models")
_cache_path = _cereb_dirs.user_cache_dir

# 默认静默：隐藏 NEST banner / NESTML+CMake 构建噪音。
# 需要完整日志时：export CEREB_VERBOSE=1
_VERBOSE = os.getenv("CEREB_VERBOSE", "0").strip() in ("1", "true", "True", "yes", "YES")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except Exception:
        return int(default)


class _MPIShim:
    """
    Keep build_models independent from BSB's MPI loader.

    In the DN_SCA1 environment, importing `bsb.services.MPI` before `nest`
    can pull in a conflicting MPI runtime and break the NEST extension load.
    For model compilation we only need a rank/size gate, so environment-based
    MPI detection is sufficient and much more robust.
    """

    @staticmethod
    def get_rank() -> int:
        return _env_int("OMPI_COMM_WORLD_RANK", _env_int("PMI_RANK", 0))

    @staticmethod
    def get_size() -> int:
        return _env_int("OMPI_COMM_WORLD_SIZE", _env_int("PMI_SIZE", 1))


MPI = _MPIShim()


class _suppress_fds:
    """
    静默 stdout/stderr（含子进程输出）。
    放在 build_models 内部是为了覆盖“import 时就触发构建”的路径。
    """

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._devnull = None
        self._old_out = None
        self._old_err = None

    def __enter__(self):
        if not self.enabled:
            return self
        self._devnull = os.open(os.devnull, os.O_WRONLY)
        self._old_out = os.dup(1)
        self._old_err = os.dup(2)
        os.dup2(self._devnull, 1)
        os.dup2(self._devnull, 2)
        return self

    def __exit__(self, exc_type, exc, tb):
        if not self.enabled:
            return False
        try:
            os.dup2(self._old_out, 1)
            os.dup2(self._old_err, 2)
        finally:
            for fd in (self._old_out, self._old_err, self._devnull):
                try:
                    if fd is not None:
                        os.close(fd)
                except Exception:
                    pass
        return False


def _ensure_nest_ll_api(nest) -> None:
    """
    Some NEST Python distributions don't expose `ll_api` at the top level, while
    PyNESTML expects `nest.ll_api.sli_func(...)` to exist. Try to import and
    attach it for compatibility.
    """
    if hasattr(nest, "ll_api"):
        return
    try:
        import importlib

        ll_api = importlib.import_module("nest.ll_api")
        nest.ll_api = ll_api  # type: ignore[attr-defined]
    except Exception:
        # If it doesn't exist, callers will fail with a clearer error later.
        return


def _get_nest_prefix(nest) -> str:
    """
    Prefer the public PyNEST API to obtain the installation prefix.

    Some NEST/PyNEST distributions print cryptic messages when going through
    ll_api/SLI wrappers (e.g. `Float.__new__() missing ...`). We try the
    supported `GetKernelStatus('prefix')` first and only fall back to SLI
    if needed.
    """
    # Newer PyNEST: GetKernelStatus("key") works
    try:
        prefix = nest.GetKernelStatus("prefix")
        if isinstance(prefix, str) and prefix:
            return prefix
    except Exception:
        pass

    # Older PyNEST: only dict form
    try:
        ks = nest.GetKernelStatus()
        prefix = ks.get("prefix") if hasattr(ks, "get") else None
        if isinstance(prefix, str) and prefix:
            return prefix
    except Exception:
        pass

    # Last resort: SLI
    _ensure_nest_ll_api(nest)
    if not hasattr(nest, "ll_api"):
        sli_prefix = None
    else:
        try:
            sli_prefix = nest.ll_api.sli_func("statusdict/prefix ::")
            if isinstance(sli_prefix, str) and sli_prefix:
                return sli_prefix
        except Exception:
            sli_prefix = None

    # Some conda PyNEST builds return None for the prefix query even though
    # dynamic modules live under sys.prefix/lib/nest. Use that conventional
    # location before giving up, so a compatible prebuilt module does not
    # trigger an unnecessary NESTML rebuild.
    try:
        import sys

        candidate = join(sys.prefix, "lib", "nest")
        if exists(candidate) and isdir(candidate):
            return sys.prefix
    except Exception:
        pass

    raise RuntimeError(
        "Unable to determine NEST installation prefix: "
        "neither nest.GetKernelStatus('prefix'), nest.ll_api, nor sys.prefix/lib/nest is available."
    )


def _get_installed_module_path(nest, module_name: str) -> str:
    """
    Best-effort locate the installed NEST module file on disk.
    Returns a path like <prefix>/lib/nest/<module_name>.so on Linux.
    """
    prefix = _get_nest_prefix(nest)
    preferred = join(prefix, "lib", "nest", f"{module_name}.so")
    if exists(preferred):
        return preferred
    fallback = join(prefix, f"{module_name}.so")
    return fallback


def _module_is_compatible(nest, module_name: str) -> bool:
    """
    Verify that the installed module provides the expected model interface.
    This prevents subtle 'old module but import succeeds' situations.
    """
    try:
        nest.Install(module_name)
    except nest.NESTErrors.DynamicModuleManagementError as e:
        # If it's already loaded, we can still probe the model defaults.
        if "loaded already" not in getattr(e, "message", ""):
            return False
    try:
        defaults = nest.GetDefaults("eglif_cond_alpha_multisyn_ca")
    except Exception:
        return False
    # [兼容性检查] 确保已安装的模块提供当前版本需要的关键参数接口。
    # Phase-2 之后，eglif_cond_alpha_multisyn_ca 已切换为纯 I_stim / I_tus_sonic
    # surrogate 主线，因此若旧 module 仍暴露 mechanosensitive 时代的接口，会被强制重编译。
    # NOTE: Keep this list in sync with the NESTML model interface.
    # If the module imports but misses any of these keys, we force a rebuild.
    required = {
        "E_K",
        "g_AHP",
        "Kd_Ca",
        # T-type (LVA) Ca channel interface (added for cell-type specific TUS modulation)
        "g_Ca_T",
        "tau_h_T",
    }
    if not required.issubset(set(defaults.keys())):
        return False
    try:
        mechanistic_defaults = nest.GetDefaults("eglif_cond_alpha_multisyn_ca_dn_tus")
    except Exception:
        return False
    continuous_inputs = mechanistic_defaults.get("continuous_inputs", {})
    recordables = set(mechanistic_defaults.get("recordables", ()))
    return (
        continuous_inputs
        == {"I_STIM": 0, "G_FAST": 1, "G_K_US": 2, "G_GABA_TONIC": 3}
        and {"I_fast", "I_K_US", "I_GABA_tonic", "I_tus_mechanistic"}.issubset(recordables)
    )


def _sources_newer_than_module(model_dir: str, module_path: str) -> bool:
    try:
        module_mtime = os.path.getmtime(module_path)
    except OSError:
        return True
    newest_src = 0.0
    try:
        for name in os.listdir(model_dir):
            if name.endswith(".nestml"):
                newest_src = max(newest_src, os.path.getmtime(join(model_dir, name)))
    except OSError:
        # If we can't inspect sources, fall back to not forcing rebuild.
        return False
    return newest_src > module_mtime


def _build_nest_models(
    model_dir=dirname(__file__),
    build_dir=join(_cache_path, "nest_build"),
    module_name="cerebmodule",
    redo=False,
):
    """
    Build all the nestml models within the provided model directory and deploy them.

    :param str model_dir: Directory containing the nestml files to compile
    :param str build_dir: Directory where the nest models will be compiled
    :param str module_name: Name of the nest module produced as outcome.
    :param bool redo: Flag to force rebuild the nest models.
    """

    model_dir = abspath(model_dir)
    if MPI.get_size() == 1 or MPI.get_rank() == 0:
        # Preload h5py before importing system NEST. In the mixed
        # system-NEST/conda-h5py stack, this stabilizes HDF5 symbol
        # resolution for SONATA-related imports.
        import h5py  # noqa: F401

        # 导入 nest 会打印 banner；构建阶段默认静默
        with _suppress_fds(enabled=not _VERBOSE):
            import nest

        # Decide whether we should rebuild:
        # - user explicitly forces rebuild (redo=True or env var)
        # - module missing / incompatible (e.g. model exists but lacks expected params)
        # - sources newer than installed module (common when switching branches)
        force_env = os.getenv("CEREB_REBUILD_NEST_MODELS", "0").strip() in ("1", "true", "True", "yes", "YES")
        if not redo:
            redo = force_env

        if not redo:
            nest.ResetKernel()
            module_path = _get_installed_module_path(nest, module_name)
            # If the installed module imports and exposes the expected model
            # interface, prefer reproducible reuse over opportunistic rebuilds.
            # NESTML rebuilds are environment-sensitive; source timestamp drift
            # alone should not break paper runs. Set CEREB_REBUILD_ON_SOURCE_NEWER=1
            # when an intentional NESTML rebuild is required.
            module_compatible = _module_is_compatible(nest, module_name)
            rebuild_on_source_newer = os.getenv(
                "CEREB_REBUILD_ON_SOURCE_NEWER", "0"
            ).strip() in ("1", "true", "True", "yes", "YES")
            if not module_compatible:
                redo = True
            elif rebuild_on_source_newer and _sources_newer_than_module(model_dir, module_path):
                redo = True
            # Always reset after probing to keep kernel clean.
            nest.ResetKernel()

        if not redo:
            # Module exists, is compatible, and sources are not newer.
            return
        if not (exists(model_dir) and isdir(model_dir)):
            raise OSError("Model directory does not exist: {}".format(model_dir))
        if exists(build_dir) and isdir(build_dir):
            shutil.rmtree(build_dir)
        makedirs(build_dir)

        # NESTML 生成/编译会调用子进程（CMake/make）并输出大量日志；默认静默
        # Match the codegen templates to the installed NEST version (important for interface details,
        # e.g. mapping of continuous input ports like I_stim).
        nest_version_env = os.getenv("CEREB_NEST_VERSION", "").strip()
        nest_version = None
        if nest_version_env:
            nest_version = nest_version_env
        else:
            try:
                # Example: "3.8.0" -> "3.8"
                v = getattr(nest, "__version__", "")
                parts = str(v).split(".")
                if len(parts) >= 2:
                    nest_version = f"{parts[0]}.{parts[1]}"
            except Exception:
                nest_version = None
        if not nest_version:
            nest_version = "3.8"

        with _suppress_fds(enabled=not _VERBOSE):
            from pynestml.frontend.pynestml_frontend import generate_target
            generate_target(
                input_path=model_dir,
                target_platform="NEST",
                target_path=build_dir,
                module_name=module_name,
                codegen_opts={"nest_version": nest_version},
            )
