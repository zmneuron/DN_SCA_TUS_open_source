from pathlib import Path

from dn_sca_tus import cli


def run_dn59(monkeypatch, tmp_path: Path, passed: bool) -> int:
    monkeypatch.setattr(
        cli,
        "run_extension",
        lambda *args, **kwargs: {"summary": {"adapter_pass_all": passed}},
    )
    input_path = tmp_path / "input.csv"
    input_path.write_text("placeholder\n", encoding="utf-8")
    return cli.main(
        [
            "extension",
            "run",
            "dn59",
            "--input",
            str(input_path),
            "--output-dir",
            str(tmp_path / "output"),
        ]
    )


def test_dn59_blocked_adapter_returns_nonzero(monkeypatch, tmp_path):
    assert run_dn59(monkeypatch, tmp_path, False) == 1


def test_dn59_passed_adapter_returns_zero(monkeypatch, tmp_path):
    assert run_dn59(monkeypatch, tmp_path, True) == 0
