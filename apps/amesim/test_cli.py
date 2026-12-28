"""Offline tests for apps.amesim.cli."""
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from apps.amesim import cli
from framework.core import BridgeError


def run(argv, home="/home"):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv, home)
    return code, out.getvalue(), err.getvalue()


def fake_runtime():
    pilot = mock.MagicMock()
    module = types.SimpleNamespace(Pilot=mock.MagicMock(return_value=pilot))
    return pilot, module


class PilotTests(unittest.TestCase):
    def call(self, argv):
        pilot, module = fake_runtime()
        with mock.patch.dict(sys.modules, {"apps.amesim.runtime": module}):
            result = run(argv)
        module.Pilot.assert_called_once_with("/home")
        return pilot, result

    def test_plain_commands_take_no_arguments(self):
        for name in ("setup", "install", "verify", "probe"):
            with self.subTest(name):
                pilot, (code, _, _) = self.call([name])
                self.assertEqual(code, 0)
                getattr(pilot, name).assert_called_once_with()

    def test_booked_commands(self):
        for name in ("launch", "smoke", "examples"):
            with self.subTest(name):
                pilot, (code, _, _) = self.call([name, "--booked"])
                self.assertEqual(code, 0)
                getattr(pilot, name).assert_called_once_with()
                with self.assertRaises(SystemExit):
                    run([name])

    def test_extra_arguments_rejected(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            run(["setup", "extra"])

    def test_stage_prints_destination(self):
        pilot, module = fake_runtime()
        pilot.stage.return_value = Path("/staged/amesim")
        with mock.patch.dict(sys.modules, {"apps.amesim.runtime": module}):
            code, out, _ = run(["stage", "a.zip"])
        self.assertEqual((code, out.strip()), (0, "/staged/amesim"))
        pilot.stage.assert_called_once_with(Path("a.zip"))

    def test_server_prints_no_value(self):
        pilot, (code, out, err) = self.call(["server", "27000@lic.example"])
        self.assertEqual(code, 0)
        pilot.server.assert_called_once_with("27000@lic.example")
        self.assertNotIn("lic.example", out + err)

    def test_bad_server_values(self):
        for value in ("lic", "0@h", "70000@h", "x@h", "1@", "1@a b"):
            with self.subTest(value), self.assertRaises(SystemExit), \
                    contextlib.redirect_stderr(io.StringIO()):
                run(["server", value])

    def test_bridge_error_is_reported(self):
        pilot, module = fake_runtime()
        pilot.verify.side_effect = BridgeError("not installed")
        with mock.patch.dict(sys.modules, {"apps.amesim.runtime": module}):
            code, _, err = run(["verify"])
        self.assertEqual((code, err.strip()), (1, "amesim: not installed"))


class KitTests(unittest.TestCase):
    def test_exact_sources_only_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "demo.zip"
            self.assertEqual(run(["reference-kit", target.as_posix()])[0], 0)
            with zipfile.ZipFile(target) as z:
                root = Path(__file__).parent
                self.assertEqual(set(z.namelist()), {"README.md", "spring/solver_trial.py",
                                                     "libraries/examples.py"})
                for item in ("spring/solver_trial.py", "libraries/examples.py"):
                    self.assertEqual(z.read(item), (root / Path(item).name).read_bytes())
                self.assertIsNone(z.testzip())
            target.write_bytes(b"keep")
            self.assertEqual(run(["reference-kit", target.as_posix()])[0], 1)
            self.assertEqual(target.read_bytes(), b"keep")

    def test_requires_zip_name(self):
        self.assertEqual(run(["reference-kit", "data.ame"])[0], 1)


class InspectTests(unittest.TestCase):
    def inspect(self, names):
        infos = [types.SimpleNamespace(orig_filename=n, file_size=10) for n in names]
        with mock.patch("framework.archive.inventory", return_value=infos):
            return run(["inspect", "a.zip"])

    def test_complete(self):
        code, out, _ = self.inspect(list(cli.REQUIRED))
        self.assertEqual(code, 0)
        self.assertIn("Entries: 3", out)
        self.assertIn("Unpacked bytes: 30", out)

    def test_missing(self):
        code, _, err = self.inspect(["setup64.exe"])
        self.assertEqual(code, 1)
        self.assertIn("installation_manual.pdf", err)

    def test_archive_error(self):
        with mock.patch("framework.archive.inventory", side_effect=BridgeError("bad zip")):
            code, _, err = run(["inspect", "a.zip"])
        self.assertEqual((code, err.strip()), (1, "amesim: bad zip"))


class CompareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def compare(self, candidate_value, tolerances):
        ref = self.write("ref.csv", "time,x\n0,1\n1,2\n")
        cand = self.write("cand.csv", f"time,x\n0,1\n1,{candidate_value}\n")
        return run(["compare", ref, cand, self.write("tol.json", tolerances)])

    def test_pass(self):
        code, out, _ = self.compare(2, '{"x": [0, 0]}')
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["passed"])

    def test_mismatch(self):
        code, out, _ = self.compare(3, '{"x": [0, 0]}')
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["passed"])

    def test_invalid_inputs(self):
        for text in ('{"x": [0, 0], "x": [1, 1]}', "[1]", "{bad", '{"x": [NaN, 0]}', '{"y": [0, 0]}'):
            with self.subTest(text):
                code, out, err = self.compare(2, text)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("invalid comparison input", err)

    def test_missing_file(self):
        code, _, _ = run(["compare", "nope.csv", "nope2.csv", "nope.json"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
