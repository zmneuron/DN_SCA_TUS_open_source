import pytest

from dn_sca_tus.full_network import (
    AcousticCalibration,
    BidirectionalTUSRequest,
    CellTypeTransfer,
    build_default_manifest,
    run_bidirectional_route_control,
    run_route_controls,
)


def test_route_controls_require_explicit_synthetic_opt_in():
    with pytest.raises(ValueError, match="synthetic_opt_in"):
        run_route_controls(build_default_manifest(), duration_ms=1.0, seed=7)


def test_route_controls_fail_closed_before_runner_creation(monkeypatch):
    def unexpected_runner(*args, **kwargs):
        raise AssertionError("runner must not be created without explicit opt-in")

    monkeypatch.setattr(
        "dn_sca_tus.full_network.route_controls.FullNetworkRunner.__init__",
        unexpected_runner,
    )
    with pytest.raises(ValueError, match="synthetic_opt_in"):
        run_route_controls(build_default_manifest(), duration_ms=1.0, seed=7)


@pytest.mark.parametrize("kwargs", [
    {"pressure_pa": True},
    {"gain_nS_per_pa": True},
    {"pressure_pa": float("nan")},
    {"gain_nS_per_pa": float("inf")},
    {"pressure_pa": -1.0},
    {"gain_nS_per_pa": -1.0},
])
def test_route_controls_reject_nonphysical_synthetic_numeric_inputs(kwargs):
    with pytest.raises(ValueError, match="synthetic pressure and gain"):
        run_route_controls(build_default_manifest(), duration_ms=1.0, seed=7,
                           synthetic_opt_in=True, **kwargs)


def test_route_controls_share_scaffold_and_emit_all_routes():
    result = run_route_controls(build_default_manifest(), duration_ms=1.0, seed=7,
                                synthetic_opt_in=True)
    assert set(result["receipts"]) == {"sham", "direct_lcn", "sensory_auditory", "off_focus"}
    for route, receipt in result["receipts"].items():
        assert receipt["dynamic_backend_cells"] == 2576
        assert receipt["dynamic_backend_edges"] == 70876
        assert receipt["dynamic_backend_pathways"] == 50
        assert receipt["tus_route"] == route
    assert result["receipts"]["sham"]["tus_active_blocks"] == 0
    assert result["receipts"]["direct_lcn"]["tus_active_blocks"] == 1
    assert result["receipts"]["sensory_auditory"]["tus_active_blocks"] == 1
    assert result["receipts"]["off_focus"]["tus_active_blocks"] == 1
    assert result["synthetic_opt_in"] is True


def _direct_transfers():
    return {
        "Lat_E_L": CellTypeTransfer("Lat_E_L", 0.02, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "Lat_I_local_L": CellTypeTransfer(
            "Lat_I_local_L", 0.008, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"
        ),
        "Lat_I_NO_L": CellTypeTransfer(
            "Lat_I_NO_L", 0.004, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"
        ),
    }


def test_bidirectional_route_control_delivers_signed_rows_against_sham():
    result = run_bidirectional_route_control(
        build_default_manifest(),
        request=BidirectionalTUSRequest(
            "direct_lcn", "inhibit", 500.0, 480.0, 1000.0, 0.5, 1.0,
            ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"), True,
        ),
        transfers=_direct_transfers(),
        seed=7,
        allow_representative_only_synthetic=True,
    )
    assert set(result["receipts"]) == {"sham", "direct_lcn"}
    assert result["request"]["signed_current_pa"] == {
        "Lat_E_L": -10.0,
        "Lat_I_local_L": 4.0,
        "Lat_I_NO_L": 2.0,
    }
    active = result["receipts"]["direct_lcn"]
    assert active["tus_signed_current_delivery"]["neural_steps"] == 10
    assert active["tus_signed_current_delivery"]["active_steps"] > 0
    assert result["receipts"]["sham"]["tus_active_blocks"] == 0
    coverage = active["tus_field_coverage"]
    assert coverage["mode"] == "representative_target_only"
    assert coverage["acoustic_exposure_target"] == "Lat_E_L"
    assert coverage["signed_transfer_targets_without_acoustic_target"] == [
        "Lat_I_local_L", "Lat_I_NO_L"
    ]
    assert coverage["multi_population_field_implemented"] is False
    assert coverage["representative_only_synthetic_opt_in"] is True


def test_bidirectional_route_control_rejects_multi_target_synthetic_without_explicit_opt_in(monkeypatch):
    request = BidirectionalTUSRequest(
        "sensory_auditory", "excite", 500.0, 480.0, 1000.0, 0.5, 1.0,
        ("MF_L", "IO_L"), True,
    )
    transfers = {
        "MF_L": CellTypeTransfer("MF_L", 0.01, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "IO_L": CellTypeTransfer("IO_L", 0.006, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
    }
    monkeypatch.setattr(
        "dn_sca_tus.full_network.route_controls.FullNetworkRunner.__init__",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("runner must not be created before representative-only guard")
        ),
    )
    with pytest.raises(ValueError, match="representative-only opt-in"):
        run_bidirectional_route_control(
            build_default_manifest(), request=request, transfers=transfers, seed=7,
        )


def test_route_controls_emit_uncovered_target_ledger_for_sensory_io():
    result = run_route_controls(
        build_default_manifest(), duration_ms=1.0, seed=7, synthetic_opt_in=True
    )
    coverage = result["tus_field_coverage"]["sensory_auditory"]
    assert coverage["declared_targets"] == ["MF_L", "IO_L"]
    assert coverage["representative_target"] == "MF_L"
    assert coverage["uncovered_declared_targets"] == ["IO_L"]
    assert coverage["multi_population_field_implemented"] is False


def test_bidirectional_route_control_rejects_missing_transfer_before_runner():
    request = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500.0, 480.0, 1000.0, 0.5, 1.0,
        ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"), True,
    )
    with pytest.raises(ValueError, match="transfer calibration"):
        run_bidirectional_route_control(
            build_default_manifest(), request=request,
            transfers={"Lat_E_L": _direct_transfers()["Lat_E_L"]}, seed=7,
        )


def test_bidirectional_route_control_rejects_pending_transfer_before_runner():
    request = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500.0, 480.0, 1000.0, 0.5, 1.0,
        ("Lat_E_L",), True,
    )
    pending = CellTypeTransfer("Lat_E_L", 0.02, 1, 100.0, 1000.0, 0.1, 0.8, "pending")
    with pytest.raises(ValueError, match="calibration is pending"):
        run_bidirectional_route_control(
            build_default_manifest(), request=request, transfers={"Lat_E_L": pending}, seed=7,
        )


def test_bidirectional_route_control_rejects_non_synthetic_transfer_without_acoustic_calibration():
    request = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500.0, 480.0, 1000.0, 0.5, 1.0,
        ("Lat_E_L",), False,
    )
    animal = CellTypeTransfer("Lat_E_L", 0.02, 1, 100.0, 1000.0, 0.1, 0.8, "animal", "a" * 64)
    with pytest.raises(ValueError, match="acoustic calibration"):
        run_bidirectional_route_control(
            build_default_manifest(), request=request, transfers={"Lat_E_L": animal}, seed=7,
        )


def test_bidirectional_route_control_rejects_non_synthetic_multi_target_without_field_map(monkeypatch):
    request = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500.0, 480.0, 1000.0, 0.5, 1.0,
        ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"), False,
    )
    transfers = {
        target: CellTypeTransfer(
            target, 0.02, 1, 100.0, 1000.0, 0.1, 0.8,
            "animal", "a" * 64,
        ) for target in request.targets
    }
    calibration = AcousticCalibration(
        "direct_lcn", 1.0, 1000.0, 400.0, 600.0, 100.0, 1000.0,
        0.1, 0.8, request.targets, "b" * 64, "c" * 64, "d" * 64,
        "e" * 64, "measured_in_situ", 0.1,
    )
    monkeypatch.setattr(
        "dn_sca_tus.full_network.route_controls.FullNetworkRunner.__init__",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("runner must not be created before population-wise field guard")
        ),
    )
    with pytest.raises(ValueError, match="population-wise acoustic field map"):
        run_bidirectional_route_control(
            build_default_manifest(), request=request, transfers=transfers,
            acoustic_calibration=calibration, seed=7,
        )


def test_bidirectional_route_control_overrides_condition_route_for_sensory_proxy():
    transfers = {
        "MF_L": CellTypeTransfer("MF_L", 0.01, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "IO_L": CellTypeTransfer("IO_L", 0.006, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
    }
    result = run_bidirectional_route_control(
        build_default_manifest(),
        request=BidirectionalTUSRequest(
            "sensory_auditory", "excite", 500.0, 480.0, 1000.0, 0.5, 1.0,
            ("MF_L", "IO_L"), True,
        ),
        transfers=transfers,
        seed=7,
        allow_representative_only_synthetic=True,
    )
    assert result["receipts"]["sensory_auditory"]["tus_route"] == "sensory_auditory"
    assert result["request"]["signed_current_pa"] == {"MF_L": 5.0, "IO_L": 3.0}


def test_bidirectional_route_control_requires_waveform_for_biphasic_request():
    with pytest.raises(ValueError, match="waveform"):
        run_bidirectional_route_control(
            build_default_manifest(),
            request=BidirectionalTUSRequest(
                "direct_lcn", "biphasic", 500.0, 480.0, 1000.0, 0.5, 1.0,
                ("Lat_E_L",), True,
            ),
            transfers={"Lat_E_L": _direct_transfers()["Lat_E_L"]},
            seed=7,
        )
