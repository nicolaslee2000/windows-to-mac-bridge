# apps/amesim/test_runtime.py
import os
import stat
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from apps.amesim.runtime import Pilot, validate_server
from framework.core import BridgeError

ADDRESS = "27000@lic-7.example.invalid"


def fake_result(path, code=0, text=""):
    result = Mock(path=Path(path), exit_code=code, log_path=Path(path) / "run.log")
    result.ok.return_value = code == 0
    result.tail.return_value = text
    return result


class PilotCase(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()  # resolved: /var is a link on macOS
        self.pilot = Pilot(self.home)
        self.mac = self.pilot.mac
        for path in (self.mac.drive, self.mac.data):
            self.assertTrue(path.resolve().is_relative_to(self.home), "paths must stay in temp home")
        self.mac.drive.mkdir(parents=True)
        self.other = self.home / "elsewhere"
        self.other.mkdir()
        self.batch = patch("apps.amesim.runtime.run_batch").start()
        patch.object(self.pilot.session, "_check").start()
        patch.object(self.pilot.session, "idle").start()
        self.addCleanup(patch.stopall)

    def save_server(self, text=ADDRESS + "\n"):
        self.mac.data.mkdir(parents=True, exist_ok=True)
        self.pilot.server_file.write_text(text)

    def stub_install(self):
        exe = self.pilot.ame / "win64/AMESim.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()

    def run_quiet(self, func, *args):
        out = StringIO()
        with redirect_stdout(out):
            result = func(*args)
        return result, out.getvalue()


class ModelsLinkTests(PilotCase):
    def test_creates_private_folder_and_link(self):
        folder = self.pilot.models()
        link = self.mac.drive / "Models"
        self.assertEqual(folder, self.mac.data / "Models")
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.readlink(), folder)
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode) & 0o077, 0)

    def test_idempotent(self):
        first = self.pilot.models()
        link = self.mac.drive / "Models"
        inode = os.lstat(link).st_ino
        self.assertEqual(self.pilot.models(), first)
        self.assertEqual(os.lstat(link).st_ino, inode)
        self.assertEqual(link.readlink(), first)

    def test_keeps_unexpected_symlink(self):
        link = self.mac.drive / "Models"
        link.symlink_to(self.other, target_is_directory=True)
        with self.assertRaises(BridgeError):
            self.pilot.models()
        self.assertEqual(link.readlink(), self.other)
        self.assertEqual(list(self.other.iterdir()), [])

    def test_keeps_adjacent_real_folder(self):
        real = self.mac.drive / "Models"
        real.mkdir()
        (real / "mine.ame").write_text("data")
        with self.assertRaises(BridgeError):
            self.pilot.models()
        self.assertFalse(real.is_symlink())
        self.assertEqual((real / "mine.ame").read_text(), "data")

    def test_refuses_linked_data_folder(self):
        self.mac.data.parent.mkdir(parents=True, exist_ok=True)
        self.mac.data.symlink_to(self.other, target_is_directory=True)
        with self.assertRaises(BridgeError):
            self.pilot.models()
        self.assertEqual(list(self.other.iterdir()), [])
        self.assertFalse((self.mac.drive / "Models").exists())

    def test_refuses_linked_models_folder(self):
        self.mac.data.mkdir(parents=True)
        (self.mac.data / "Models").symlink_to(self.other, target_is_directory=True)
        with self.assertRaises(BridgeError):
            self.pilot.models()
        self.assertEqual(list(self.other.iterdir()), [])


class EndpointTests(PilotCase):
    def test_accepts_plain_endpoints(self):
        for value in ("1@h", "65535@a.b", ADDRESS, "27000@node-1.example.invalid"):
            with self.subTest(value):
                self.assertEqual(validate_server(value), value)

    def test_rejects_malicious_or_malformed(self):
        bad = ["27000@host;calc", "27000@host&whoami", "27000@host|x", "27000@host%PATH%",
               '27000@host"', "27000@host\n", "27000@host\r\nset X=1", "27000 @host", " 27000@host",
               "27000@host name", "27000@^host", "27000@$(id)", "27000@`id`", "27000@host/../x",
               "0@host", "65536@host", "-1@host", "+1@host", "1e3@host", "123456@host",
               "２７０００@host", "27000@höst", "27000@-host", "27000@host-", "27000@a..b",
               "27000@host.", "27000@.host", "27000@" + "a" * 64, "27000@", "@host", "host", "",
               "a@host", "27000@host@other", None, 27000, b"27000@host", ["27000@host"]]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(BridgeError):
                validate_server(value)

    def test_save_rejects_bad_value_without_writing(self):
        with self.assertRaises(BridgeError):
            self.pilot.server("27000@host;calc")
        self.assertFalse(self.pilot.server_file.exists())

    def test_save_refuses_linked_data_folder(self):
        self.mac.data.parent.mkdir(parents=True, exist_ok=True)
        self.mac.data.symlink_to(self.other, target_is_directory=True)
        with self.assertRaises(BridgeError):
            self.pilot.server(ADDRESS)
        self.assertEqual(list(self.other.iterdir()), [])


class PrivacyTests(PilotCase):
    def test_save_is_local_silent_and_makes_no_booking(self):
        _, text = self.run_quiet(self.pilot.server, ADDRESS)
        self.assertEqual(self.pilot.server_file.read_text(), ADDRESS + "\n")
        self.assertEqual(stat.S_IMODE(self.mac.data.stat().st_mode) & 0o077, 0)
        self.assertNotIn(ADDRESS, text)
        self.assertNotIn("lic-7", text)
        self.batch.assert_not_called()

    def test_doctor_hides_server(self):
        self.save_server()
        with patch.object(self.pilot.host, "status", return_value="stock"):
            lines = list(self.pilot.doctor())
        self.assertNotIn("lic-7", "\n".join(lines))

    def test_server_only_passed_as_input(self):
        self.save_server()
        self.stub_install()
        self.batch.return_value = fake_result(self.home / "run")
        _, text = self.run_quiet(self.pilot._licensed, "client", ["echo hi"])
        args, kwargs = self.batch.call_args
        self.assertEqual(kwargs["inputs"], (ADDRESS + "\r\n").encode("ascii"))
        self.assertIn('set "PYTHONDONTWRITEBYTECODE=1"', args[2])
        visible = repr(args[1:]) + repr({k: v for k, v in kwargs.items() if k != "inputs"})
        for secret in (ADDRESS, "lic-7", "27000"):
            self.assertNotIn(secret, visible)
            self.assertNotIn(secret, text)

    def test_stored_bad_endpoint_never_reaches_wrapper(self):
        self.stub_install()
        for text in ("27000@host&calc\n", "junk\n", "\n"):
            with self.subTest(text):
                self.save_server(text)
                with self.assertRaises(BridgeError):
                    self.pilot._licensed("client", ["echo hi"])
        self.batch.assert_not_called()

    def test_linked_server_file_is_refused(self):
        self.stub_install()
        self.mac.data.mkdir(parents=True)
        target = self.other / "server.txt"
        target.write_text(ADDRESS + "\n")
        self.pilot.server_file.symlink_to(target)
        with self.assertRaises(BridgeError):
            self.pilot._licensed("client", ["echo hi"])
        self.batch.assert_not_called()


class NoBookingTests(PilotCase):
    def test_launch_without_server(self):
        self.stub_install()
        with patch.object(self.pilot, "models", return_value=self.other):
            with self.assertRaises(BridgeError):
                self.run_quiet(self.pilot.launch)
        self.batch.assert_not_called()

    def test_server_without_install(self):
        self.save_server()
        with self.assertRaises(BridgeError):
            self.pilot._licensed("client", ["echo hi"])
        self.batch.assert_not_called()


class ProbeTests(PilotCase):
    def probe(self, code, text):
        self.batch.return_value = fake_result(self.home / "run", code, text)
        return self.run_quiet(self.pilot.probe)

    def test_passes_only_with_both_markers_and_success(self):
        self.probe(0, "compiler-ok\npython-ok\n")
        args, kwargs = self.batch.call_args
        self.assertNotIn("inputs", kwargs)
        self.assertNotIn("SPLM_LICENSE_SERVER", "\n".join(args[2]))

    def test_not_a_false_positive(self):
        outputs = {"empty": (0, ""), "compiler only": (0, "compiler-ok"),
                   "python only": (0, "python-ok"), "failed exit": (13, "compiler-ok python-ok"),
                   "garbage": (0, "gcc: command not found")}
        for name, (code, text) in outputs.items():
            with self.subTest(name), self.assertRaises(BridgeError):
                self.probe(code, text)


class InstallTests(PilotCase):
    def ready(self):
        (self.pilot.media).mkdir(parents=True)
        (self.pilot.media / "setup64.exe").touch()
        terms = self.pilot.sip / "legal/eula.txt"
        terms.parent.mkdir(parents=True)
        terms.write_text("terms")

    def attempt(self, answer="yes", tty=True):
        fake_sys = SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: tty))
        with patch("apps.amesim.runtime.sys", fake_sys), \
                patch("apps.amesim.runtime.shutil.disk_usage", return_value=SimpleNamespace(free=10**13)), \
                patch("builtins.input", return_value=answer) as ask:
            try:
                self.run_quiet(self.pilot.install)
            finally:
                self.asked = ask.called

    def test_refuses_existing_target(self):
        self.ready()
        self.pilot.target.mkdir(parents=True)
        (self.pilot.target / "keep.txt").write_text("x")
        with self.assertRaises(BridgeError):
            self.attempt()
        self.assertFalse(self.asked)
        self.assertEqual((self.pilot.target / "keep.txt").read_text(), "x")
        self.batch.assert_not_called()

    def test_refuses_linked_target_or_parent(self):
        self.ready()
        parent = self.pilot.target.parent
        parent.symlink_to(self.other, target_is_directory=True)
        with self.assertRaises(BridgeError):
            self.attempt()
        parent.unlink()
        parent.mkdir()
        self.pilot.target.symlink_to(self.other, target_is_directory=True)
        with self.assertRaises(BridgeError):
            self.attempt()
        self.assertEqual(list(self.other.iterdir()), [])
        self.batch.assert_not_called()

    def test_decline_installs_nothing(self):
        self.ready()
        for answer in ("", "no", "y", "YES", " yes", "yes "):
            with self.subTest(answer), self.assertRaises(BridgeError):
                self.attempt(answer)
        self.batch.assert_not_called()
        self.assertFalse(self.pilot.target.exists())

    def test_requires_interactive_terminal(self):
        self.ready()
        with self.assertRaises(BridgeError):
            self.attempt(tty=False)
        self.assertFalse(self.asked)
        self.batch.assert_not_called()

    def test_requires_staged_media(self):
        with self.assertRaises(BridgeError):
            self.attempt()
        self.batch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
