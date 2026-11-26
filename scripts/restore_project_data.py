#!/usr/bin/env python3
"""Restore selected project data at their recorded paths; verify each part and each file."""
import argparse
import csv
import gzip
import hashlib
import json
import os
import subprocess
import tarfile
import tempfile
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

REPO = "zmneuron/DN_SCA_TUS_open_source"
BASE_TAG = "server-data-20261126"
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PLAIN = "research/open_data_v25_sca1_cell_resolved/raw/GSE246183_211027_mouse.h5ad"
CONDA = "dist/environment/dn-sca-tus-conda.tar.gz"
OFFLINE = "dist/dn-sca-tus-model-v1.0.0-offline-internal-rc.tar.zst"


def digest(stream, target=None):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(4 * 1024**2), b""):
        h.update(block)
        if target is not None:
            target.write(block)
    return h.hexdigest()


def file_hash(path):
    with path.open("rb") as source:
        return digest(source)


def target(root, name):
    rel = PurePosixPath(name)
    if not rel.parts or rel.is_absolute() or any(p in {"..", ".git"} for p in rel.parts):
        raise ValueError("Invalid archive path " + name)
    out = root / name
    if out.resolve() != out:
        raise ValueError("Symlink in destination path " + name)
    return out


def save(source, out, row, replace, mode=0o600):
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out.parent, prefix=".dnsca-", delete=False) as f:
        tmp = Path(f.name)
        try:
            if digest(source, f) != row["sha256"] or f.tell() != int(row["bytes"]):
                raise ValueError("File verification failed: " + str(out))
            os.fchmod(f.fileno(), mode & 0o777)
            f.flush()
            if replace:
                os.replace(tmp, out)
            else:
                os.link(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)


def extract(tag, checks, pending, asset_dir, replace):
    with tempfile.TemporaryDirectory() as tmp:
        if asset_dir is None:
            part_dir = Path(tmp)
            pattern = next(iter(checks)).split(".part-")[0] + ".part-*"
            subprocess.run(["gh", "release", "download", tag, "-R", REPO,
                            "--pattern", pattern, "-D", str(part_dir)], check=True)
        else:
            part_dir = asset_dir / tag if (asset_dir / tag).is_dir() else asset_dir
        parts = []
        for n, h in sorted(checks.items()):
            p = target(part_dir.resolve(), n)
            if file_hash(p) != h:
                raise ValueError("Part verification failed: " + n)
            parts.append(str(p))
        if not parts:
            raise ValueError("No verified parts for " + tag)
        with ExitStack() as stack:
            cat = stack.enter_context(subprocess.Popen(["cat", *parts], stdout=subprocess.PIPE))
            zstd = stack.enter_context(subprocess.Popen(["zstd", "-q", "-dc"], stdin=cat.stdout, stdout=subprocess.PIPE))
            cat.stdout.close()
            with tarfile.open(fileobj=zstd.stdout, mode="r|") as archive:
                for member in archive:
                    if member.name in pending:
                        row, out = pending.pop(member.name)
                        if not member.isfile():
                            raise ValueError("Expected regular file: " + member.name)
                        save(archive.extractfile(member), out, row, replace, member.mode)
            # GNU tar places zero padding after the last member.
            while zstd.stdout.read(1024 * 1024):
                pass
            if zstd.wait() or cat.wait() or pending:
                raise ValueError("Incomplete archive " + tag)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sel = parser.add_mutually_exclusive_group(required=True)
    sel.add_argument("--all", action="store_true")
    sel.add_argument("--group", help="Archive group in data/archive-files.tsv, or server-updates")
    sel.add_argument("--path", help="A repository-relative file or directory")
    parser.add_argument("--dest", type=Path, default=ROOT)
    parser.add_argument("--assets-dir", type=Path, help="Use already-downloaded parts (one folder per tag)")
    parser.add_argument("--replace", action="store_true", help="Replace differing destination files")
    args = parser.parse_args()
    dest = args.dest.resolve()
    with (DATA / "archive-files.tsv").open() as f:
        base = {row["path"]: row for row in csv.DictReader(f, delimiter="\t")}
    live_path = DATA / "server-updates.json"
    live = json.loads(live_path.read_bytes()) if live_path.is_file() else {"files": {}, "archives": {}}
    records = {**base, **live["files"]}
    base_parts = defaultdict(dict)
    for line in (DATA / "archive-parts.sha256").read_text().splitlines():
        h, name = line.split("  ", 1)
        base_parts[name.split(".tar.zst.part-")[0]][name] = h
    prefix = str(PurePosixPath(args.path)) if args.path else None
    selected = {p: row for p, row in records.items() if row and (
        args.all or (prefix and (p == prefix or p.startswith(prefix + "/"))) or
        (args.group and args.group == base.get(p, {"archive": "server-updates"})["archive"].split(":")[-1]))}
    if not selected:
        parser.error("No matching files in the current data index")
    pending = defaultdict(dict)
    derived = {}
    reused = 0
    with tempfile.TemporaryDirectory() as tmp:
        for p, row in selected.items():
            out = target(dest, p)
            if out.exists():
                if file_hash(out) == row["sha256"]:
                    reused += 1
                    continue
                if not args.replace:
                    raise FileExistsError("Different local file, choose a new --dest or --replace: " + str(out))
            if row["archive"].startswith(("gunzip:", "extract:")):
                derived[p] = out
            else:
                pending[row["archive"]][p] = (row, out)
        sources = {}
        for p in derived:
            src = PLAIN + ".gz" if p == PLAIN else OFFLINE
            source_row = base[src]
            pack = pending[source_row["archive"]]
            if src in pack:
                sources[p] = pack[src][1]
            else:
                orig = target(dest, src)
                if orig.is_file() and file_hash(orig) == source_row["sha256"]:
                    sources[p] = orig
                else:
                    sources[p] = Path(tmp) / Path(src).name
                    pack[src] = (source_row, sources[p])
        for group, files in pending.items():
            if not files:
                continue
            if group in live["archives"]:
                tag, checks = group, live["archives"][group]
            else:
                tag, checks = BASE_TAG, base_parts[group]
            print("Restoring", group, len(files), flush=True)
            extract(tag, checks, files, args.assets_dir, args.replace)
        for p, output in derived.items():
            if p == PLAIN:
                with gzip.open(sources[p], "rb") as stream:
                    save(stream, output, base[p], args.replace)
            elif p == CONDA:
                member = "dn-sca-tus-model-v1.0.0-offline/" + CONDA
                with subprocess.Popen(["tar", "-xOf", str(sources[p]), member], stdout=subprocess.PIPE) as proc:
                    save(proc.stdout, output, base[p], args.replace)
                    if proc.wait():
                        raise ValueError("Could not extract embedded Conda pack")
            else:
                raise ValueError("Unknown derived file " + p)
    print(f"Verified {len(selected)} files ({reused} already present)")


if __name__ == "__main__":
    main()
