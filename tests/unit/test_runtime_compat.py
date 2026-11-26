from types import SimpleNamespace

from dn_sca_tus.runtime_compat import (
    _load_nest_modules_once,
    _patch_bsb_nest_single_rank_communicator,
    _resolved_nest_module,
)
from dn_sca_tus.simulation.runner import _materialize_run_scaffold


class _SetCommunicator:
    def __init__(self):
        self.calls = []

    def __func__(self, communicator):
        self.calls.append(communicator)


def _module():
    class Adapter:
        pass

    nest = SimpleNamespace(set_communicator=_SetCommunicator())
    nest.set_verbosity = lambda value: setattr(nest, "verbosity", value)
    return SimpleNamespace(NestAdapter=Adapter, nest=nest)


def test_single_rank_skips_nest_communicator_injection():
    module = _module()
    _patch_bsb_nest_single_rank_communicator(module)
    adapter = module.NestAdapter()
    adapter.comm = SimpleNamespace(get_size=lambda: 1, _comm="native")
    simulation = SimpleNamespace(verbosity="M_WARNING", resolution=0.1, seed=42)

    adapter.set_settings(simulation)

    assert module.nest.set_communicator.calls == []
    assert module.nest.rng_seed == 42
    assert module.nest.resolution == 0.1


def test_scaffold_is_materialized_inside_run_directory(tmp_path):
    source = tmp_path / "source.hdf5"
    source.write_bytes(b"frozen-scaffold")

    destination = _materialize_run_scaffold(source, tmp_path / "run")
    destination.write_bytes(b"runtime-mutation")

    assert source.read_bytes() == b"frozen-scaffold"
    assert destination == tmp_path / "run" / "data" / "input_scaffold.hdf5"


def test_cerebmodule_path_is_explicit_and_bundled(tmp_path, monkeypatch):
    module_path = tmp_path / "cerebmodule.so"
    module_path.write_bytes(b"module")
    monkeypatch.setenv("DNSCA_CEREBMODULE_PATH", str(module_path))

    assert _resolved_nest_module("cerebmodule") == str(module_path.resolve())


def test_loaded_cerebmodule_is_not_installed_again(monkeypatch):
    fake_nest = SimpleNamespace(
        GetDefaults=lambda model: {"model": model},
        Install=lambda module: (_ for _ in ()).throw(AssertionError(module)),
    )
    monkeypatch.setitem(__import__("sys").modules, "nest", fake_nest)
    adapter = SimpleNamespace(loaded_modules=set())

    _load_nest_modules_once(adapter, SimpleNamespace(modules=["cerebmodule"]))

    assert adapter.loaded_modules == set()
