import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from framework.core import BridgeError
from framework.wine import MARKER, MARKER_TEXT, WinePrefix

OK = subprocess.CompletedProcess([], 0, stdout="", stderr=None)
RUN = "framework.wine.subprocess.run"
POPEN = "framework.wine.subprocess.Popen"


class WineTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        patcher = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.engine = self.tmp / "wswine.bundle"
        (self.engine / "bin").mkdir(parents=True)
        for name in ("wine", "wineserver"):
            exe = self.engine / "bin" / name
            exe.write_text("#!/bin/sh\n")
            exe.chmod(0o755)
        self.prefix = self.tmp / "prefixes" / "game"
        self.logs = self.tmp / "logs"

    def make(self, prefix=None):
        return WinePrefix(self.engine, prefix or self.prefix, self.logs)

    def make_owned(self):
        self.prefix.mkdir(parents=True)
        (self.prefix / MARKER).write_text(MARKER_TEXT)
        return self.make()


class RefusalTests(WineTestCase):
    def test_missing_engine_binary(self):
        (self.engine / "bin" / "wineserver").unlink()
        with self.assertRaises(BridgeError):
            self.make()

    def test_default_prefix_refused_even_with_marker(self):
        default = self.home / ".wine"
        with self.assertRaises(BridgeError):
            self.make(default)
        default.mkdir()
        (default / MARKER).write_text(MARKER_TEXT)
        with self.assertRaises(BridgeError):
            self.make(default)

    def test_symlinked_prefix_refused(self):
        self.make_owned()
        link = self.tmp / "link"
        link.symlink_to(self.prefix)
        with self.assertRaises(BridgeError):
            self.make(link)

    def test_relative_prefix_refused(self):
        with self.assertRaises(BridgeError):
            self.make(Path("relative/prefix"))

    def test_unknown_prefix_never_adopted(self):
        self.prefix.mkdir(parents=True)
        (self.prefix / "system.reg").write_text("foreign")
        with self.assertRaises(BridgeError):
            self.make()
        self.assertEqual([p.name for p in self.prefix.iterdir()], ["system.reg"])

    def test_invalid_marker_refused(self):
        self.prefix.mkdir(parents=True)
        (self.prefix / MARKER).write_text("something else\n")
        with self.assertRaises(BridgeError):
            self.make()

    def test_symlinked_marker_refused(self):
        self.prefix.mkdir(parents=True)
        real = self.tmp / "real-marker"
        real.write_text(MARKER_TEXT)
        (self.prefix / MARKER).symlink_to(real)
        with self.assertRaises(BridgeError):
            self.make()

    def test_prefix_that_is_a_file_refused(self):
        self.prefix.parent.mkdir(parents=True)
        self.prefix.write_text("not a dir")
        with self.assertRaises(BridgeError):
            self.make()

    def test_uninitialised_prefix_cannot_run_spawn_wait(self):
        wp = self.make()
        with mock.patch(RUN) as run, mock.patch(POPEN) as popen:
            with self.assertRaises(BridgeError):
                wp.run("cmd")
            with self.assertRaises(BridgeError):
                wp.spawn("cmd")
            with self.assertRaises(BridgeError):
                wp.wait()
        run.assert_not_called()
        popen.assert_not_called()
        self.assertFalse(self.prefix.exists())


class InitTests(WineTestCase):
    def check_init(self):
        wp = self.make()
        with mock.patch(RUN, return_value=OK) as run:
            wp.init()
        self.assertEqual((self.prefix / MARKER).read_text(), MARKER_TEXT)
        argvs = [c.args[0] for c in run.call_args_list]
        self.assertEqual(argvs, [[str(wp.wine), "wineboot", "-u"], [str(wp.wineserver), "-w"]])

    def test_first_init_in_missing_dir(self):
        self.check_init()

    def test_first_init_in_empty_dir(self):
        self.prefix.mkdir(parents=True)
        self.check_init()

    def test_init_on_unknown_prefix_refused_and_untouched(self):
        wp = self.make()
        (self.prefix.parent).mkdir(parents=True)
        self.prefix.mkdir()
        (self.prefix / "game.exe").write_text("x")
        with mock.patch(RUN) as run:
            with self.assertRaises(BridgeError):
                wp.init()
        run.assert_not_called()
        self.assertEqual([p.name for p in self.prefix.iterdir()], ["game.exe"])

    def test_wineboot_failure_raises_and_skips_wait(self):
        wp = self.make()
        bad = subprocess.CompletedProcess([], 1, stdout="boom", stderr=None)
        with mock.patch(RUN, return_value=bad) as run:
            with self.assertRaises(BridgeError):
                wp.init()
        self.assertEqual(run.call_count, 1)

    def test_reinit_of_owned_prefix_allowed(self):
        wp = self.make_owned()
        with mock.patch(RUN, return_value=OK) as run:
            wp.init()
        self.assertEqual(run.call_count, 2)


class RunTests(WineTestCase):
    def test_run_environment_and_arguments(self):
        wp = self.make_owned()
        parent = {
            "WINEPREFIX": "/elsewhere", "WINEDLLOVERRIDES": "x", "D3DM_FOO": "1",
            "CX_ROOT": "/cx", "KEEP_ME": "yes", "PATH": "/usr/bin",
        }
        with mock.patch.dict(os.environ, parent), mock.patch(RUN, return_value=OK) as run:
            result = wp.run("cmd", Path("/c"), "echo hi", env={"MY_VAR": "1"}, cwd=self.tmp)
        self.assertIs(result, OK)
        (argv,), kw = run.call_args
        self.assertEqual(argv, [str(wp.wine), "cmd", "/c", "echo hi"])
        self.assertFalse(kw.get("shell"))
        self.assertEqual(kw["timeout"], 60)
        self.assertEqual(kw["stderr"], subprocess.STDOUT)
        self.assertEqual(kw["stdout"], subprocess.PIPE)
        self.assertTrue(kw["text"])
        self.assertEqual(kw["cwd"], str(self.tmp))
        env = kw["env"]
        self.assertEqual(env["WINEPREFIX"], str(self.prefix))
        self.assertEqual(env["WINEDEBUG"], "-all")
        self.assertEqual(env["PATH"], str(self.engine / "bin") + os.pathsep + "/usr/bin")
        self.assertEqual(env["KEEP_ME"], "yes")
        self.assertEqual(env["MY_VAR"], "1")
        for gone in ("WINEDLLOVERRIDES", "D3DM_FOO", "CX_ROOT"):
            self.assertNotIn(gone, env)

    def test_managed_env_keys_refused(self):
        wp = self.make_owned()
        with mock.patch(RUN) as run:
            for key in ("WINEPREFIX", "WINESERVER", "WINEDLLPATH", "WINELOADER"):
                with self.assertRaises(BridgeError):
                    wp.run("cmd", env={key: "/x"})
            with self.assertRaises(BridgeError):
                wp.run("cmd", env={"wineprefix": "/x"})
        run.assert_not_called()

    def test_empty_args_refused(self):
        wp = self.make_owned()
        with mock.patch(RUN) as run:
            with self.assertRaises(BridgeError):
                wp.run()
        run.assert_not_called()

    def test_run_timeout_and_start_failure(self):
        wp = self.make_owned()
        with mock.patch(RUN, side_effect=subprocess.TimeoutExpired("wine", 1)):
            with self.assertRaises(BridgeError):
                wp.run("cmd", timeout=1)
        with mock.patch(RUN, side_effect=OSError("nope")):
            with self.assertRaises(BridgeError):
                wp.run("cmd")

    def test_wait_uses_dedicated_server_and_reports_failure(self):
        wp = self.make_owned()
        with mock.patch(RUN, return_value=OK) as run:
            wp.wait(5)
        (argv,), kw = run.call_args
        self.assertEqual(argv, [str(wp.wineserver), "-w"])
        self.assertEqual(kw["timeout"], 5)
        self.assertEqual(kw["env"]["WINEPREFIX"], str(self.prefix))
        bad = subprocess.CompletedProcess([], 2, stdout="err", stderr=None)
        with mock.patch(RUN, return_value=bad):
            with self.assertRaises(BridgeError):
                wp.wait()
        with mock.patch(RUN, side_effect=subprocess.TimeoutExpired("wineserver", 1)):
            with self.assertRaises(BridgeError):
                wp.wait(1)


class SpawnTests(WineTestCase):
    def test_spawn_logs_privately(self):
        wp = self.make_owned()
        with mock.patch(POPEN) as popen:
            proc, log = wp.spawn("game.exe", "-windowed", env={"A": "b"}, cwd=self.tmp)
        self.assertIs(proc, popen.return_value)
        self.assertEqual(log.parent, self.logs)
        self.assertTrue(log.is_file())
        self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.logs.stat().st_mode), 0o700)
        (argv,), kw = popen.call_args
        self.assertEqual(argv, [str(wp.wine), "game.exe", "-windowed"])
        self.assertFalse(kw.get("shell"))
        self.assertEqual(kw["stderr"], subprocess.STDOUT)
        self.assertEqual(kw["env"]["WINEPREFIX"], str(self.prefix))
        self.assertEqual(kw["env"]["A"], "b")

    def test_two_spawns_get_distinct_logs(self):
        wp = self.make_owned()
        with mock.patch(POPEN):
            _, first = wp.spawn("a.exe")
            _, second = wp.spawn("b.exe")
        self.assertNotEqual(first, second)

    def test_spawn_failure_removes_log(self):
        wp = self.make_owned()
        with mock.patch(POPEN, side_effect=OSError("boom")):
            with self.assertRaises(BridgeError):
                wp.spawn("game.exe")
        self.assertEqual(list(self.logs.iterdir()), [])

    def test_symlinked_log_dir_refused(self):
        wp = self.make_owned()
        real = self.tmp / "real-logs"
        real.mkdir()
        self.logs.symlink_to(real)
        with mock.patch(POPEN) as popen:
            with self.assertRaises(BridgeError):
                wp.spawn("game.exe")
        popen.assert_not_called()


class WindowsPathTests(WineTestCase):
    def setUp(self):
        super().setUp()
        self.wp = self.make_owned()
        self.game = self.prefix / "drive_c" / "Program Files" / "My Game"
        self.game.mkdir(parents=True)
        self.exe = self.game / "game.exe"
        self.exe.write_text("x")
        self.outside = self.tmp / "secret.txt"
        self.outside.write_text("secret")

    def test_drive_property(self):
        self.assertEqual(self.wp.drive, self.prefix / "drive_c")

    def test_path_with_spaces(self):
        self.assertEqual(self.wp.windows_path(self.exe), "C:\\Program Files\\My Game\\game.exe")

    def test_symlink_staying_inside_drive_allowed(self):
        link = self.prefix / "drive_c" / "alias.exe"
        link.symlink_to(self.exe)
        self.assertEqual(self.wp.windows_path(link), "C:\\Program Files\\My Game\\game.exe")

    def test_escaping_file_symlink_refused(self):
        link = self.game / "link.txt"
        link.symlink_to(self.outside)
        with self.assertRaises(BridgeError):
            self.wp.windows_path(link)

    def test_escaping_directory_symlink_refused(self):
        outdir = self.tmp / "outdir"
        outdir.mkdir()
        (outdir / "f.txt").write_text("x")
        (self.prefix / "drive_c" / "d").symlink_to(outdir)
        with self.assertRaises(BridgeError):
            self.wp.windows_path(self.prefix / "drive_c" / "d" / "f.txt")

    def test_dotdot_and_outside_paths_refused(self):
        with self.assertRaises(BridgeError):
            self.wp.windows_path(self.prefix / "drive_c" / ".." / ".." / "secret.txt")
        with self.assertRaises(BridgeError):
            self.wp.windows_path(self.outside)
        with self.assertRaises(BridgeError):
            self.wp.windows_path(self.prefix / MARKER)

    def test_missing_relative_and_directory_refused(self):
        with self.assertRaises(BridgeError):
            self.wp.windows_path(self.game / "missing.exe")
        with self.assertRaises(BridgeError):
            self.wp.windows_path(Path("drive_c/Program Files/My Game/game.exe"))
        with self.assertRaises(BridgeError):
            self.wp.windows_path(self.game)

    def test_unsafe_filename_refused(self):
        odd = self.game / "a\\b.txt"
        odd.write_text("x")
        with self.assertRaises(BridgeError):
            self.wp.windows_path(odd)

    def test_symlinked_drive_c_refused(self):
        real = self.tmp / "elsewhere"
        real.mkdir()
        (real / "f.txt").write_text("x")
        drive = self.prefix / "drive_c"
        for child in sorted(drive.rglob("*"), reverse=True):
            child.unlink() if child.is_file() else child.rmdir()
        drive.rmdir()
        drive.symlink_to(real)
        with self.assertRaises(BridgeError):
            self.wp.windows_path(real / "f.txt")


if __name__ == "__main__":
    unittest.main()
