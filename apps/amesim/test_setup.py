"""Offline setup checks. No system tools, external downloads or license requests."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from apps.amesim.runtime import InstallWarning
from apps.amesim.setup import APP, Installer, validate_desk
from framework.core import BridgeError

SERVER = "27000@lic.example"
DESK = "https://booking.example/desk"


class SettingsTest(unittest.TestCase):
    def test_requires_an_https_page(self):
        for bad in [None, "", "http://a.b", "https://:99/", "https://a.b/a b",
                    "https://u@a.b", DESK + "?q=hello", DESK + "#id", DESK + "\n",
                    "https://x%2ey/", "https://x:70000", "https://-demo"]:
            with self.subTest(bad=bad), self.assertRaises(BridgeError):
                validate_desk(bad)
        self.assertEqual(validate_desk(DESK), DESK)


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.flow = Installer(self.home, self.home / "source" / APP, Mock(), Mock(return_value=False))
        self.flow.data.mkdir(parents=True)
        self.p = self.flow.pilot

    def test_protect_user_state(self):
        self.assertEqual(self.flow.resume()["step"], "runtime")
        for path in (self.flow.dest, self.p.session.wrapper, self.p.server_file, self.flow.data / "Models"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            with self.assertRaises(BridgeError):
                self.flow.resume()
            path.unlink()

    def test_refuse_dangling_links_and_damaged_state(self):
        self.flow.state.symlink_to(self.home / "other")
        with self.assertRaises(BridgeError):
            self.flow.resume()
        self.flow.state.unlink()
        self.flow._record("unknown")
        with self.assertRaises(BridgeError):
            self.flow.resume()

    def test_license_decline_does_not_run_installer(self):
        p = self.p
        p.media.mkdir(parents=True)
        (p.media / "setup64.exe").touch()
        legal = p.sip / "legal/eula.txt"
        legal.parent.mkdir(parents=True)
        legal.write_text("Test agreement")
        for answer in (False, None, "yes", 1):
            confirm = Mock(return_value=answer)
            with patch.object(p, "_installer") as install, patch("apps.amesim.runtime.shutil.disk_usage") as disk:
                disk.return_value.free = 99 * 1024**3
                with self.assertRaises(BridgeError):
                    p.install(confirm=confirm)
                confirm.assert_called_once_with("Test agreement")
                install.assert_not_called()

    def simulate(self, initial, *, warning=False, verify_error=False):
        flow = self.flow
        flow._record(initial)
        p = self.p
        for key in ("setup", "verify", "probe", "stage", "retina", "install", "server"):
            setattr(p, key, Mock())
        p.session.idle = Mock()
        p.session._check = Mock()
        flow.finish = Mock()
        if warning:
            log = p.mac.drive / "Bridge/runs/sip-test/output.txt"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.touch()
            p.install.side_effect = InstallWarning(log)
        if verify_error:
            p.verify.side_effect = BridgeError("Verification failed")
        with patch("apps.amesim.setup.prerequisites"):
            flow.run(self.home / "unknown.zip", True, SERVER, DESK)

    def test_initialize_waits_for_person(self):
        with self.assertRaisesRegex(BridgeError, "paused"):
            self.simulate("initialize")
        self.p.setup.assert_not_called()
        self.p.install.assert_not_called()
        self.flow.finish.assert_not_called()

    def test_warning_stops_until_reviewed(self):
        with self.assertRaisesRegex(BridgeError, "review"):
            self.simulate("install", warning=True)
        self.p.verify.assert_not_called()
        self.flow.finish.assert_not_called()
        self.assertEqual(self.flow.resume()["step"], "review")

    def test_verification_failure_never_publishes(self):
        with self.assertRaisesRegex(BridgeError, "Verification failed"):
            self.simulate("verify", verify_error=True)
        self.p.probe.assert_not_called()
        self.flow.finish.assert_not_called()
        self.p.server.assert_not_called()

    def test_resume_only_remaining_steps(self):
        self.simulate("verify")
        for op in (self.p.stage, self.p.retina, self.p.setup, self.p.install):
            op.assert_not_called()
        self.p.verify.assert_called_once()
        self.p.probe.assert_called_once()
        self.flow.finish.assert_called_once_with(SERVER, DESK)

    def test_retina_requires_all_three_values(self):
        sample = "RetinaMode   REG_SZ   y\nLogPixels   REG_DWORD   0xc0\n"
        with patch("apps.amesim.runtime.run_batch") as batch, contextlib.redirect_stdout(io.StringIO()):
            result = batch.return_value
            result.ok.return_value = True
            result.tail.return_value = sample
            with self.assertRaises(BridgeError):
                self.p.retina()
            result.tail.return_value = sample + "LogPixels   REG_DWORD   0xc0\n"
            self.p.retina()
            result.ok.return_value = False
            with self.assertRaises(BridgeError):
                self.p.retina()


if __name__ == "__main__":
    unittest.main()
