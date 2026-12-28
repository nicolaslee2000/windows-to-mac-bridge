from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from framework.core import BridgeError
from framework.provision import digest, require_hash, fetch, publish, TEMPLATE, ENGINE, SOURCES


class ProvisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_immutable_versions(self):
        self.assertEqual(set(SOURCES), {ENGINE, TEMPLATE})
        for name, (url, fingerprint) in SOURCES.items():
            self.assertTrue(url.startswith("https://github.com/Sikarugir-App/"))
            self.assertTrue(url.endswith("/" + name))
            self.assertRegex(fingerprint, "^[a-f0-9]{64}$")

    def test_bad_cache_is_preserved(self):
        for name in SOURCES:
            path = self.root / name
            path.write_bytes(b"partial")
            with patch("framework.provision.subprocess.run") as download, self.assertRaises(BridgeError):
                fetch(name, self.root)
            download.assert_not_called()
            self.assertEqual(path.read_bytes(), b"partial")

    def test_regular_file_required(self):
        f = self.root / "file"
        f.write_bytes(b"sample")
        signature = digest(f)
        require_hash(f, signature)
        link = self.root / "link"
        link.symlink_to(f)
        f.write_bytes(b"new")
        for path in (link, f, self.root, self.root / "missing"):
            with self.assertRaises(BridgeError):
                require_hash(path, signature)

    @unittest.skipUnless(sys.platform == "darwin", "requires Darwin renamex_np")
    def test_no_overwriting_or_nesting(self):
        src, dst = self.root / "source", self.root / "target"
        src.mkdir()
        dst.mkdir()
        with self.assertRaises(BridgeError):
            publish(src, dst)
        self.assertTrue(src.exists())
        self.assertEqual(list(dst.iterdir()), [])
        dst.rmdir()
        publish(src, dst)
        self.assertFalse(src.exists())
        self.assertTrue(dst.is_dir())
