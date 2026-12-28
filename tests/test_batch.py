import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from framework import batch
from framework.batch import BatchResult, run_batch
from framework.core import BridgeError


class Proc:
    def __init__(self, rc=0, polled=0, exc=None, log=Path("launch.log")):
        self.rc, self.polled, self.exc, self.log_path = rc, polled, exc, log

    def wait(self):
        if self.exc:
            raise self.exc
        return self.rc

    def poll(self):
        return self.polled


class FakeSession:
    def __init__(self, drive, program=batch.CMD, status=b"0\r\n", proc=None,
                 check_exc=None, idle_exc=None, run_exc=None):
        self.recipe = SimpleNamespace(program=program)
        self.runtime = SimpleNamespace(drive=drive)
        self.status, self.proc = status, proc or Proc()
        self.check_exc, self.idle_exc, self.run_exc = check_exc, idle_exc, run_exc
        self.calls, self.seen = [], {}

    def _check(self, program, args, options):
        self.calls.append("check")
        if self.check_exc:
            raise self.check_exc

    def idle(self):
        self.calls.append("idle")
        if self.idle_exc:
            raise self.idle_exc

    def run(self, program, args, options, extra_env=None):
        self.calls.append("run")
        if self.run_exc:
            raise self.run_exc
        self.seen = dict(program=program, args=args, options=options, env=extra_env)
        run = self.runtime.drive / Path(args[2][3:]).parent
        self.seen["run_cmd"] = (run / "run.cmd").read_bytes()
        self.seen["body"] = (run / "body.cmd").read_bytes()
        self.seen["input"] = (run / "input.txt").read_bytes()
        (run / "output.txt").write_bytes(b"hello\r\nworld\r\n")
        if self.status is not None:
            (run / "status.txt").write_bytes(self.status)
        return self.proc


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.drive = Path(tmp.name) / "drive_c"
        self.drive.mkdir()

    def go(self, session, label="job", commands=("echo hi",), **kw):
        return run_batch(session, label, list(commands), {"o": 1}, **kw)

    def test_success_files_and_order(self):
        s = FakeSession(self.drive)
        result = self.go(s, commands=["echo hi", "dir"], env={"JAVA_TOOL_OPTIONS": "-Xmx1g"})
        self.assertEqual(s.calls, ["check", "idle", "run"])
        self.assertEqual(s.seen["program"], batch.CMD)
        self.assertEqual(s.seen["args"][:2], ["/d", "/c"])
        self.assertRegex(s.seen["args"][2], r"^C:/Bridge/runs/job-[\d-]+/run\.cmd$")
        self.assertEqual(s.seen["env"], {"JAVA_TOOL_OPTIONS": "-Xmx1g"})
        self.assertEqual(s.seen["body"], b"@echo off\r\necho hi\r\ndir\r\n")
        run = s.seen["run_cmd"].decode("ascii")
        self.assertTrue(run.startswith("@echo off\r\nsetlocal DisableDelayedExpansion\r\n"))
        self.assertIn('cd /d "%~dp0"\r\nset "BRIDGE_RUN=%~dp0"\r\n', run)
        self.assertIn('call "%~dp0body.cmd" >"%~dp0output.txt" 2>&1 <"%~dp0input.txt"\r\n', run)
        self.assertTrue(run.endswith('>"%~dp0status.txt" echo %ERRORLEVEL%\r\n'))
        self.assertNotIn("\n", run.replace("\r\n", ""))
        self.assertEqual(s.seen["input"], b"")
        self.assertTrue(result.ok())
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.log_path, Path("launch.log"))
        self.assertEqual(result.path.parent, self.drive / "Bridge" / "runs")
        self.assertFalse((result.path / "input.txt").exists())
        self.assertTrue((result.path / "output.txt").exists())  # output is not cleaned up
        self.assertEqual(result.path.stat().st_mode & 0o777, 0o700)

    def test_inputs_written_then_removed(self):
        s = FakeSession(self.drive)
        result = self.go(s, inputs=b"yes\r\n")
        self.assertEqual(s.seen["input"], b"yes\r\n")
        self.assertFalse((result.path / "input.txt").exists())

    def test_windows_exit_code_is_primary(self):
        for raw, code in ((b"3\r\n", 3), (b"-1073741819\r\n", -1073741819)):
            result = self.go(FakeSession(self.drive, status=raw))
            self.assertEqual(result.exit_code, code)
            self.assertFalse(result.ok())

    def test_missing_or_bad_status(self):
        for raw in (None, b"abc", b"", b"1 2", b"9" * 80):
            with self.subTest(raw=raw), self.assertRaises(BridgeError):
                self.go(FakeSession(self.drive, status=raw))

    def test_launcher_failure_removes_input(self):
        s = FakeSession(self.drive, proc=Proc(rc=2))
        with self.assertRaises(BridgeError):
            self.go(s, inputs=b"x")
        (run,) = (self.drive / "Bridge" / "runs").iterdir()
        self.assertFalse((run / "input.txt").exists())

    def test_run_failure_removes_input(self):
        s = FakeSession(self.drive, run_exc=BridgeError("no"))
        with self.assertRaises(BridgeError):
            self.go(s, inputs=b"x")
        (run,) = (self.drive / "Bridge" / "runs").iterdir()
        self.assertFalse((run / "input.txt").exists())

    def test_interrupt_while_active_keeps_input(self):
        s = FakeSession(self.drive, proc=Proc(polled=None, exc=KeyboardInterrupt()))
        with self.assertRaises(KeyboardInterrupt):
            self.go(s, inputs=b"x")
        (run,) = (self.drive / "Bridge" / "runs").iterdir()
        self.assertTrue((run / "input.txt").exists())

    def test_interrupt_after_exit_removes_input(self):
        s = FakeSession(self.drive, proc=Proc(polled=0, exc=KeyboardInterrupt()))
        with self.assertRaises(KeyboardInterrupt):
            self.go(s, inputs=b"x")
        (run,) = (self.drive / "Bridge" / "runs").iterdir()
        self.assertFalse((run / "input.txt").exists())

    def test_check_failure_writes_nothing(self):
        s = FakeSession(self.drive, check_exc=BridgeError("bad wrapper"))
        with self.assertRaises(BridgeError):
            self.go(s)
        self.assertEqual(s.calls, ["check"])
        self.assertEqual(list(self.drive.iterdir()), [])

    def test_active_session_raises_before_writing(self):
        s = FakeSession(self.drive, idle_exc=BridgeError("running"))
        with self.assertRaises(BridgeError):
            self.go(s)
        self.assertEqual(s.calls, ["check", "idle"])
        self.assertEqual(list(self.drive.iterdir()), [])

    def test_wrong_program(self):
        s = FakeSession(self.drive, program="/windows/notepad.exe")
        with self.assertRaises(BridgeError):
            self.go(s)
        self.assertEqual(s.calls, [])

    def test_bad_label(self):
        for label in ("", "../x", "a/b", "a b", "-x", ".", "x" * 40, "a\n", None):
            with self.subTest(label=label), self.assertRaises(BridgeError):
                self.go(FakeSession(self.drive), label=label)

    def test_bad_commands(self):
        bad = ["echo hi\r\ndel x", "echo \u00e9", "echo\x00", "echo\x1b", [], ["ok", 5]]
        for commands in bad:
            with self.subTest(commands=commands), self.assertRaises(BridgeError):
                self.go(FakeSession(self.drive), commands=commands)
        with self.assertRaises(BridgeError):
            run_batch(FakeSession(self.drive), "job", "echo hi", {})

    def test_bad_inputs(self):
        with self.assertRaises(BridgeError):
            self.go(FakeSession(self.drive), inputs="text")

    def test_scoped_payloads_preserve_bytes(self):
        files = {"run_trial.py": b"print(1)\n", "probe.c": b"/* test */", "config.json": b"{}"}
        result = self.go(FakeSession(self.drive), files=files)
        for name, body in files.items():
            path = result.path / name
            self.assertEqual(path.read_bytes(), body)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_payload_validation_precedes_session(self):
        for bad in ({"../here.py": b""}, {"a/other.py": b""}, {"run.cmd": b""}, {"input.txt": b""},
                    {"Upper.py": b""}, {"a.py": "string"}, {1: b""}, ["x.py"]):
            s = FakeSession(self.drive)
            with self.subTest(bad=bad), self.assertRaises(BridgeError):
                self.go(s, files=bad)
            self.assertEqual(s.calls, [])
        self.assertEqual(list(self.drive.iterdir()), [])

    def test_symlinked_component_refused(self):
        other = self.drive.parent / "elsewhere"
        other.mkdir()
        (self.drive / "Bridge").symlink_to(other)
        with self.assertRaises(BridgeError):
            self.go(FakeSession(self.drive))
        self.assertEqual(list(other.iterdir()), [])

    def test_symlinked_runs_refused(self):
        other = self.drive.parent / "elsewhere"
        other.mkdir()
        (self.drive / "Bridge").mkdir()
        (self.drive / "Bridge" / "runs").symlink_to(other)
        with self.assertRaises(BridgeError):
            self.go(FakeSession(self.drive))
        self.assertEqual(list(other.iterdir()), [])

    def test_run_directory_is_never_reused(self):
        with mock.patch("framework.batch.stamp", return_value="same"):
            self.go(FakeSession(self.drive))
            with self.assertRaises(BridgeError):
                self.go(FakeSession(self.drive))

    def test_tail(self):
        result = self.go(FakeSession(self.drive))
        self.assertEqual(result.tail(), "hello\r\nworld\r\n")
        self.assertEqual(result.tail(limit=5), "orld\r\n"[-5:])
        self.assertEqual(result.tail(limit=0), "")
        self.assertEqual(BatchResult(self.drive / "none", 0, Path("x")).tail(), "")


if __name__ == "__main__":
    unittest.main()
