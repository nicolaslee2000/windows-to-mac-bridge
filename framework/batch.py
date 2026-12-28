"""Run trusted project CMD lines in an existing Sikarugir cmd.exe wrapper."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

from framework.core import BridgeError, stamp

CMD = "/windows/system32/cmd.exe"
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
LINE = re.compile(r"[\x20-\x7e\t]*")  # printable ANSI ASCII only, no line breaks
STATUS = re.compile(rb"\s*(-?[0-9]{1,10})\s*")
RUN_CMD = ("@echo off", "setlocal DisableDelayedExpansion", 'cd /d "%~dp0"',
           'set "BRIDGE_RUN=%~dp0"',
           'call "%~dp0body.cmd" >"%~dp0output.txt" 2>&1 <"%~dp0input.txt"',
           '>"%~dp0status.txt" echo %ERRORLEVEL%')


@dataclass(frozen=True)
class BatchResult:
    path: Path
    exit_code: int
    log_path: Path

    def ok(self) -> bool:
        return self.exit_code == 0

    def tail(self, limit=1024) -> str:
        """Last limit bytes of the batch output, or '' if there is none."""
        out = self.path / "output.txt"
        if limit <= 0 or out.is_symlink() or not out.is_file():
            return ""
        with out.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            handle.seek(max(0, handle.tell() - limit))
            return handle.read(limit).decode("cp1252", "replace")


def _crlf(lines):
    return "".join(line + "\r\n" for line in lines).encode("ascii")


def _write(path, data):
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except OSError as exc:
        raise BridgeError(f"Cannot write {Path(path).name}: {exc}") from exc


def _make_dir(session, name):
    path = session.runtime.drive
    for part in ("Bridge", "runs"):
        path = path / part
        if path.is_symlink():
            raise BridgeError("Symbolic links are not allowed in the run path.")
        try:
            path.mkdir(mode=0o700, exist_ok=True)
        except OSError as exc:
            raise BridgeError(f"Cannot create {part} folder: {exc}") from exc
        if not path.is_dir():
            raise BridgeError(f"Not a folder: {part}")
    run = path / name
    try:
        os.mkdir(run, 0o700)  # never reuses an existing directory
    except OSError as exc:
        raise BridgeError(f"Cannot create run folder: {exc}") from exc
    return run


def run_batch(session, label, commands, options, *, inputs=None, env=None, files=None):
    """Run trusted CMD lines synchronously; the status file is the primary result."""
    program = session.recipe.program
    if program != CMD:
        raise BridgeError("Batch runs need the cmd.exe recipe.")
    if not isinstance(label, str) or not LABEL.fullmatch(label):
        raise BridgeError("Unsafe batch label.")
    if isinstance(commands, (str, bytes)):
        raise BridgeError("Commands must be a list of lines.")
    lines = list(commands)
    if not lines or not all(isinstance(c, str) and LINE.fullmatch(c) for c in lines):
        raise BridgeError("Commands must be single lines of printable ASCII.")
    if inputs is not None and not isinstance(inputs, (bytes, bytearray)):
        raise BridgeError("Inputs must be bytes or None.")
    files = {} if files is None else files
    if not isinstance(files, dict) or any(
            not isinstance(k, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,40}\.(?:py|c|json)", k)
            or not isinstance(v, bytes) for k, v in files.items()):
        raise BridgeError("Expected project source files with simple basenames.")
    name = f"{label}-{stamp()}"
    args = ["/d", "/c", f"C:/Bridge/runs/{name}/run.cmd"]
    session._check(program, args, options)  # verifies the wrapper before any write
    session.idle()
    run = _make_dir(session, name)
    proc = None
    try:
        for name, blob in files.items():
            _write(run / name, blob)
        _write(run / "body.cmd", _crlf(["@echo off"] + lines))
        _write(run / "run.cmd", _crlf(RUN_CMD))
        _write(run / "input.txt", bytes(inputs or b""))
        proc = session.run(program, args, options, extra_env=env)
        launcher = proc.wait()
    finally:
        # Keep the input only if an interrupt left the process still running.
        if proc is None or proc.poll() is not None:
            (run / "input.txt").unlink(missing_ok=True)
    if launcher != 0:
        raise BridgeError(f"Launcher exited with status {launcher}.")
    status = run / "status.txt"
    if status.is_symlink() or not status.is_file():
        raise BridgeError("The batch did not write a status code.")
    with status.open("rb") as handle:
        found = STATUS.fullmatch(handle.read(65))
    if status.stat().st_size > 64 or not found:
        raise BridgeError("The batch status code is not a number.")
    return BatchResult(run, int(found.group(1)), proc.log_path)
