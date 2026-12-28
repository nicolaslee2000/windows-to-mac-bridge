import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import framework.host as host
from framework.core import BridgeError

LOADER = b"fake x86_64 loader"
DIGEST = hashlib.sha256(LOADER).hexdigest()


class HostTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        self.contents, self.data = tmp / "Wrapper.app/Contents", tmp / "data"
        self.loader = self.contents / "SharedSupport/wine/lib/wine/x86_64-unix"
        self.loader.mkdir(parents=True)
        self.data.mkdir()
        self.wine = self.loader / "wine"
        self.wine.write_bytes(LOADER)
        (self.loader / "ntdll.so").write_bytes(b"fake ntdll")
        source = tmp / "dispatch.c"
        source.write_text("/* placeholder */")
        self.procs = {"active": []}

        def compile_(cmd, **kwargs):
            Path(cmd[cmd.index("-o") + 1]).write_bytes(b"fake dispatcher")

        for patcher in (
            mock.patch.object(host, "EXPECTED", DIGEST),
            mock.patch.object(host, "SOURCE", source),
            mock.patch.object(host, "processes", side_effect=lambda *a, **k: self.procs),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(host.subprocess, "run", side_effect=compile_)
        self.compiler = patcher.start()
        self.addCleanup(patcher.stop)
        self.host = self.make()

    def make(self, name="Game", identifier="com.example.game", exes=("game.exe",)):
        return host.Host(self.contents, self.data, name, identifier, exes)

    def test_status_stock(self):
        self.assertEqual(self.host.status(), "stock")

    def test_status_unknown_loader_is_modified(self):
        self.wine.write_bytes(b"something else")
        self.assertEqual(self.host.status(), "modified")

    def test_install_remove_roundtrip(self):
        self.assertEqual(self.host.install(), "Host installed.")
        self.assertEqual(self.host.status(), "installed")
        self.assertEqual(self.wine.read_bytes(), b"fake dispatcher")
        self.assertEqual(self.host.base.read_bytes(), LOADER)
        self.assertTrue((self.host.exe.parent / "ntdll.so").is_symlink())
        self.assertEqual(self.host.install(), "Host already installed.")
        self.assertEqual(self.compiler.call_count, 1)

        self.assertEqual(self.host.remove(), "Original loader restored; host archived.")
        self.assertEqual(self.host.status(), "stock")
        self.assertEqual(self.wine.read_bytes(), LOADER)
        self.assertFalse(self.host.base.exists() or self.host.app.exists())
        saved = list((self.host.root / "removed").iterdir())
        self.assertEqual(sorted(p.suffix for p in saved), [".json", ".saved"])
        self.assertEqual(self.host.remove(), "Original loader already in place.")

    def test_unexpected_edit_before_install_is_refused(self):
        self.wine.write_bytes(b"patched")
        with self.assertRaises(BridgeError):
            self.host.install()
        self.assertEqual(self.wine.read_bytes(), b"patched")
        self.compiler.assert_not_called()

    def test_unexpected_edit_after_install_is_left_intact(self):
        self.host.install()
        self.wine.write_bytes(b"edited dispatcher")
        self.assertEqual(self.host.status(), "modified")
        for action in (self.host.install, self.host.remove):
            with self.subTest(action=action.__name__), self.assertRaises(BridgeError):
                action()
        self.assertEqual(self.wine.read_bytes(), b"edited dispatcher")
        self.assertEqual(self.host.base.read_bytes(), LOADER)
        self.assertTrue(self.host.app.is_dir())

    def test_unexpected_base_file_blocks_install(self):
        self.host.base.write_bytes(b"stray")
        self.assertEqual(self.host.status(), "modified")
        with self.assertRaises(BridgeError):
            self.host.install()
        self.assertEqual(self.host.base.read_bytes(), b"stray")

    def test_active_processes_refuse_install(self):
        self.procs = {"active": [123]}
        with self.assertRaisesRegex(BridgeError, "running"):
            self.host.install()
        self.compiler.assert_not_called()
        self.assertEqual(self.wine.read_bytes(), LOADER)
        self.assertFalse(self.host.root.exists())

    def test_active_processes_refuse_remove(self):
        self.host.install()
        self.procs = {"active": [123]}
        with self.assertRaisesRegex(BridgeError, "running"):
            self.host.remove()
        self.assertEqual(self.host.status(), "installed")
        self.assertEqual(self.wine.read_bytes(), b"fake dispatcher")
        self.assertFalse((self.host.root / "removed").exists())

    def test_invalid_host_names_rejected(self):
        bad = [
            dict(name="../evil"), dict(name=""), dict(name=" lead"), dict(name="a" * 64),
            dict(identifier="bad id"), dict(identifier="a/b"), dict(identifier=""),
            dict(exes=()), dict(exes=("Game.exe",)), dict(exes=("dir/game.exe",)),
            dict(exes=("dir\\game.exe",)), dict(exes=("",)),
        ]
        for kwargs in bad:
            with self.subTest(**kwargs), self.assertRaises(BridgeError):
                self.make(**kwargs)


if __name__ == "__main__":
    unittest.main()
