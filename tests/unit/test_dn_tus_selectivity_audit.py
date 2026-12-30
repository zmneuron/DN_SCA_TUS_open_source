from pathlib import Path

import pytest

from scripts.research.audit_dn_tus_selectivity import (
    _effect_rows,
    _missing_result_assets,
)


def test_missing_historical_effect_csv_is_explicitly_detected(tmp_path: Path):
    run_map = {
        "direct": (tmp_path / "run", tmp_path / "control"),
    }
    missing = _missing_result_assets(run_map)
    assert missing == [str(tmp_path / "control"), str(tmp_path / "run")]


def test_effect_rows_raises_a_specific_missing_asset_error(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="missing dn_tus_effects.csv"):
        _effect_rows(tmp_path / "absent")
