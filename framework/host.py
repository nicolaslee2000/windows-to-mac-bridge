"""Generic macOS app identity for a Wine wrapper's x86_64 loader (Python 3.9, stdlib)."""
import hashlib
import json
import os
import re
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

from framework.core import atomic_bytes, BridgeError, processes, stamp

SOURCE = Path(__file__).with_name("dispatch.c")
EXPECTED = "bd32aba21b64ef684fd47b54812c42aa647802312b24042e5ad79bbfcddafd9d"


class Host:
    def __init__(self, contents, data, name, identifier, executables):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 _-]{0,62}", name) or not re.fullmatch(r"[A-Za-z0-9.-]+", identifier):
            raise BridgeError("Use a safe application name and bundle ID.")
        exes = tuple(executables)
        if not exes or any(not e or e != e.lower() or "/" in e or "\\" in e for e in exes):
            raise BridgeError("Executables must be non-empty lower-case basenames.")
        self.prefix = Path(contents)  # wrapper Contents directory; matched by processes()
        self.loader = self.prefix / "SharedSupport/wine/lib/wine/x86_64-unix"
        self.wine = self.loader / "wine"
        self.base = self.loader / "wine-host-original"
        self.name, self.exes = name, exes
        self.root = Path(data) / "host"
        self.app = self.root / (name + ".app")
        self.exe = self.app / "Contents/MacOS/wine"
        self.state = self.root / (name + ".json")
        self.settings = {"name": name, "identifier": identifier, "executables": list(exes)}

    @staticmethod
    def _sha(path):
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        except OSError:
            return None

    def status(self):
        if any(p.is_symlink() for p in (self.wine, self.base, self.app)):
            return "modified"
        if not self.state.exists():
            clean = not (self.base.exists() or self.app.exists())
            return "stock" if clean and self._sha(self.wine) == EXPECTED else "modified"
        try:
            state = json.loads(self.state.read_text())
            dispatcher = self._sha(self.wine)
            link = self.exe.parent / "ntdll.so"
            intact = (dispatcher and dispatcher == state.get("dispatcher") and
                      self._sha(self.base) == EXPECTED and self._sha(self.exe) == EXPECTED and
                      link.is_symlink() and link.resolve() == (self.loader / "ntdll.so").resolve())
        except (OSError, ValueError, AttributeError):
            return "modified"
        if not intact:
            return "modified"
        current = (state.get("source"), state.get("settings")) == (self._sha(SOURCE), self.settings)
        return "installed" if current else "outdated"

    def _idle(self):
        wanted = dict.fromkeys(("explorer.exe", "wineserver", "launcher", *self.exes), "active")
        if processes(self.prefix, wanted)["active"]:
            raise BridgeError("The target wrapper is running. Close it yourself; nothing was terminated.")

    def install(self):
        self._idle()
        status = self.status()
        if status == "installed":
            return "Host already installed."
        if status != "stock":
            raise BridgeError("Unknown, modified or outdated loader or host files. Left unchanged.")
        if not (self.loader / "ntdll.so").is_file() or not SOURCE.is_file():
            raise BridgeError("Missing ntdll.so or dispatcher source.")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or os.path.lexists(self.state):
            raise BridgeError("Unexpected host directory contents.")
        tmp_loader = self.loader / "wine.host-tmp"
        if os.path.lexists(tmp_loader):
            raise BridgeError("Unknown file in the loader directory: " + str(tmp_loader))
        defs = ["-DHOST=" + json.dumps(str(self.exe), ensure_ascii=False),
                "-DBASE=" + json.dumps(str(self.base), ensure_ascii=False),
                "-DWIN_EXES=" + ",".join(json.dumps(e, ensure_ascii=False) for e in self.exes)]
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            dispatch = Path(temp) / "wine"
            subprocess.run(["xcrun", "clang", "-arch", "x86_64", "-O2", "-Wall", "-Wextra",
                            *defs, str(SOURCE), "-o", str(dispatch)], check=True)
            macos = Path(temp) / self.app.name / "Contents/MacOS"
            macos.mkdir(parents=True)
            plist = {"CFBundleInfoDictionaryVersion": "6.0", "CFBundleExecutable": "wine",
                     "CFBundleIdentifier": self.settings["identifier"], "CFBundlePackageType": "APPL",
                     "CFBundleName": self.name, "CFBundleDisplayName": self.name,
                     "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1"}
            atomic_bytes(macos.parent / "Info.plist", plistlib.dumps(plist))
            shutil.copyfile(self.wine, macos / "wine")
            (macos / "wine").chmod(0o755)
            (macos / "ntdll.so").symlink_to(self.loader / "ntdll.so")
            if self._sha(macos / "wine") != EXPECTED or self._sha(self.wine) != EXPECTED:
                raise BridgeError("Loader changed during setup. Aborted.")
            os.rename(macos.parent.parent, self.app)  # fails if something appeared meanwhile
            info = {"original": EXPECTED, "dispatcher": self._sha(dispatch),
                    "source": self._sha(SOURCE), "settings": self.settings}
            try:
                atomic_bytes(self.state, json.dumps(info, indent=1).encode())
                shutil.copyfile(dispatch, tmp_loader)
                tmp_loader.chmod(0o755)
                os.link(self.wine, self.base)  # keeps the original inode and signature
                os.replace(tmp_loader, self.wine)
            except BaseException:
                if self._sha(self.wine) == EXPECTED:  # swap never happened: undo our own files
                    for p in (tmp_loader, self.base, self.state):
                        p.unlink(missing_ok=True)
                    if self.app.is_dir():
                        os.rename(self.app, Path(temp) / self.app.name)
                raise
        if self.status() != "installed":
            raise BridgeError("Host verification failed.")
        return "Host installed."

    def remove(self):
        self._idle()
        status = self.status()
        if status == "stock":
            return "Original loader already in place."
        if status == "modified":
            raise BridgeError("Installation changed or unknown. Both files left intact.")
        archive = self.root / "removed" / (self.name + "-" + stamp() + ".saved")
        if archive.exists() or archive.with_suffix(".json").exists():
            raise BridgeError("Archive target exists. Nothing changed.")
        archive.parent.mkdir(mode=0o700, exist_ok=True)
        os.replace(self.base, self.wine)  # original inode returns to its place
        os.rename(self.app, archive)
        os.replace(self.state, archive.with_suffix(".json"))
        return "Original loader restored; host archived."
