import fcntl
import os
import plistlib
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from framework import core
from framework.core import BridgeError
from framework.session import Session
from framework.sikarugir import Sikarugir

PROGRAM = "/Program Files/Game/game.exe"


def ps(text="", code=0):
    return SimpleNamespace(returncode=code, stdout=text)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        self.addCleanup(mock.patch.stopall)
        self.contents = self.home / "Apps/Test App.app/Contents"
        (self.contents / "MacOS").mkdir(parents=True)
        self.launcher = self.contents / "MacOS/launcher"
        self.launcher.write_text("#!/bin/sh\n")
        self.plist = self.contents / "Info.plist"
        self.plist.write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.test.app"}))
        self.exe = self.contents / "SharedSupport/prefix/drive_c" / PROGRAM.lstrip("/")
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"MZ")
        data = self.home / "data"
        self.recipe = SimpleNamespace(
            roles={"game.exe": "game"},
            runtime=lambda home: Sikarugir(self.contents, "com.example.test", data))
        self.session = Session(self.recipe, self.home)
        self.procs = mock.patch("framework.session.processes", return_value={"game": []}).start()
        self.ps = mock.patch.object(core, "_run", return_value=ps()).start()
        self.popen = mock.patch("framework.session.subprocess.Popen").start()

    def run_it(self, **kw):
        return self.session.run(PROGRAM, [], {}, **kw)

    def test_active_by_role_process(self):
        self.procs.return_value = {"game": [42]}
        self.assertTrue(self.session.active())

    def test_active_by_exact_launcher_only(self):
        self.ps.return_value = ps(f"7 {self.launcher}2\n8 {self.launcher}-x arg\n")
        self.assertFalse(self.session.active())
        self.ps.return_value = ps(f"9 {self.launcher} --flag\n")
        self.assertTrue(self.session.active())
        with self.assertRaises(BridgeError):
            self.session.idle()

    def test_ps_failure_fails_closed(self):
        self.ps.return_value = ps("", 1)
        with self.assertRaises(BridgeError):
            self.session.idle()

    def test_run_success(self):
        proc = self.run_it()
        self.assertIs(proc, self.popen.return_value)
        cmd = self.popen.call_args.args[0]
        kw = self.popen.call_args.kwargs
        self.assertEqual(cmd, [str(self.launcher)])
        self.assertFalse(kw.get("shell"))
        self.assertEqual(proc.log_path.parent, self.session.runtime.data / "logs")
        self.assertEqual(stat.S_IMODE(os.stat(proc.log_path).st_mode), 0o600)
        self.assertEqual(plistlib.loads(self.plist.read_bytes())["Program Name and Path"], PROGRAM)

    def test_env_is_minimal(self):
        fake = {"PATH": "/bin", "LANG": "C", "SECRET_TOKEN": "x", "AWS_ACCESS_KEY_ID": "y",
                "JAVA_TOOL_OPTIONS": "-Dinherited=1"}
        with mock.patch.dict(os.environ, fake, clear=True):
            self.run_it()
        env = self.popen.call_args.kwargs["env"]
        self.assertEqual(set(env), {"PATH", "LANG", "HOME"})
        self.assertEqual(env["HOME"], str(self.home))

    def test_extra_env_allowlist(self):
        self.run_it(extra_env={"JAVA_TOOL_OPTIONS": "-Duser.language=en"})
        self.assertEqual(self.popen.call_args.kwargs["env"]["JAVA_TOOL_OPTIONS"],
                         "-Duser.language=en")
        for bad in ({"LD_PRELOAD": "x"}, {"JAVA_TOOL_OPTIONS": "-javaagent:/x.jar"},
                    {"JAVA_TOOL_OPTIONS": "-Da;rm"}, {"JAVA_TOOL_OPTIONS": 5}):
            with self.assertRaises(BridgeError):
                self.run_it(extra_env=bad)

    def test_refuses_when_active_without_changes(self):
        before = self.plist.read_bytes()
        self.procs.return_value = {"game": [1]}
        with self.assertRaises(BridgeError):
            self.run_it()
        self.assertEqual(self.plist.read_bytes(), before)
        self.popen.assert_not_called()

    def test_refuses_symlink_in_program_path(self):
        other = self.home / "other"
        shutil.move(str(self.exe.parent), other)
        os.symlink(other, self.exe.parent)
        before = self.plist.read_bytes()
        with self.assertRaises(BridgeError):
            self.run_it()
        self.assertEqual(self.plist.read_bytes(), before)
        self.popen.assert_not_called()

    def test_stock_launcher_link_only(self):
        real = self.launcher.with_name("Sikarugir")
        self.launcher.rename(real)
        self.launcher.symlink_to("Sikarugir")
        self.run_it()
        self.launcher.unlink()
        self.launcher.symlink_to(real)
        with self.assertRaises(BridgeError):
            self.run_it()

    def test_refuses_symlinked_wrapper(self):
        real = self.home / "Real.app"
        os.rename(self.contents.parent, real)
        os.symlink(real, self.contents.parent)
        with self.assertRaises(BridgeError):
            self.run_it()

    def test_refuses_wrong_identifier_and_missing_program(self):
        self.plist.write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.other.app"}))
        with self.assertRaises(BridgeError):
            self.run_it()
        self.plist.write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.test.app"}))
        self.exe.unlink()
        with self.assertRaises(BridgeError):
            self.run_it()
        self.popen.assert_not_called()

    def test_rejects_bad_options_before_touching_anything(self):
        with self.assertRaises(BridgeError):
            self.session.run(PROGRAM, ["a b"], {})
        self.assertFalse((self.home / "data").exists())

    def test_lock_held_by_another_launch(self):
        (self.home / "data").mkdir()
        fd = os.open(self.home / "data/session.lock", os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        with self.assertRaises(BridgeError):
            self.run_it()
        self.popen.assert_not_called()

    def test_popen_failure_removes_log(self):
        self.popen.side_effect = OSError("boom")
        with self.assertRaises(BridgeError):
            self.run_it()
        self.assertEqual(list((self.home / "data/logs").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
