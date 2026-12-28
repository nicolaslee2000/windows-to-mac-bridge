import json
import tempfile
import unittest
from pathlib import Path

from framework.core import BridgeError
from framework.recipe import Recipe, load_recipe

GOOD = {"slug": "demo-app", "name": "Demo App (Test)", "wrapper": "Demo App 1.app",
        "identifier_prefix": "com.example.DemoApp", "version": "1.0",
        "data_dir": "Example/demo-app", "program": "/windows/system32/cmd.exe",
        "roles": {"cmd.exe": "shell", "tool2.exe": "helper"}}


class RecipeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, data, slug="demo-app"):
        folder = self.root / "apps" / slug
        folder.mkdir(parents=True, exist_ok=True)
        blob = data if isinstance(data, bytes) else json.dumps(data).encode()
        (folder / "recipe.json").write_bytes(blob)

    def rejects(self, slug="demo-app"):
        with self.assertRaises(BridgeError):
            load_recipe(self.root, slug)

    def test_load_and_runtime(self):
        self.write(GOOD)
        recipe = load_recipe(self.root, "demo-app")
        self.assertIsInstance(recipe, Recipe)
        self.assertEqual(recipe.roles["cmd.exe"], "shell")
        with self.assertRaises(Exception):
            recipe.name = "x"
        home = Path("/tmp/fake-home")
        rt = recipe.runtime(home)
        self.assertEqual(rt.contents, home / "Applications/Sikarugir/Demo App 1.app/Contents")
        self.assertEqual(rt.data, home / "Library/Application Support/Example/demo-app")
        self.assertEqual(rt.identifier_prefix, "com.example.DemoApp")

    def test_bad_documents(self):
        good = json.dumps(GOOD)
        docs = [b"\xff", b"[]", b"{", good.replace("{", '{"slug": "demo-app",', 1).encode(),
                good.replace('"1.0"', "NaN").encode(), good[:-1].encode() + b', "extra": "x"}',
                json.dumps({k: v for k, v in GOOD.items() if k != "roles"}).encode(),
                good.replace('"cmd.exe"', '"cmd.exe": "a", "cmd.exe"').encode()]
        for doc in docs:
            with self.subTest(doc=doc[:30]):
                self.write(doc)
                self.rejects()

    def test_bad_fields(self):
        bad = {"slug": "other", "name": "x; rm -rf", "wrapper": "../Evil.app", "version": 1,
               "identifier_prefix": "nodots", "data_dir": "../escape", "program": "C:\\x.exe"}
        extras = [("wrapper", "a/b.app"), ("wrapper", "Demo.txt"), ("data_dir", "/abs"),
                  ("data_dir", "a//b"), ("program", "/a/../b.exe"), ("program", "/a/b.exe --x"),
                  ("program", "/a/b.sh"), ("roles", {"CMD.EXE": "shell"}),
                  ("roles", {"cmd.exe": "two words"}), ("roles", {"a/b.exe": "x"}),
                  ("roles", {}), ("roles", ["cmd.exe"]), ("roles", {"cmd.exe": 1})]
        for key, value in list(bad.items()) + extras:
            with self.subTest(key=key, value=value):
                self.write({**GOOD, key: value})
                self.rejects()

    def test_symlinks(self):
        real = self.root / "real"
        real.mkdir()
        (real / "recipe.json").write_text(json.dumps(GOOD))
        (self.root / "apps").mkdir()
        (self.root / "apps/demo-app").symlink_to(real, target_is_directory=True)
        self.rejects()
        (self.root / "apps/demo-app").unlink()
        (self.root / "apps/demo-app").mkdir()
        (self.root / "apps/demo-app/recipe.json").symlink_to(real / "recipe.json")
        self.rejects()
        (self.root / "apps/demo-app/recipe.json").unlink()
        (self.root / "apps/demo-app").rmdir()
        (self.root / "apps").rmdir()
        (self.root / "apps").symlink_to(self.root, target_is_directory=True)
        (self.root / "demo-app").symlink_to(real, target_is_directory=True)
        self.rejects()

    def test_bad_arguments(self):
        self.write(GOOD)
        for slug in ("../demo-app", "Demo", "", "a/b", "missing", None):
            with self.subTest(slug=slug):
                self.rejects(slug)
        with self.assertRaises(BridgeError):
            load_recipe("not-a-path", "demo-app")


if __name__ == "__main__":
    unittest.main()
