"""Provision a fresh, isolated Sikarugir wrapper from pinned upstream archives."""
import ctypes
import hashlib
import os
from pathlib import Path
import plistlib
import secrets
import shutil
import subprocess
import tarfile
import tempfile

from framework.core import BridgeError, atomic_bytes
from framework.host import EXPECTED

TEMPLATE = "Template-1.0.31.tar.xz"
ENGINE = "WS12WineSikarugir11.0_2.tar.xz"
BASE = "https://github.com/Sikarugir-App/{}/releases/download/v1.0/"
SOURCES = {
    TEMPLATE: (BASE.format("Template") + TEMPLATE,
               "39f8d3ee1bfbb6f106cddef7a6106159b49d4ac5427e7f138f1284e7091a81f5"),
    ENGINE: (BASE.format("Engines") + ENGINE,
             "647492514ed09f5e925f4a1c735ea2349586a3302ccf22ccda6ee86ff9f7d486"),
}
LITE = "Template-1.0.31-office.tar"
OFFICE_HASH = "d0daf9c6550cb5e6e24a04eeed9fc675877b46525f68d4e1c7a471a6a9483272"
SKIP = ("d3dmetal", "apple_gptk")
ROOT = "Template-1.0.31.app"


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require_hash(path, expected):
    if path.is_symlink() or not path.is_file() or digest(path) != expected:
        raise BridgeError(f"Incorrect or missing {path.name}. Check the approved version and SHA-256.")


def fetch(name, folder):
    """Fetch only one known upstream asset. Use a private, fresh download directory."""
    url, expected = SOURCES[name]
    path = folder / name
    if not os.path.lexists(path):
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            part = Path(temp) / name
            subprocess.run(["/usr/bin/curl", "-q", "--fail", "--location", "--silent",
                            "--show-error", "--proto", "=https", "--proto-redir", "=https",
                            "--retry", "2", "--connect-timeout", "20", "--max-time", "900",
                            "--output", str(part), url], check=True)
            require_hash(part, expected)
            os.link(part, path)
    require_hash(path, expected)
    return path


def office_template(source, target):
    """Make a stable internal archive without the unused game porting toolkit."""
    require_hash(source, SOURCES[TEMPLATE][1])
    with target.open("xb") as out, tarfile.open(source, "r|xz") as src, \
            tarfile.open(fileobj=out, mode="w|", format=tarfile.GNU_FORMAT) as dst:
        for file in src:
            if any(part.lower() in SKIP for part in Path(file.name).parts):
                continue
            file.mtime = file.uid = file.gid = 0
            file.uname = file.gname = ""
            file.mode &= 0o755
            dst.addfile(file, src.extractfile(file) if file.isfile() else None)


def _unpack(archive, directory):
    subprocess.run(["/usr/bin/tar", "-xf", str(archive), "-C", str(directory),
                    *["--exclude=*/renderer/" + name for name in SKIP]], check=True)


def publish(source, target):
    """Atomically publish a sibling directory without replacing or nesting into a raced destination."""
    rename = ctypes.CDLL(None, use_errno=True).renamex_np
    rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(os.fsencode(source), os.fsencode(target), 4):  # RENAME_EXCL on Darwin
        error = ctypes.get_errno()
        raise BridgeError(f"Could not publish {target.name} safely: {os.strerror(error)}")


def provision(session, cache, *, offline=False):
    """Build and boot in a disposable sibling. Publish only after a real prefix exists."""
    folder = session.wrapper.parent
    if folder.is_symlink() or folder.parent.is_symlink() or os.path.lexists(session.wrapper):
        raise BridgeError("Choose a fresh wrapper under your own Applications folder.")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".bridge-", dir=folder) as scratch:
        temp = Path(scratch)
        for name in (LITE if offline else TEMPLATE, ENGINE):
            src = cache / name
            if src.is_symlink() or not src.is_file():
                raise BridgeError(f"Missing regular file {name}.")
            path = temp / name
            shutil.copyfile(src, path)
            require_hash(path, OFFICE_HASH if name == LITE else SOURCES[name][1])
            _unpack(path, temp)
        app = temp / session.wrapper.name
        (temp / ROOT).rename(app)
        contents = app / "Contents"
        support = contents / "SharedSupport"
        (temp / "wswine.bundle").rename(support / "wine")
        if any(os.path.lexists(support / "renderer" / item) for item in SKIP):
            raise BridgeError("Unexpected renderer in the application template.")
        require_hash(support / "wine/lib/wine/x86_64-unix/wine", EXPECTED)
        plist = contents / "Info.plist"
        config = plistlib.loads(plist.read_bytes())
        config.update({"CFBundleName": app.stem,
                       "CFBundleIdentifier": session.recipe.identifier_prefix + str(secrets.randbelow(10**9)),
                       "Program Name and Path": session.recipe.program,
                       "Program Flags": "", "Symlinks In User Folder": False,
                       "D3DMETAL": False, "DXVK": False, "Debug Mode": False})
        atomic_bytes(plist, plistlib.dumps(config))
        result = subprocess.run([str(contents / "MacOS/launcher"), "WSS-wineprefixcreate"],
                                cwd=contents, env=session._env(None), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
        prefix = support / "prefix"
        required = ("user.reg", "system.reg", "drive_c/windows/system32/cmd.exe",
                    "drive_c/windows/system32/reg.exe")
        if result.returncode or not all((prefix / p).is_file() for p in required):
            raise BridgeError("Wine could not initialize its Windows system files. Check Rosetta and the runtime.")
        app.chmod(0o700)
        publish(app, session.wrapper)
    session._check(session.recipe.program, [], {})
