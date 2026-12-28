import os
import re
import stat
import tempfile
import unicodedata
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from framework.archive import extract, inventory
from framework.core import BridgeError


def make(path, entries, zip64=False):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = mode << 16
            if zip64 and data:
                with zf.open(info, "w", force_zip64=True) as f:
                    f.write(data)
            else:
                zf.writestr(info, data)


def patch(path, pattern, repl):
    data = Path(path).read_bytes()
    new = re.sub(pattern, repl, data, flags=re.S)
    assert new != data, "patch did not apply"
    Path(path).write_bytes(new)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.zip = self.dir / "a.zip"
        self.dest = self.dir / "out"

    def assertRejected(self, entries):
        make(self.zip, entries)
        with self.assertRaises(BridgeError):
            inventory(self.zip)
        with self.assertRaises(BridgeError):
            extract(self.zip, self.dest)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.zip"])

    def test_valid_archive_zip64_and_exec_bit(self):
        make(
            self.zip,
            [
                ("d/", b"", 0o40755),
                ("d/run.sh", b"#!/bin/sh\n", 0o100755),
                ("d/x/data.txt", b"hi", 0o100644),
                ("plain", b"p", 0),
            ],
            zip64=True,
        )
        infos = inventory(self.zip)
        self.assertEqual([i.filename for i in infos], ["d/", "d/run.sh", "d/x/data.txt", "plain"])
        self.assertTrue(all(isinstance(i, zipfile.ZipInfo) for i in infos))
        self.assertEqual(extract(self.zip, self.dest), self.dest)
        self.assertEqual((self.dest / "d/x/data.txt").read_bytes(), b"hi")
        self.assertTrue(os.access(self.dest / "d/run.sh", os.X_OK))
        self.assertFalse(os.access(self.dest / "plain", os.X_OK))
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.zip", "out"])

    def test_rejects_unsafe_names(self):
        for name in ["../x", "a/../../x", "/abs", "C:/x", "a:b", "a\\b", "a//b", "./a", "a/.", "a/\x01b"]:
            with self.subTest(name=name):
                self.assertRejected([(name, b"x", 0o100644)])

    def test_rejects_nul_in_name(self):
        make(self.zip, [("aXb", b"x", 0o100644)])
        patch(self.zip, rb"aXb", b"a\0b")
        with self.assertRaises(BridgeError):
            inventory(self.zip)

    def test_rejects_links_and_special_files(self):
        for mode in (0o120777, 0o010644, 0o020600, 0o060600, 0o140600):
            with self.subTest(mode=oct(mode)):
                self.assertRejected([("f", b"x", mode)])

    def test_rejects_encrypted(self):
        make(self.zip, [("a", b"x", 0o100644)])
        patch(self.zip, rb"(PK\x01\x02.{4})\x00\x00", lambda m: m.group(1) + b"\x01\x00")
        with self.assertRaises(BridgeError):
            inventory(self.zip)

    def test_rejects_case_unicode_duplicates_and_conflicts(self):
        nfc, nfd = "\u00e9", unicodedata.normalize("NFD", "\u00e9")
        pairs = [
            ("A.txt", "a.txt"),
            (nfc, nfd),
            ("Stra\u00dfe", "STRASSE"),
            ("d/x", "D/X"),
            ("a", "a/b"),
            ("a/", "A"),
        ]
        for first, second in pairs:
            with self.subTest(pair=(first, second)):
                self.assertRejected([(first, b"" if first.endswith("/") else b"1", 0), (second, b"2", 0)])

    def test_bad_crc_publishes_nothing(self):
        make(self.zip, [("ok", b"fine", 0), ("f", b"hello world", 0)])
        patch(self.zip, rb"hello", b"jello")
        with self.assertRaises(BridgeError):
            extract(self.zip, self.dest)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.zip"])

    def test_empty_archive_refused(self):
        zipfile.ZipFile(self.zip, "w").close()
        self.assertEqual(inventory(self.zip), [])
        with self.assertRaises(BridgeError):
            extract(self.zip, self.dest)
        self.assertFalse(self.dest.exists())

    def test_existing_destination_untouched(self):
        make(self.zip, [("f", b"x", 0)])
        self.dest.mkdir()
        (self.dest / "keep").write_text("k")
        with self.assertRaises(BridgeError):
            extract(self.zip, self.dest)
        self.assertEqual((self.dest / "keep").read_text(), "k")
        self.assertEqual(os.listdir(self.dest), ["keep"])

    def test_malformed_and_missing_sources(self):
        self.zip.write_bytes(b"definitely not a zip")
        for fn in (lambda: inventory(self.zip), lambda: extract(self.zip, self.dest)):
            with self.assertRaises(BridgeError):
                fn()
        with self.assertRaises(BridgeError):
            inventory(self.dir / "missing.zip")

    def test_insufficient_disk_space(self):
        make(self.zip, [("f", b"x" * 100, 0)])
        with mock.patch("framework.archive.shutil.disk_usage", return_value=SimpleNamespace(free=1)):
            with self.assertRaises(BridgeError):
                extract(self.zip, self.dest)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.zip"])

    def test_stage_dir_is_private(self):
        make(self.zip, [("f", b"x", 0)])
        real, modes = tempfile.mkdtemp, []

        def spy(*args, **kwargs):
            path = real(*args, **kwargs)
            self.assertEqual(Path(path).parent, self.dir)
            modes.append(stat.S_IMODE(os.stat(path).st_mode))
            return path

        with mock.patch("framework.archive.tempfile.mkdtemp", spy):
            extract(self.zip, self.dest)
        self.assertEqual(modes, [0o700])


if __name__ == "__main__":
    unittest.main()
