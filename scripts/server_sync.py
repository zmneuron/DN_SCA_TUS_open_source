#!/usr/bin/env python3
"""One-way synchronization for the private DN-SCA-TUS checkout (systemd timers)."""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = "zmneuron/DN_SCA_TUS_open_source"
ORIGIN = "https://github.com/" + REPO + ".git"
LIMIT = 90 * 1024**2
QUIET = 10
MANIFEST = "SHA256SUMS"
LIVE = Path("data/server-updates.json")
STATE = Path(os.environ.get("STATE_DIRECTORY", "/var/lib/dnsca-github-sync"))
SCIENTIFIC = ["assets", "models", "legacy_runtime", "research", "runs", "results", "outputs", "dist"]
TOKEN = re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{28,}|(?im:^set-cookie:\s*\S|^authorization:\s*(?:basic|bearer) [^\s]{12,})")
BASE = Path("data/archive-files.tsv")
os.environ.update(GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1", GIT_LITERAL_PATHSPECS="1",
                  GIT_HTTP_LOW_SPEED_LIMIT="1024", GIT_HTTP_LOW_SPEED_TIME="60")


def command(args, data=None, env=None):
    timeout = 1200 if args[:3] == ["gh", "release", "upload"] else 600
    if args[0] == "bash":  # Packing a local batch may outlast a network operation.
        timeout = None
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, check=True, env=env, timeout=timeout).stdout


def git(*args, data=None, env=None):
    return command(["git", "-c", "core.hooksPath=/dev/null", *args], data, env)


def api(endpoint):
    return json.loads(command(["gh", "api", "repos/" + REPO + endpoint]))


def ensure_private():
    if api("")["visibility"] != "private":
        raise RuntimeError("GitHub repository must be private")
    for opts in (["--all"], ["--push", "--all"]):
        if git("remote", "get-url", *opts, "origin").decode().splitlines() != [ORIGIN]:
            raise RuntimeError("Git origin differs from the configured repository")


def names(blob):
    return [os.fsdecode(x) for x in blob.split(b"\0") if x]


def path_list(paths):
    return b"".join(os.fsencode(p) + b"\0" for p in paths)


def checksum(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024**2), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".dnsca-", delete=False) as f:
        f.write(data)
        if not path.is_absolute():
            os.fchmod(f.fileno(), path.stat().st_mode & 0o777 if path.exists() else 0o644)
    os.replace(f.name, path)


def write_json(path, value):
    atomic(path, (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())


def index():
    with BASE.open() as f:
        base = {r["path"]: r for r in csv.DictReader(f, delimiter="\t")}
    live = json.loads(LIVE.read_bytes()) if LIVE.exists() else {"archives": {}, "files": {}}
    return base, live


def stamp(p):
    try:
        s = Path(p).lstat()
    except FileNotFoundError:
        return None
    return [s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino]


def stable(s):
    return s is None or time.time_ns() - max(s[1:3]) >= QUIET * 10**9


def eligible(p):
    q = Path(p)
    return not (q.resolve() != Path.cwd() / q or any(c in {".git", "__pycache__", ".pytest_cache", ".ssh"} or
                 c.endswith((".gz.parts", ".egg-info")) or c.startswith(".dnsca-") for c in q.parts)
                or q.suffix.lower() in {".key", ".pem", ".swp", ".pyc", ".tmp", ".part"}
                or q.name in {".env", ".netrc", ".git-credentials", "id_rsa", "id_ed25519"}
                or (q.name.startswith(".env.") and q.name != ".env.example")
                or "\n" in p or "\r" in p or "\t" in p or "\\" in p)


def check_text(p):
    with open(p, "rb") as f:
        sample = f.read(8192)
        if b"\0" in sample:
            return
        block = sample
        while block:
            if TOKEN.search(block):
                raise ValueError("Credential-like content in " + p)
            nxt = f.read(2 * 1024**2)
            if not nxt:
                break
            block = block[-512:] + nxt


def repository_busy(gd):
    return any((gd / x).exists() for x in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                                            "rebase-merge", "rebase-apply", "sequencer"))


def check_source(changes, removed, head, stamps, committed):
    """Prepare a separate index, then publish it only while HEAD and the real index are unchanged."""
    gd = Path(os.fsdecode(git("rev-parse", "--absolute-git-dir")).strip())
    if repository_busy(gd):
        return
    with tempfile.TemporaryDirectory(dir=gd, prefix="dnsca-") as work:
        tmp = Path(work) / "index"
        env = dict(os.environ, GIT_INDEX_FILE=str(tmp), GIT_OPTIONAL_LOCKS="0")
        git("read-tree", head, env=env)
        files = sorted(changes - removed - {MANIFEST})
        if files:
            git("add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul", data=path_list(files), env=env)
        if removed:
            git("update-index", "--force-remove", "-z", "--stdin", data=path_list(sorted(removed)), env=env)
        old = git("show", head + ":" + MANIFEST)
        hashes = {n: h for h, n in (line.split("  ", 1) for line in old.decode().splitlines())}
        indexed = set(names(git("ls-files", "-z", env=env)))
        for p in (changes | committed) - {MANIFEST}:
            if p not in indexed:
                hashes.pop(p, None)
            else:
                blob = git("cat-file", "blob", ":" + p, env=env)
                if b"\0" not in blob[:8192] and TOKEN.search(blob):
                    raise ValueError("Credential-like content in " + p)
                hashes[p] = hashlib.sha256(blob).hexdigest()
        manifest = "".join(f"{hashes[n]}  {n}\n" for n in sorted(hashes)).encode()
        obj = git("hash-object", "-w", "--stdin", data=manifest).strip().decode()
        git("update-index", "--add", "--cacheinfo", "100644," + obj + "," + MANIFEST, env=env)
        tree = git("write-tree", env=env).decode().strip()
        lock = gd / "index.lock"
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return
        os.close(fd)
        try:
            current = git("rev-parse", "HEAD").decode().strip()
            staged = set(names(git("diff", "--cached", "--no-renames", "--name-only", "-z", head)))
            if (current != head or repository_busy(gd) or
                    git("symbolic-ref", "--short", "HEAD").strip() != b"main" or
                    staged.intersection(changes | {MANIFEST}) or
                    any(stamp(p) != initial for p, initial in stamps.items())):
                return
            verified_tip = head
            if tree != git("rev-parse", head + "^{tree}").decode().strip():
                commit = git("commit-tree", tree, "-p", head, "-m", "Sync server project changes").decode().strip()
                # Apply only the published paths to the real index. Other staged blobs stay staged.
                merged = Path(work) / "merged-index"
                shutil.copyfile(gd / "index", merged)
                git("reset", "-q", commit, "--pathspec-from-file=-", "--pathspec-file-nul",
                    data=path_list(sorted(changes | {MANIFEST})), env=dict(env, GIT_INDEX_FILE=str(merged)))
                git("update-ref", "-m", "DN-SCA-TUS server sync", "refs/heads/main", commit, head)
                os.replace(merged, gd / "index")
                verified_tip = commit
            if not Path(MANIFEST).exists() or Path(MANIFEST).read_bytes() != manifest:
                atomic(Path(MANIFEST), manifest)
            return verified_tip
        finally:
            lock.unlink(missing_ok=True)


def sync_code():
    head = git("rev-parse", "HEAD").decode().strip()
    status = names(git("--no-optional-locks", "status", "--porcelain=v1", "-z", "--no-renames", "-uall"))
    base, live = index()
    changes, removed, stamps = set(), set(), {}
    for row in status:
        p = row[3:]
        if row[0] not in " ?" or not eligible(p):
            continue
        s = stamp(p)
        if not stable(s) or (s and not Path(p).is_file()):
            continue
        if s and (s[0] > LIMIT or p in base or p in live["files"]):
            receipt = live["files"].get(p)
            if row[:2] != "??" and receipt and receipt["sha256"] == checksum(p):
                removed.add(p)
            else:
                continue
        changes.add(p)
        stamps[p] = s
    remote = git("rev-parse", "refs/remotes/origin/main").decode().strip()
    if not changes and head == remote:
        return
    ensure_private()
    committed = set(names(git("diff", "--no-renames", "--name-only", "-z", remote, head))) if head != remote else set()
    tip = check_source(changes, removed, head, stamps, committed) if changes or committed else head
    if tip is None:
        return
    if tip != remote:
        git("push", "--porcelain", "origin", tip + ":refs/heads/main")
        observed = git("ls-remote", "--exit-code", "origin", "refs/heads/main").split()[0].decode()
        if observed != tip:
            raise RuntimeError("Remote main changed during verification")
        print("Verified remote main", tip, flush=True)


def archive_paths(base, live):
    keep = set(base) | set(live["files"])
    source = names(git("ls-files", "-co", "--exclude-standard", "-z"))
    for p in source:
        if eligible(p) and Path(p).is_file() and Path(p).stat().st_size > LIMIT:
            keep.add(p)
    ignored = names(git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", *SCIENTIFIC))
    rules = Path(".gitignore").read_text().split("# archive-begin\n")[1].split("# archive-end\n")[0].splitlines()
    if ignored:
        result = subprocess.run(["git", "check-ignore", "--no-index", "-v", "-z", "--stdin"],
                                input=path_list(ignored), capture_output=True,
                                env=dict(os.environ, GIT_LITERAL_PATHSPECS="0"))
        if result.returncode not in (0, 1):
            raise RuntimeError("Cannot inspect ignored paths")
        fields = names(result.stdout)
        for src, _, pattern, p in zip(fields[::4], fields[1::4], fields[2::4], fields[3::4]):
            if src != ".gitignore" or pattern not in rules:
                continue
            if p.endswith("/") and Path(p).is_dir():
                for root, ds, fs in os.walk(p):
                    ds[:] = [d for d in ds if d not in {".git", "__pycache__"}]
                    keep.update(str(Path(root) / f) for f in fs)
            else:
                keep.add(p)
    return sorted(p for p in keep if eligible(p))


def github_parts(release_id):
    pages = json.loads(command(["gh", "api", "--paginate", "--slurp",
                  f"repos/{REPO}/releases/{release_id}/assets?per_page=100"]))
    return {a["name"]: a for page in pages for a in page}


def data_release(tag):
    result = subprocess.run(["gh", "api", f"repos/{REPO}/releases/tags/{tag}"], capture_output=True, timeout=60)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if b"404" not in result.stderr:
        raise RuntimeError("Cannot inspect GitHub data release")
    command(["gh", "release", "create", tag, "-R", REPO, "--target", "main", "--prerelease", "--latest=false",
             "--title", "Server data " + tag, "--notes", "Incremental project data. See data/server-updates.json on main."])
    return api("/releases/tags/" + tag)


def upload_bundle(files, metadata):
    ensure_private()
    key = hashlib.sha256(json.dumps(metadata, sort_keys=True).encode()).hexdigest()
    # A tag per batch makes interrupted uploads resumable across days and reboots.
    tag = "data-update-" + key[:24]
    rel = data_release(tag)
    seen = github_parts(rel["id"])
    with tempfile.TemporaryDirectory(dir=STATE) as work:
        command(["bash", "-o", "pipefail", "-c",
                 'tar --no-recursion --hard-dereference --format=gnu --owner=0 --group=0 --mtime=@0 --null -cf - -T - | '
                 'zstd -q -T2 -3 -c | split -b 256M -d -a 5 - "$1/data.tar.zst.part-"',
                 "dnsca-pack", work], data=path_list(files))
        parts = {}
        for part in sorted(Path(work).glob("data.tar.zst.part-*")):
            h = checksum(part)
            record = seen.get(part.name)
            if record and record["state"] == "starter":
                updated = datetime.fromisoformat(record["updated_at"].replace("Z", "+00:00"))
                if record["size"] and (datetime.now(timezone.utc) - updated).total_seconds() < 1200:
                    raise RuntimeError("Upload is still pending for " + part.name)
                command(["gh", "api", "-X", "DELETE", f"repos/{REPO}/releases/assets/{record['id']}"])
                record = None
            if not record:
                command(["gh", "release", "upload", tag, "-R", REPO, str(part)])
            elif record.get("digest") != "sha256:" + h:
                raise RuntimeError("Asset conflict: " + part.name)
            parts[part.name] = h
        verified = github_parts(rel["id"])
        if any(verified[n]["state"] != "uploaded" or verified[n]["digest"] != "sha256:" + h
               for n, h in parts.items()):
            raise RuntimeError("GitHub asset verification incomplete")
    return tag, parts


def sync_data():
    cachepath = STATE / "file-stamps.json"
    catalog_hash = checksum(BASE) + (checksum(LIVE) if LIVE.exists() else "")
    saved = json.loads(cachepath.read_bytes()) if cachepath.exists() else {}
    cache = saved.get("files", {}) if saved.get("catalog_hash") == catalog_hash else {}
    base, live = index()
    patches, changed_at, unchanged = {}, {}, {}
    for p in archive_paths(base, live):
        s = stamp(p)
        prev = live["files"].get(p, base.get(p))
        if cache.get(p) == s and (s is not None or prev is None):
            continue
        if not stable(s):
            continue
        if s is None:
            if prev is not None:
                patches[p] = None
            else:
                continue
        else:
            if not Path(p).is_file():
                continue
            h = checksum(p)
            if prev and h == prev["sha256"]:
                unchanged[p] = s
                continue
            check_text(p)
            patches[p] = {"bytes": s[0], "sha256": h}
        changed_at[p] = s
    cache.update(unchanged)
    if patches and all(stamp(p) == s for p, s in changed_at.items()):
        files = sorted(p for p, value in patches.items() if value is not None)
        if files:
            tag, parts = upload_bundle(files, {p: patches[p] for p in files})
            if any(stamp(p) != s for p, s in changed_at.items()):
                return
            live["archives"][tag] = parts
            for p in files:
                patches[p]["archive"] = tag
        live["files"].update(patches)
        write_json(LIVE, live)
        cache.update(changed_at)
        print("Indexed", len(patches), "data changes", flush=True)
    if unchanged or patches:
        write_json(cachepath, {"catalog_hash": checksum(BASE) + (checksum(LIVE) if LIVE.exists() else ""),
                               "files": cache})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("code", "data"))
    args = parser.parse_args()
    if git("rev-parse", "--abbrev-ref", "HEAD").strip() != b"main":
        return
    STATE.mkdir(parents=True, exist_ok=True)
    import fcntl
    with (STATE / (args.mode + ".lock")).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        (sync_code if args.mode == "code" else sync_data)()


if __name__ == "__main__":
    main()
