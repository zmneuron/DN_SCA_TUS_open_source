from pathlib import Path
from types import SimpleNamespace

from dn_sca_tus.extensions.dn_direct.runner import _configure_stage_module


def test_stage_module_outputs_are_redirected(tmp_path: Path):
    nested = SimpleNamespace()
    module = SimpleNamespace(gate25=nested)

    _configure_stage_module(module, tmp_path)

    assert module.MODULE_DIR == tmp_path
    assert module.DATA_ROOT == tmp_path / "data"
    assert module.FIGURES_DIR == tmp_path / "figures"
    assert nested.MODULE_DIR == tmp_path / "dn25_support"
