"""Safe ZIP inspection and extraction (stdlib only, ZIP64 capable)."""
from __future__ import annotations

import functools
import os
import shutil
import stat
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from typing import List

from framework.core import BridgeError

_CHUNK = 1 << 20


def _fold(part: str) -> str:
    """Case- and Unicode-normalization-insensitive key for one path component."""
    return unicodedata.normalize("NFD", unicodedata.normalize("NFD", part).casefold())


def _guard(fn):
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except BridgeError:
            raise
        except Exception as exc:  # zipfile, zlib, lzma, bz2 and OS errors alike
            raise BridgeError(f"{fn.__name__} failed: {exc}") from exc

    return run


def _scan(zf: zipfile.ZipFile) -> List[zipfile.ZipInfo]:
    infos = zf.infolist()
    seen, files = set(), set()
    for info in infos:
        name = info.orig_filename  # keeps any NUL that ZipInfo.filename truncates
        is_dir = name.endswith("/")
        parts = (name[:-1] if is_dir else name).split("/")
        if (
            "\\" in name
            or ":" in name
            or any(ord(c) < 32 or ord(c) == 127 for c in name)
            or any(p in ("", ".", "..") for p in parts)
        ):
            raise BridgeError(f"unsafe path in archive: {name!r}")
        if info.flag_bits & 0x1:
            raise BridgeError(f"encrypted entry: {name!r}")
        kind = stat.S_IFMT(info.external_attr >> 16) if info.create_system == 3 else 0
        if kind and kind != (stat.S_IFDIR if is_dir else stat.S_IFREG):
            raise BridgeError(f"symlink, special file or type mismatch: {name!r}")
        if is_dir and info.file_size:
            raise BridgeError(f"directory entry with data: {name!r}")
        key = tuple(_fold(p) for p in parts)
        if key in seen:
            raise BridgeError(f"duplicate path (case/Unicode-insensitive): {name!r}")
        seen.add(key)
        if not is_dir:
            files.add(key)
    for key in seen:
        if any(key[:i] in files for i in range(1, len(key))):
            raise BridgeError(f"file used as a directory: {'/'.join(key)!r}")
    return infos


def _write(zf: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path) -> None:
    if info.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    # Reading to EOF makes zipfile verify the CRC-32 (streamed, so >4 GiB is fine).
    with zf.open(info) as src, open(target, "xb") as dst:
        for chunk in iter(lambda: src.read(_CHUNK), b""):
            dst.write(chunk)
            size += len(chunk)
    if size != info.file_size:
        raise BridgeError(f"size mismatch for {info.orig_filename!r}")
    if info.create_system == 3 and (info.external_attr >> 16) & 0o111:
        os.chmod(target, 0o755)


@_guard
def inventory(path: Path) -> List[zipfile.ZipInfo]:
    with zipfile.ZipFile(path) as zf:
        return _scan(zf)


@_guard
def extract(source: Path, destination: Path) -> Path:
    destination = Path(destination)
    parent = destination.parent
    if os.path.lexists(destination):
        raise BridgeError(f"destination already exists: {destination}")
    if not parent.is_dir():
        raise BridgeError(f"destination parent is not a directory: {parent}")
    with zipfile.ZipFile(source) as zf:
        infos = _scan(zf)
        if not infos:
            raise BridgeError("archive is empty")
        need = sum(i.file_size for i in infos)
        free = shutil.disk_usage(parent).free
        if need > free:
            raise BridgeError(f"insufficient disk space: need {need} bytes, {free} free")
        stage = Path(tempfile.mkdtemp(prefix=".bridge-extract-", dir=parent))  # mode 700
        try:
            root = stage / "content"
            root.mkdir()
            for info in infos:
                _write(zf, info, root.joinpath(*info.orig_filename.rstrip("/").split("/")))
            if os.path.lexists(destination):
                raise BridgeError(f"destination appeared during extraction: {destination}")
            os.rename(root, destination)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    return destination
