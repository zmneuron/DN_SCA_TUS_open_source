from pathlib import Path

from scripts.research.download_gse160471_mouse_rdata import chunk_plan, valid_chunk


def test_gse160471_chunk_plan_is_complete():
    assert chunk_plan(17, 8) == [
        {"index": 0, "start": 0, "end": 7},
        {"index": 1, "start": 8, "end": 15},
        {"index": 2, "start": 16, "end": 16},
    ]


def test_gse160471_valid_chunk_requires_exact_size(tmp_path: Path):
    path = tmp_path / "part.bin"
    path.write_bytes(b"12345678")
    assert valid_chunk(path, 0, 7) is True
    assert valid_chunk(path, 0, 8) is False
