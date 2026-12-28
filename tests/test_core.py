import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from framework import core


def done(stdout="", code=0):
    return subprocess.CompletedProcess([], code, stdout=stdout)


class TempCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(os.path.realpath(holder.name))


class StampTests(unittest.TestCase):
    def test_format(self):
        self.assertRegex(core.stamp(), r"^\d{8}-\d{6}-\d{6}$")


class AtomicBytesTests(TempCase):
    def test_creates_and_replaces(self):
        target = self.tmp / "f"
        core.atomic_bytes(target, b"one")
        core.atomic_bytes(target, b"two")
        self.assertEqual(target.read_bytes(), b"two")
        self.assertEqual(os.listdir(self.tmp), ["f"])

    def test_rejects_symlink(self):
        real = self.tmp / "real"
        real.write_bytes(b"keep")
        link = self.tmp / "link"
        link.symlink_to(real)
        with self.assertRaises(core.BridgeError):
            core.atomic_bytes(link, b"new")
        self.assertEqual(real.read_bytes(), b"keep")

    def test_rejects_directory(self):
        (self.tmp / "d").mkdir()
        with self.assertRaises(core.BridgeError):
            core.atomic_bytes(self.tmp / "d", b"x")

    def test_failure_keeps_original_and_removes_temp(self):
        target = self.tmp / "f"
        target.write_bytes(b"old")
        with mock.patch.object(core.os, "fsync", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                core.atomic_bytes(target, b"new")
        self.assertEqual(target.read_bytes(), b"old")
        self.assertEqual(os.listdir(self.tmp), ["f"])


class MappedFilesTests(unittest.TestCase):
    def test_keeps_only_absolute_file_names(self):
        out = "p42\nfcwd\nn/a b/one\nn*:443\nn/two\n"
        with mock.patch.object(core.subprocess, "run", return_value=done(out)) as run:
            self.assertEqual(core.mapped_files(42), ["/a b/one", "/two"])
        command = run.call_args[0][0]
        self.assertEqual(command[command.index("-p") + 1], "42")

    def test_exited_process_gives_empty_list(self):
        with mock.patch.object(core.subprocess, "run", return_value=done("", 1)):
            self.assertEqual(core.mapped_files(1), [])

    def test_missing_tool_is_a_bridge_error(self):
        with mock.patch.object(core.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaises(core.BridgeError):
                core.mapped_files(1)


class ProcessesTests(TempCase):
    WANTED = {"a.exe": "app", "b.exe": "helper", "d.exe": "idle"}

    def system(self, table, maps):
        """Fake ps and lsof; maps is {pid string: [absolute file names]}."""
        self.lsof_pids = []

        def run(command, **kwargs):
            if command[0] == core.PS:
                return done(table)
            pid = command[command.index("-p") + 1]
            self.lsof_pids.append(pid)
            return done("".join(f"n{f}\n" for f in maps.get(pid, [])))
        return mock.patch.object(core.subprocess, "run", side_effect=run)

    def test_groups_by_role_and_keeps_empty_roles(self):
        prefix = self.tmp / "prefix"
        prefix.mkdir()
        inside = str(prefix / "drive_c/x")
        table = " 10 /opt/wine/A.EXE\n 11 C:\\Some Dir\\b.exe\n 12 other\n"
        with self.system(table, {"10": [inside], "11": [inside], "12": [inside]}):
            result = core.processes(prefix, self.WANTED)
        self.assertEqual(result, {"app": [10], "helper": [11], "idle": []})

    def test_sibling_prefix_is_not_matched(self):
        prefix = self.tmp / "pfx"
        prefix.mkdir()
        files = [str(self.tmp / "pfx2/f"), str(self.tmp / "pfx-old/f"), "/pfx/f"]
        with self.system(" 5 /x/a.exe\n", {"5": files}):
            self.assertEqual(core.processes(prefix, self.WANTED)["app"], [])

    def test_symlinked_prefix_matches_resolved_paths(self):
        real = self.tmp / "real prefix"
        real.mkdir()
        link = self.tmp / "link"
        link.symlink_to(real)
        with self.system(" 5 /x/a.exe\n", {"5": [str(real / "f")]}):
            self.assertEqual(core.processes(link, self.WANTED)["app"], [5])

    @unittest.skipUnless(os.name == "posix", "needs POSIX file names")
    def test_spaces_and_backslashes_in_prefix(self):
        prefix = self.tmp / "odd \\ name"
        prefix.mkdir()
        with self.system(" 5 /x/a.exe\n", {"5": [str(prefix / "f")]}):
            self.assertEqual(core.processes(prefix, self.WANTED)["app"], [5])

    def test_invalid_lines_and_exited_processes_are_ignored(self):
        prefix = self.tmp / "prefix"
        prefix.mkdir()
        table = "garbage\n\n 7\nabc /x/a.exe\n\u00b23 /x/a.exe\n 20 /x/a.exe\n 21 /x/a.exe\n"
        with self.system(table, {"21": [str(prefix / "f")]}):
            result = core.processes(prefix, self.WANTED)
        self.assertEqual(result["app"], [21])
        self.assertEqual(self.lsof_pids, ["20", "21"])

    def test_ps_failure_is_a_bridge_error(self):
        with mock.patch.object(core.subprocess, "run", return_value=done("", 1)):
            with self.assertRaises(core.BridgeError):
                core.processes(self.tmp, self.WANTED)


class BackupTreesTests(TempCase):
    def setUp(self):
        super().setUp()
        self.prefix = self.tmp / "prefix"
        self.saves = self.prefix / "drive/Saves"
        self.config = self.prefix / "Config"
        (self.saves / "slot").mkdir(parents=True)
        self.config.mkdir()
        (self.saves / "slot/a.sav").write_bytes(b"save")
        (self.config / "c.ini").write_bytes(b"cfg")
        self.out = self.tmp / "out"
        self.dest = self.out / "run1"

    def test_empty_input_returns_none(self):
        self.assertIsNone(core.backup_trees(self.prefix, [], self.dest))
        self.assertFalse(self.out.exists())

    def test_copies_every_tree(self):
        result = core.backup_trees(self.prefix, [self.saves, self.config], self.dest)
        self.assertEqual(result, self.dest)
        self.assertEqual((self.dest / "Saves/slot/a.sav").read_bytes(), b"save")
        self.assertEqual((self.dest / "Config/c.ini").read_bytes(), b"cfg")
        self.assertEqual(os.listdir(self.out), ["run1"])

    def test_symlinked_prefix_is_accepted(self):
        link = self.tmp / "alias"
        link.symlink_to(self.prefix)
        self.assertEqual(core.backup_trees(link, [self.saves], self.dest), self.dest)

    def test_symlink_inside_tree_is_rejected(self):
        secret = self.tmp / "secret"
        secret.write_bytes(b"x")
        (self.saves / "link").symlink_to(secret)
        with self.assertRaises(core.BridgeError):
            core.backup_trees(self.prefix, [self.config, self.saves], self.dest)
        self.assertFalse(self.out.exists())

    def test_symlinked_source_is_rejected(self):
        link = self.prefix / "linked"
        link.symlink_to(self.saves)
        with self.assertRaises(core.BridgeError):
            core.backup_trees(self.prefix, [link], self.dest)

    def test_source_outside_prefix_is_rejected(self):
        outside = self.tmp / "prefix-extra/Saves"
        outside.mkdir(parents=True)
        with self.assertRaises(core.BridgeError):
            core.backup_trees(self.prefix, [self.config, outside], self.dest)
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs mkfifo")
    def test_special_file_is_rejected(self):
        os.mkfifo(self.saves / "pipe")
        with self.assertRaises(core.BridgeError):
            core.backup_trees(self.prefix, [self.saves], self.dest)
        self.assertFalse(self.out.exists())

    def test_duplicate_names_are_rejected(self):
        other = self.prefix / "elsewhere/Saves"
        other.mkdir(parents=True)
        with self.assertRaises(core.BridgeError):
            core.backup_trees(self.prefix, [self.saves, other], self.dest)

    def test_destination_inside_source_is_rejected(self):
        with self.assertRaises(core.BridgeError):
            core.backup_trees(self.prefix, [self.saves], self.saves / "backup")
        self.assertFalse((self.saves / "backup").exists())

    def test_existing_destination_is_not_touched(self):
        self.dest.mkdir(parents=True)
        (self.dest / "keep").write_bytes(b"1")
        with self.assertRaises(core.BridgeError):
            core.backup_trees(self.prefix, [self.saves], self.dest)
        self.assertEqual(os.listdir(self.dest), ["keep"])

    def test_failed_copy_leaves_no_partial_backup(self):
        real_copytree = shutil.copytree

        def flaky(src, dst, *args, **kwargs):
            real_copytree(src, dst, *args, **kwargs)
            if Path(src).name == "Config":
                raise OSError("disk full")

        with mock.patch.object(core.shutil, "copytree", side_effect=flaky):
            with self.assertRaises(core.BridgeError):
                core.backup_trees(self.prefix, [self.saves, self.config], self.dest)
        self.assertFalse(self.dest.exists())
        self.assertEqual(os.listdir(self.out), [])


if __name__ == "__main__":
    unittest.main()
