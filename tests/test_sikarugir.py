import plistlib
import tempfile
import unittest
from pathlib import Path

from framework.core import BridgeError
from framework.sikarugir import Sikarugir

PREFIX = "com.sikarugir.Test"
EXE = "/Program Files (x86)/Demo/demo.exe"


class SikarugirTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.contents, self.data = root / "App/Contents", root / "data"
        self.contents.mkdir(parents=True)
        self.write({"CFBundleIdentifier": PREFIX + ".One", "Other": "keep"})
        self.wrapper = Sikarugir(self.contents, PREFIX, self.data)

    def write(self, config):
        (self.contents / "Info.plist").write_bytes(plistlib.dumps(config))

    def load(self):
        return plistlib.loads((self.contents / "Info.plist").read_bytes())

    def backups(self):
        return list((self.data / "backups/launcher").glob("*.plist"))

    def test_paths(self):
        w = self.wrapper
        self.assertEqual(w.prefix, self.contents / "SharedSupport/prefix")
        self.assertEqual(w.drive, w.prefix / "drive_c")
        self.assertEqual(w.launcher, self.contents / "MacOS/launcher")
        self.assertEqual(w.plist, self.contents / "Info.plist")

    def test_configure_updates_and_backs_up(self):
        old = (self.contents / "Info.plist").read_bytes()
        changed = self.wrapper.configure(EXE, ["-option", "123"],
                                         {"METAL_HUD": True, "WINEDEBUG": "-all"})
        config = self.load()
        self.assertIn("Program Flags", changed)
        self.assertEqual(config["Program Name and Path"], EXE)
        self.assertEqual(config["Program Flags"], "-option 123")
        self.assertIs(config["METAL_HUD"], True)
        self.assertEqual(config["WINEDEBUG"], "-all")
        self.assertEqual(config["Other"], "keep")
        self.assertEqual([b.read_bytes() for b in self.backups()], [old])

    def test_unchanged_is_noop(self):
        self.wrapper.configure(EXE, [], {"DXVK": False})
        before = (self.contents / "Info.plist").read_bytes()
        count = len(self.backups())
        self.assertEqual(self.wrapper.configure(EXE, [], {"DXVK": False}), [])
        self.assertEqual((self.contents / "Info.plist").read_bytes(), before)
        self.assertEqual(len(self.backups()), count)

    def test_program_need_not_exist(self):
        self.wrapper.configure("/Missing_dir.x/(a) b.exe", [])

    def test_bad_program(self):
        for bad in ("demo.exe", "C:\\demo.exe", "/a/../b.exe", "/a/b.txt", "/a//b.exe",
                    "/-flag.exe", "/a -b.exe", "/a;b.exe", "", None):
            with self.subTest(bad=bad), self.assertRaises(BridgeError):
                self.wrapper.configure(bad, [])

    def test_bad_args(self):
        for bad in (["a b"], ["a;b"], ["$(x)"], [""], [1], "-option"):
            with self.subTest(bad=bad), self.assertRaises(BridgeError):
                self.wrapper.configure(EXE, bad)

    def test_bad_options(self):
        for bad in ({"Unknown": True}, {"DXVK": 1}, {"DXVK": "yes"}, {"WINEDEBUG": True},
                    {"WINEDEBUG": "-all;x"}, ["DXVK"]):
            with self.subTest(bad=bad), self.assertRaises(BridgeError):
                self.wrapper.configure(EXE, [], bad)

    def test_bad_identifier(self):
        self.write({"CFBundleIdentifier": "com.other.App"})
        with self.assertRaises(BridgeError):
            self.wrapper.configure(EXE, [])
        self.write({})
        with self.assertRaises(BridgeError):
            self.wrapper.configure(EXE, [])
        self.assertEqual(self.backups(), [])

    def test_empty_prefix(self):
        for bad in ("", "  ", None):
            with self.subTest(bad=bad), self.assertRaises(BridgeError):
                Sikarugir(self.contents, bad, self.data)

    def test_symlink_missing_and_corrupt_plist(self):
        plist = self.contents / "Info.plist"
        real = self.contents / "real.plist"
        plist.rename(real)
        plist.symlink_to(real)
        with self.assertRaises(BridgeError):
            self.wrapper.configure(EXE, [])
        plist.unlink()
        with self.assertRaises(BridgeError):
            self.wrapper.configure(EXE, [])
        plist.write_bytes(b"not a plist")
        with self.assertRaises(BridgeError):
            self.wrapper.configure(EXE, [])


if __name__ == "__main__":
    unittest.main()
