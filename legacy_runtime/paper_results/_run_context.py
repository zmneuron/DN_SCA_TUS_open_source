from __future__ import annotations

from contextlib import contextmanager


@contextmanager
def paper_results_run(_owner: str):
    yield


def run_in_paper_results_context(owner, callback):
    with paper_results_run(owner):
        return callback()

