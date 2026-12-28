"""Reusable helpers for orchestrating Windows applications under Wine on macOS."""
import datetime
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

PS = "/bin/ps"
LSOF = "/usr/sbin/lsof"


class BridgeError(RuntimeError):
    """An expected failure whose message is safe to show to the user."""


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def atomic_bytes(path: Path, data: bytes):
    """Replace just one regular file, avoiding a partially written result."""
    path = Path(path)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise BridgeError(f"Unexpected linked or special file: {path.name}")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _run(command):
    try:
        return subprocess.run(command, capture_output=True, text=True, errors="replace")
    except OSError as exc:
        raise BridgeError(f"Cannot run {command[0]}: {exc}") from exc


def mapped_files(pid):
    """Absolute file names open or mapped by pid; empty if it has already exited."""
    scan = _run([LSOF, "-nP", "-a", "-p", str(pid), "-Fn"])
    return [line[1:] for line in (scan.stdout or "").splitlines() if line.startswith("n/")]


def processes(prefix: Path, wanted: dict):
    """Group PIDs by role for processes whose files live inside prefix.

    wanted maps lower-case executable names to role names. Every role appears
    in the result, even when no process matches.
    """
    wanted = {name.lower(): role for name, role in wanted.items()}
    groups = {role: [] for role in wanted.values()}
    # lsof reports resolved paths, so accept both spellings of the prefix. The
    # trailing slash keeps a sibling such as "<prefix>-old" from matching.
    roots = tuple({os.path.abspath(prefix).rstrip("/") + "/",
                   os.path.realpath(prefix).rstrip("/") + "/"})
    table = _run([PS, "-ax", "-o", "pid=,comm="])
    if table.returncode != 0:
        raise BridgeError("Could not list processes.")
    for line in table.stdout.splitlines():
        fields = line.strip().split(None, 1)
        if len(fields) != 2 or not (fields[0].isascii() and fields[0].isdigit()):
            continue
        pid, name = fields
        role = wanted.get(re.split(r"[\\/]", name)[-1].lower())
        # A process that exits between ps and lsof simply has no files.
        if role and any(f.startswith(roots) for f in mapped_files(pid)):
            groups[role].append(int(pid))
    return groups


def _check_tree(top):
    """Allow only real directories and regular files below top."""
    def fail(exc):
        raise exc
    try:
        for here, dirs, files in os.walk(top, onerror=fail):
            for name in dirs + files:
                entry = os.path.join(here, name)
                mode = os.lstat(entry).st_mode
                if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                    raise BridgeError(f"Linked or special file in backup source: {entry}")
    except OSError as exc:
        raise BridgeError(f"Cannot inspect {top}: {exc}") from exc


def backup_trees(prefix: Path, paths, folder: Path):
    """Copy directory trees from inside prefix to a new folder, all or nothing.

    Returns folder, or None when paths is empty.
    """
    sources = [Path(p) for p in paths]
    if not sources:
        return None
    folder = Path(folder)
    root = Path(os.path.realpath(prefix))
    reals = []
    for source in sources:
        real = Path(os.path.realpath(source))
        if source.is_symlink() or not source.is_dir() or root not in real.parents:
            raise BridgeError(f"Not a contained, unlinked directory: {source}")
        if real.name in (r.name for r in reals):
            raise BridgeError(f"Two backup sources are named {real.name}")
        _check_tree(source)
        reals.append(real)
    target = Path(os.path.realpath(folder))
    if any(real == target or real in target.parents for real in reals):
        raise BridgeError("Backup folder must not be inside a source tree.")
    if os.path.lexists(folder):
        raise BridgeError(f"Backup folder already exists: {folder}")

    staging = None
    published = False
    try:
        folder.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        staging = Path(tempfile.mkdtemp(prefix=".partial-", dir=folder.parent))
        for source, real in zip(sources, reals):
            shutil.copytree(source, staging / real.name, symlinks=True)
            _check_tree(staging / real.name)
        staging.rename(folder)
        published = True
    except OSError as exc:
        raise BridgeError(f"Backup failed: {exc}") from exc
    finally:
        if staging is not None and not published:
            shutil.rmtree(staging, ignore_errors=True)
    return folder
