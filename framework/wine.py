"""Compact Wine runner for one bridge-owned prefix (macOS, stdlib only, Python 3.9+).

Rules enforced here:
  * the default prefix (~/.wine) and symlinked prefixes are refused;
  * an unknown prefix is never adopted: first init is only allowed in a missing
    or empty directory, later use only with a valid MARKER file;
  * no shell, a scrubbed environment, and the engine's own wine/wineserver only;
  * nothing here kills wine processes, installs anything or opens a GUI.
    (On timeout, subprocess.run stops only the direct child it started.)
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Mapping, Optional, Tuple

from framework.core import BridgeError, stamp

MARKER = ".bridge-owned"
MARKER_TEXT = "wswine bridge prefix v1\n"
_STRIP_PREFIXES = ("WINE", "D3D", "CX", "DYLD_", "MTL_HUD")
_LOCKED = frozenset({"WINEPREFIX", "WINESERVER", "WINELOADER", "WINEDLLPATH"})
_BAD_CHARS = frozenset('<>:"|?*\\')
_DEFAULT_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"


def _unsafe_name(part: str) -> bool:
    return bool(_BAD_CHARS.intersection(part)) or any(ord(c) < 32 or ord(c) == 127 for c in part)


class WinePrefix:
    def __init__(self, engine: Path, prefix: Path, logs: Path) -> None:
        self.engine = Path(engine)
        self.prefix = Path(prefix)
        self.logs = Path(logs)
        self.wine = self.engine / "bin" / "wine"
        self.wineserver = self.engine / "bin" / "wineserver"
        for exe in (self.wine, self.wineserver):
            if not (exe.is_file() and os.access(exe, os.X_OK)):
                raise BridgeError(f"missing executable in engine: {exe}")
        self._state()  # refuse unsafe prefixes immediately

    @property
    def drive(self) -> Path:
        return self.prefix / "drive_c"

    # ---- ownership ---------------------------------------------------------

    def _marker_valid(self) -> bool:
        marker = self.prefix / MARKER
        if marker.is_symlink() or not marker.is_file():
            return False
        want = MARKER_TEXT.encode("utf-8")
        try:
            with open(marker, "rb") as fh:
                return fh.read(len(want) + 1) == want
        except OSError:
            return False

    def _state(self) -> str:
        """Return 'new' (may be initialised) or 'owned'; raise for anything else."""
        prefix = self.prefix
        if not prefix.is_absolute():
            raise BridgeError(f"prefix must be an absolute path: {prefix}")
        if prefix.is_symlink():
            raise BridgeError(f"refusing symlinked prefix: {prefix}")
        if prefix.resolve() == (Path.home() / ".wine").resolve():
            raise BridgeError("refusing the default Wine prefix")
        if not prefix.exists():
            return "new"
        if not prefix.is_dir():
            raise BridgeError(f"prefix is not a directory: {prefix}")
        if self._marker_valid():
            return "owned"
        if any(prefix.iterdir()):
            raise BridgeError(f"refusing unknown prefix without a valid {MARKER}: {prefix}")
        return "new"

    def _require_owned(self) -> None:
        if self._state() != "owned":
            raise BridgeError(f"prefix not initialised by the bridge, call init() first: {self.prefix}")

    # ---- process plumbing --------------------------------------------------

    def _env(self, extra: Optional[Mapping[str, str]]) -> dict:
        extra = dict(extra or {})
        clash = sorted(k for k in extra if k.upper() in _LOCKED)
        if clash:
            raise BridgeError(f"environment keys are managed by the runner: {', '.join(clash)}")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(_STRIP_PREFIXES)}
        env["WINEDEBUG"] = "-all"
        # Sikarugir ships @rpath dependencies in its companion template.
        # Scope the library search path to this engine and these children.
        libs = self.engine.parent / "Frameworks"
        if (libs / "libinotify.0.dylib").is_file():
            gst = libs / "GStreamer.framework/Versions/1.0/lib"
            paths = os.pathsep.join(map(str, (libs, gst)))
            env["DYLD_LIBRARY_PATH"] = paths
            env["DYLD_FALLBACK_LIBRARY_PATH"] = paths + ":/usr/local/lib:/usr/lib"
            env["DYLD_FALLBACK_FRAMEWORK_PATH"] = str(libs) + ":/Library/Frameworks:/System/Library/Frameworks"
        env.update(extra)
        base_path = env.get("PATH") or _DEFAULT_PATH
        env["PATH"] = str(self.engine / "bin") + os.pathsep + base_path
        env["WINEPREFIX"] = str(self.prefix)
        return env

    @staticmethod
    def _argv(exe: Path, args: tuple) -> list:
        if not args:
            raise BridgeError("no arguments given")
        return [str(exe)] + [str(a) for a in args]

    def _capture(self, argv: list, timeout: float, env, cwd) -> subprocess.CompletedProcess:
        full_env = self._env(env)
        try:
            return subprocess.run(
                argv,
                env=full_env,
                cwd=None if cwd is None else str(cwd),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise BridgeError(f"timed out after {timeout}s: {' '.join(argv[1:])}") from exc
        except (OSError, ValueError) as exc:
            raise BridgeError(f"could not start {argv[0]}: {exc}") from exc

    # ---- public API --------------------------------------------------------

    def init(self, timeout: float = 180) -> None:
        """Deliberate first init (or re-update of an owned prefix): wineboot -u, then wait."""
        if self._state() == "new":
            try:
                self.prefix.mkdir(parents=True, exist_ok=True, mode=0o700)
                fd = os.open(
                    self.prefix / MARKER,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                )
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(MARKER_TEXT)
            except OSError as exc:
                raise BridgeError(f"could not create prefix {self.prefix}: {exc}") from exc
        self._require_owned()
        result = self.run("wineboot", "-u", timeout=timeout)
        if result.returncode != 0:
            raise BridgeError(f"wineboot -u failed with exit code {result.returncode}:\n{result.stdout}")
        self.wait(timeout)

    def run(self, *args, timeout: float = 60, env: Optional[Mapping[str, str]] = None,
            cwd=None) -> subprocess.CompletedProcess:
        """Run `wine <args>` and capture stdout+stderr (merged) as text."""
        self._require_owned()
        return self._capture(self._argv(self.wine, args), timeout, env, cwd)

    def spawn(self, *args, env: Optional[Mapping[str, str]] = None,
              cwd=None) -> Tuple[subprocess.Popen, Path]:
        """Start `wine <args>` in the background; output goes to a private (0600) log file."""
        self._require_owned()
        argv = self._argv(self.wine, args)
        full_env = self._env(env)
        if self.logs.is_symlink():
            raise BridgeError(f"refusing symlinked log directory: {self.logs}")
        tag = "".join(c if c.isalnum() or c in "-_" else "-" for c in str(stamp()))
        try:
            self.logs.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=f"wine-{tag}-", suffix=".log", dir=str(self.logs))
        except OSError as exc:
            raise BridgeError(f"could not create log file in {self.logs}: {exc}") from exc
        log = Path(name)
        try:
            with os.fdopen(fd, "wb") as out:  # parent's copy closes once the child has its own
                proc = subprocess.Popen(
                    argv,
                    env=full_env,
                    cwd=None if cwd is None else str(cwd),
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                )
        except (OSError, ValueError) as exc:
            log.unlink(missing_ok=True)
            raise BridgeError(f"could not start {argv[0]}: {exc}") from exc
        return proc, log

    def wait(self, timeout: float = 45) -> None:
        """`wineserver -w` for this prefix's dedicated server only."""
        self._require_owned()
        result = self._capture([str(self.wineserver), "-w"], timeout, None, None)
        if result.returncode != 0:
            raise BridgeError(f"wineserver -w failed with exit code {result.returncode}:\n{result.stdout}")

    def windows_path(self, path) -> str:
        """Map an existing regular file under drive_c to C:\\... ; refuse anything escaping drive_c."""
        self._require_owned()
        if self.drive.is_symlink() or not self.drive.is_dir():
            raise BridgeError(f"drive_c missing or symlinked: {self.drive}")
        candidate = Path(path)
        if not candidate.is_absolute():
            raise BridgeError(f"absolute path required: {path}")
        try:
            real = candidate.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise BridgeError(f"no such file: {path}") from exc
        try:
            rel = real.relative_to(self.drive.resolve())
        except ValueError:
            raise BridgeError(f"path is outside drive_c: {path}") from None
        if not real.is_file():
            raise BridgeError(f"not a regular file: {path}")
        if any(_unsafe_name(part) for part in rel.parts):
            raise BridgeError(f"path has characters unsafe for Windows: {path}")
        return "C:\\" + "\\".join(rel.parts)
