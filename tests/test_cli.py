import contextlib
import io
import json
import plistlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from framework import cli


def run(argv, root, home):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv, root, home)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        self.home = Path(tmp.name) / "home"
        self.root.mkdir()
        self.home.mkdir()

    def recipe(self, slug, wrapper=True):
        title = slug.title()
        folder = self.root / "apps" / slug
        folder.mkdir(parents=True)
        (folder / "recipe.json").write_text(json.dumps({
            "slug": slug, "name": f"{title} App", "version": "1",
            "data_dir": f"WMB/{slug}", "program": "/windows/system32/cmd.exe",
            "roles": {f"{slug}.exe": "app"}, "wrapper": f"{title} Bridge.app",
            "identifier_prefix": f"com.sikarugir.{title}"}))
        if slug == "amesim":
            (folder / "adapter.py").touch()
        if wrapper:
            contents = self.home / "Applications/Sikarugir" / f"{title} Bridge.app/Contents"
            cmd = contents / "SharedSupport/prefix/drive_c/windows/system32/cmd.exe"
            cmd.parent.mkdir(parents=True)
            cmd.write_bytes(b"")
            (contents / "MacOS").mkdir()
            (contents / "MacOS/launcher").write_bytes(b"")
            (contents / "Info.plist").write_bytes(
                plistlib.dumps({"CFBundleIdentifier": f"com.sikarugir.{title}.x"}))

    def test_list_sorted(self):
        self.recipe("zeta", wrapper=False)
        self.recipe("alpha", wrapper=False)
        code, out, _ = run(["list"], self.root, self.home)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["alpha\t1\tAlpha App", "zeta\t1\tZeta App"])

    def test_list_invalid_recipe(self):
        self.recipe("demo", wrapper=False)
        (self.root / "apps/demo/recipe.json").write_text("{")
        code, out, err = run(["list"], self.root, self.home)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("wmb:", err)

    def test_doctor_idle_and_running(self):
        self.recipe("demo")
        with mock.patch.object(cli.Session, "active", return_value=False):
            code, out, _ = run(["doctor", "demo"], self.root, self.home)
        self.assertEqual(code, 0)
        self.assertIn("state: idle", out)
        self.assertIn("Demo Bridge.app", out)
        self.assertIn("cmd.exe", out)
        with mock.patch.object(cli.Session, "active", return_value=True):
            self.assertIn("state: running", run(["doctor", "demo"], self.root, self.home)[1])

    def test_doctor_missing_wrapper_and_recipe(self):
        self.recipe("demo", wrapper=False)
        with mock.patch.object(cli.Session, "active", return_value=False):
            code, _, err = run(["doctor", "demo"], self.root, self.home)
            self.assertEqual(code, 1)
            self.assertIn("wmb:", err)
            code, _, err = run(["doctor", "nope"], self.root, self.home)
            self.assertEqual(code, 1)
            self.assertIn("wmb:", err)

    def test_doctor_amesim_adds_pilot_lines(self):
        self.recipe("amesim")
        fake = SimpleNamespace(doctor=lambda home: ["pilot ok"])
        with mock.patch.object(cli.Session, "active", return_value=False), \
                mock.patch.object(cli.importlib, "import_module", return_value=fake) as imp:
            code, out, _ = run(["doctor", "amesim"], self.root, self.home)
        imp.assert_called_once_with("apps.amesim.adapter")
        self.assertEqual(code, 0)
        self.assertIn("pilot ok", out.splitlines())

    def test_amesim_passes_arguments(self):
        self.recipe("amesim")
        fake = SimpleNamespace(main=mock.Mock(return_value=3))
        with mock.patch.object(cli.importlib, "import_module", return_value=fake) as imp:
            code, _, _ = run(["amesim", "--help", "x"], self.root, self.home)
        imp.assert_called_once_with("apps.amesim.adapter")
        fake.main.assert_called_once_with(["--help", "x"], self.home)
        self.assertEqual(code, 3)

    def test_amesim_system_exit(self):
        self.recipe("amesim")
        fake = SimpleNamespace(main=mock.Mock(side_effect=SystemExit(0)))
        with mock.patch.object(cli.importlib, "import_module", return_value=fake):
            self.assertEqual(run(["amesim", "--help"], self.root, self.home)[0], 0)

    def test_amesim_import_failure(self):
        self.recipe("amesim")
        with mock.patch.object(cli.importlib, "import_module", side_effect=ImportError("gone")):
            code, _, err = run(["amesim"], self.root, self.home)
        self.assertEqual(code, 1)
        self.assertIn("gone", err)

    def test_unknown_or_linked_adapter_is_not_imported(self):
        self.recipe("demo")
        with mock.patch.object(cli.importlib, "import_module", side_effect=AssertionError):
            for args in (["unknown"], ["../demo"], ["demo"]):
                self.assertEqual(run(args, self.root, self.home)[0], 1)
            (self.root / "apps/demo/adapter.py").symlink_to("/tmp/missing")
            self.assertIn("Linked", run(["demo"], self.root, self.home)[2])

    def test_list_never_imports_an_adapter(self):
        self.recipe("amesim", wrapper=False)
        with mock.patch.object(cli.importlib, "import_module", side_effect=AssertionError):
            self.assertEqual(run(["list"], self.root, self.home)[0], 0)

    def test_usage(self):
        self.assertEqual(run([], self.root, self.home)[0], 2)
        self.assertEqual(run(["doctor"], self.root, self.home)[0], 2)
        self.assertEqual(run(["--help"], self.root, self.home)[0], 0)


if __name__ == "__main__":
    unittest.main()
