from pathlib import Path

from scripts.research.download_gse246183_h5ad import chunk_plan, valid_chunk


def test_chunk_plan_is_complete_and_nonoverlapping():
    plan = chunk_plan(25, 8)
    assert plan == [
        {"index": 0, "start": 0, "end": 7},
        {"index": 1, "start": 8, "end": 15},
        {"index": 2, "start": 16, "end": 23},
        {"index": 3, "start": 24, "end": 24},
    ]


def test_valid_chunk_requires_exact_byte_count(tmp_path: Path):
    chunk = tmp_path / "part.bin"
    chunk.write_bytes(b"12345678")
    assert valid_chunk(chunk, 8, 15) is True
    assert valid_chunk(chunk, 8, 16) is False
