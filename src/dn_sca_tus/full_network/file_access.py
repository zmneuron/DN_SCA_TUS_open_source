"""Custodian-side path, file identity and byte checks in that order.

Only for a locally staged read-only study snapshot. File metadata alone is
not evidence of the stated source. The custodian must independently verify
the crosswalk and prevent edits during this window.
"""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import stat


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("stage a separate regular file for each observation")
    return {"device":info.st_dev, "inode":info.st_ino}


def path_pin(path):
    path = Path(path).absolute()
    try:
        if path != path.resolve(strict=True):
            raise ValueError("do not follow links or relative parent components in staged inputs")
        info = path.lstat()
    except (OSError, RuntimeError) as exc:
        raise ValueError("unavailable staged source") from exc
    return dict(_identity(info), path_sha256=sha256(os.fsencode(path)).hexdigest())


def pin_paths(files, expected):
    if set(files) != set(expected):
        raise ValueError("staged files must cover every declared sample exactly once")
    pins = {key:path_pin(path) for key,path in files.items()}
    if len({(p["device"],p["inode"]) for p in pins.values()}) != len(pins):
        raise ValueError("overlapping input and observation files")
    return pins


def ensure_paths(files, pins):
    if pin_paths(files, pins) != pins:
        raise ValueError("source path or file identity changed since staging")


def read_pinned(path, pin, digest):
    """Opening another split by accidentally swapping paths must not be possible."""
    if path_pin(path) != pin:
        raise ValueError("unregistered source path")
    try:
        fd = os.open(Path(path).absolute(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream:
            before = os.fstat(stream.fileno())
            if _identity(before) != {k:pin[k] for k in ("device","inode")}:
                raise ValueError("changed source identity at open")
            data = stream.read()
            after = os.fstat(stream.fileno())
            if before.st_ctime_ns != after.st_ctime_ns or before.st_size != after.st_size:
                raise ValueError("source changed during reading")
    except OSError as exc:
        raise ValueError("unable to open registered sample") from exc
    if sha256(data).hexdigest() != digest:
        raise ValueError("source content digest mismatch")
    return data
