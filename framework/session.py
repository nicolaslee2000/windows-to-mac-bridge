"""A small generic launch session for one Sikarugir recipe."""
import fcntl
import os
import plistlib
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

from framework import core
from framework.core import BridgeError, PS, processes, stamp
from framework.sikarugir import Sikarugir

ENV_KEYS = ("PATH", "TMPDIR", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE",
            "__CF_USER_TEXT_ENCODING")
SAFE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
JAVA = re.compile(r"[-A-Za-z0-9_:/=., ]{1,256}")


class Session:
    def __init__(self, recipe, home):
        self.recipe = recipe
        self.home = Path(home)
        self.runtime = recipe.runtime(self.home)
        if self.runtime.contents.name != "Contents":
            raise BridgeError("Runtime must point at the wrapper's Contents folder.")
        self.wrapper = self.runtime.contents.parent

    def active(self):
        """True if a Wine role process or this wrapper's launcher is running."""
        if any(processes(self.runtime.prefix, self.recipe.roles).values()):
            return True
        table = core._run([PS, "-axo", "pid=,command="])
        if table.returncode != 0:
            raise BridgeError("Could not list processes.")
        names = {str(self.runtime.launcher), os.path.realpath(self.runtime.launcher)}
        for line in table.stdout.splitlines():
            fields = line.strip().split(None, 1)
            if len(fields) == 2 and any(fields[1] == n or fields[1].startswith(n + " ")
                                        for n in names):
                return True
        return False

    def idle(self):
        if self.active():
            raise BridgeError("The application is already running. Close it first.")

    def _check(self, program, args, options):
        Sikarugir._edits(program, args, options)
        rt = self.runtime
        parts = program.strip("/").split("/")
        if "." in parts:
            raise BridgeError("Unexpected path component in program.")
        chain = [self.wrapper, rt.contents, rt.contents / "SharedSupport", rt.prefix, rt.drive]
        chain += [rt.drive.joinpath(*parts[:i]) for i in range(1, len(parts) + 1)]
        if any(p.is_symlink() for p in chain + [rt.contents / "MacOS", rt.plist]):
            raise BridgeError("Symbolic links are not allowed in the launch path.")
        # The stock Sikarugir bundle ships launcher -> Sikarugir in MacOS.
        if rt.launcher.is_symlink() and (rt.launcher.readlink() != Path("Sikarugir")
                                        or rt.launcher.with_name("Sikarugir").is_symlink()):
            raise BridgeError("Unexpected launcher link.")
        if not (self.wrapper.is_dir() and rt.launcher.is_file() and rt.plist.is_file()
                and chain[-1].is_file()):
            raise BridgeError("Wrapper, launcher or program is missing.")
        try:
            ident = plistlib.loads(rt.plist.read_bytes()).get("CFBundleIdentifier")
        except Exception as exc:
            raise BridgeError(f"Unreadable Info.plist: {exc}") from exc
        if not isinstance(ident, str) or not ident.startswith(rt.identifier_prefix):
            raise BridgeError("Unexpected app bundle identifier.")

    def _env(self, extra):
        env = {k: os.environ[k] for k in ENV_KEYS if k in os.environ}
        env.setdefault("PATH", SAFE_PATH)
        env["HOME"] = str(self.home)
        extra = {} if extra is None else extra
        if not isinstance(extra, dict) or set(extra) - {"JAVA_TOOL_OPTIONS"}:
            raise BridgeError("Only JAVA_TOOL_OPTIONS may be added to the environment.")
        if extra:
            value = extra["JAVA_TOOL_OPTIONS"]
            if not isinstance(value, str) or not JAVA.fullmatch(value) or "agent" in value.lower():
                raise BridgeError("Unsafe JAVA_TOOL_OPTIONS value.")
            env.update(extra)
        return env

    @contextmanager
    def _lock(self):
        data = self.runtime.data
        if data.is_symlink():
            raise BridgeError("Data folder must not be a symbolic link.")
        fd = None
        try:
            data.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(data / "session.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise BridgeError("Another launch is in progress.") from exc
        except OSError as exc:
            if fd is not None:
                os.close(fd)
            raise BridgeError(f"Cannot lock session: {exc}") from exc
        try:
            yield
        finally:
            os.close(fd)  # closing releases the flock

    def _open_log(self):
        logs = self.runtime.data / "logs"
        if logs.is_symlink():
            raise BridgeError("Log folder must not be a symbolic link.")
        try:
            logs.mkdir(mode=0o700, exist_ok=True)
            path = logs / f"{stamp()}-{os.getpid()}.log"
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            return os.open(path, flags, 0o600), path
        except OSError as exc:
            raise BridgeError(f"Cannot create log file: {exc}") from exc

    def run(self, program, args, options, extra_env=None):
        """Configure the wrapper and start its launcher; returns Popen with .log_path."""
        env = self._env(extra_env)
        self._check(program, args, options)
        with self._lock():
            self.idle()
            self.runtime.configure(program, args, options)
            fd, path = self._open_log()
            try:
                proc = subprocess.Popen([str(self.runtime.launcher)], env=env, cwd=self.runtime.contents,
                                        stdin=subprocess.DEVNULL, stdout=fd,
                                        stderr=subprocess.STDOUT, close_fds=True,
                                        start_new_session=True)
            except OSError as exc:
                path.unlink(missing_ok=True)
                raise BridgeError(f"Could not start the launcher: {exc}") from exc
            finally:
                os.close(fd)
        proc.log_path = path
        return proc
