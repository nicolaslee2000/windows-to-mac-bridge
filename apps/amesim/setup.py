"""Fresh per-user install. Setup has no booking, checkout or automatic consent path."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

from apps.amesim.runtime import InstallWarning, Pilot, validate_server
from framework import provision
from framework.core import BridgeError, atomic_bytes
from framework.provision import ENGINE, LITE, OFFICE_HASH, SOURCES, require_hash

ZIP = "Simcenter_Amesim_v2604.zip"
ZIP_HASH = "ba340eb44ed658397d3ab75813685e9adb8c7a886adb5d845d0340d933bacf67"
APP = "amesim-mac.app"
STATE = "setup-2604-v1.json"
STEPS = ("runtime", "display", "media", "initialize", "install", "review", "verify", "complete")


def validate_desk(value):
    error = BridgeError("Use the approved HTTPS License Desk page without credentials, query or fragment.")
    if not isinstance(value, str) or not re.fullmatch(r"https://[A-Za-z0-9._~:/%-]+", value):
        raise error
    try:
        url = urlsplit(value)
        if not url.hostname or url.port == 0 or "%" in url.netloc:
            raise error
        validate_server("1@" + url.hostname)
    except (ValueError, BridgeError):
        raise error from None
    return value


def check_media(zip_path, offline):
    require_hash(zip_path, ZIP_HASH)
    if offline:
        require_hash(zip_path.parent / ENGINE, SOURCES[ENGINE][1])
        require_hash(zip_path.parent / LITE, OFFICE_HASH)


def prerequisites():
    for command, tip in ((["/usr/bin/xcrun", "--find", "clang"], "Install Apple Command Line Tools."),
                         (["/usr/bin/arch", "-x86_64", "/usr/bin/true"], "Ask IT to prepare Rosetta.")):
        if subprocess.run(command, capture_output=True).returncode:
            raise BridgeError(tip)


class Installer:
    def __init__(self, home, launcher, send, ask):
        self.home = Path(home)
        self.pilot = Pilot(home)
        self.data = self.pilot.mac.data
        self.source = launcher
        self.dest = self.home / "Applications" / APP
        self.state = self.data / STATE
        self.send, self.ask = send, ask

    def _record(self, step, warning=None):
        value = {"step": step}
        if warning:
            value["warning"] = str(warning)
        atomic_bytes(self.state, json.dumps(value).encode())
        return value

    def resume(self):
        if any(p.is_symlink() for p in (self.home / "Applications", self.data.parent, self.data,
                                        self.state, self.pilot.session.wrapper)):
            raise BridgeError("Setup found a linked destination. No installation was started.")
        if os.path.lexists(self.dest):
            raise BridgeError("amesim-mac already exists. Open it in your Applications folder. "
                              "Setup will not replace a working installation.")
        if not self.state.exists():
            if any(os.path.lexists(p) for p in (self.pilot.session.wrapper, self.pilot.server_file,
                    self.data / "desk.txt", self.data / "host", self.data / "Models")):
                raise BridgeError("Existing installation or settings found. Keep them intact and ask the maintainer.")
            return {"step": "runtime"}
        current = json.loads(self.state.read_text())
        if not isinstance(current, dict) or current.get("step") not in STEPS or current["step"] == "complete":
            raise BridgeError("An existing setup needs review. No files replaced.")
        if current["step"] != "runtime":
            self.pilot.session._check(self.pilot.session.recipe.program, [], {})
            self.pilot.session.idle()
        return current

    def run(self, media, offline, server, desk):
        validate_server(server)
        validate_desk(desk)
        prerequisites()
        self.resume()
        self.data.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.data / "setup.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise BridgeError("Another setup is already running.") from None
            self._steps(media, offline, server, desk)
        finally:
            os.close(fd)

    def _steps(self, media, offline, server, desk):
        p = self.pilot
        current = self.resume()
        if current["step"] in ("runtime", "display", "media"):
            if shutil.disk_usage(self.data).free < 38 * 1024**3:
                raise BridgeError("Make at least 38 GiB available in addition to the selected installer.")
            self.send("Checking the original Siemens ZIP and runtime files")
            check_media(media, offline)
        if current["step"] == "runtime":
            self.send("Preparing a private Windows environment")
            with tempfile.TemporaryDirectory(dir=self.data) as work:
                cache = media.parent if offline else Path(work)
                if not offline:
                    self.send("Downloading and checking the approved Sikarugir releases")
                    for name in SOURCES:
                        provision.fetch(name, cache)
                self.send("Starting Wine and checking Windows system files")
                provision.provision(p.session, cache, offline=offline)
            current = self._record("display")
        if current["step"] == "display":
            self.send("Checking Retina display settings")
            p.retina()
            current = self._record("media")
        if current["step"] == "media":
            self.send("Unpacking Simcenter Amesim 2604")
            p.stage(media)
            current = self._record("initialize")
        if current["step"] == "initialize":
            if not self.ask("initialize", "Choose your privacy preferences in Siemens Install. "
                            "When you reach its main screen, exit Siemens Install to continue here. "
                            "Leave product installation to the next step."):
                raise BridgeError("Setup paused. Reopen this installer to continue.")
            self.send("Waiting for you to finish Siemens Install initialization")
            p.setup()
            current = self._record("install")
        if current["step"] == "install":
            def accept(text):
                accepted = self.ask("terms", text)
                if accepted:
                    self.send("Installing Amesim and its compiler")
                return accepted
            try:
                p.install(confirm=accept)
            except InstallWarning as warning:
                current = self._record("review", warning.log)
            else:
                current = self._record("verify")
        if current["step"] == "review":
            log = Path(current["warning"])
            runs = p.mac.drive / "Bridge/runs"
            if (log.parent.parent != runs or log.name != "output.txt" or log.is_symlink()
                    or not log.is_file() or log.resolve() != log):
                raise BridgeError("The installer warning log needs manual inspection.")
            if not self.ask("warning", str(log)):
                raise BridgeError("Setup paused for review. Reopen this installer to continue.")
            current = self._record("verify")
        if current["step"] != "verify":
            raise BridgeError("Unexpected installation state.")
        self.send("Verifying all 88 components with Siemens Install")
        p.verify()
        self.send("Testing the bundled compiler and Python")
        p.probe()
        self.send("Installing the Finder launcher and example model")
        self.finish(server, desk)
        self._record("complete")

    def finish(self, server, desk):
        validate_server(server)
        validate_desk(desk)
        if os.path.lexists(self.dest) or self.source.is_symlink() or not self.source.is_dir():
            raise BridgeError("Check the original launcher and the existing destination.")
        model = self.pilot.ame / "demo/Tutorials/win64/SimpleMassSpring.ame"
        folder = self.pilot.models()
        target = folder / "SpringDemo.ame"
        if not os.path.lexists(target) and model.is_file():
            with model.open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        with tempfile.TemporaryDirectory(dir=self.dest.parent) as tmp:
            copy = Path(tmp) / APP
            shutil.copytree(self.source, copy, symlinks=True)
            subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(copy)], check=True)
            self.pilot.server(server)
            atomic_bytes(self.data / "desk.txt", (desk + "\n").encode())
            provision.publish(copy, self.dest)
