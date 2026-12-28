"""Amesim 2604 client in its own Sikarugir wrapper."""
from pathlib import Path
import re
import shutil
import sys

from framework import archive
from framework.batch import run_batch
from framework.core import BridgeError, atomic_bytes
from framework.host import Host
from framework.recipe import load_recipe
from framework.session import Session

RECIPE = load_recipe(Path(__file__).resolve().parents[2], "amesim")
OPTIONS = {"Symlinks In User Folder": False, "D3DMETAL": False, "DXVK": False,
           "METAL_HUD": False, "Debug Mode": False, "WINEDEBUG": "-all,err+all"}
JAVA = {"JAVA_TOOL_OPTIONS": "-Dsun.java2d.d3d=false -Dsun.java2d.noddraw=true -Dsun.java2d.opengl=false"}
ROOT = r"C:\Siemens\AME2604"
AME = ROOT + r"\Amesim"
BASE = [rf'set "SIMCENTER_ROOT={ROOT}"', rf'set "AME={AME}"',
        r'set "PATH=%AME%;%AME%\win32;%AME%\win64;%PATH%"',
        r'set "PYTHONPATH=%AME%\win64"', r'set "PYTHONNOUSERSITE=1"',
        r'set "PYTHONDONTWRITEBYTECODE=1"']
JRE = (r'JRE\bin\java.exe -Xmx1024m -cp ".;.\java\*;.\data;.\java;.\bin" '
       'com.mentor.install.controlpanel.Install ')
SERVER = re.compile(r"([0-9]{1,5})@([A-Za-z0-9][A-Za-z0-9.-]{0,251})")
PRODUCT_COUNT = 88  # Full 2604 installation, SIP 9.0-014 in English.


def verified_products(text):
    """Require one success per product in a complete batch verification."""
    header = f"VERIFYING: {ROOT} - Product: "
    started = ended = pending = False
    names = set()
    error = BridgeError("Incomplete or unexpected Siemens verification. Inspect the private log.")
    for raw in text.splitlines():
        line = raw.strip()
        if line == "Message: Running Verify in batch mode.":
            if started:
                raise error
            started = True
        elif line.startswith("VERIFYING:"):
            name = line[len(header):].strip()
            if (not started or ended or pending or not line.startswith(header)
                    or not name or name in names):
                raise error
            names.add(name)
            pending = True
        elif line == "PASSED":
            if not pending:
                raise error
            pending = False
        elif line == "Message: End batch Verify mode":
            if not started or ended or pending:
                raise error
            ended = True
        elif re.search(r"\b(?:FAIL(?:ED|URE)?|ERRORS?|SKIPPED)\b", line, re.I):
            raise error
    if not ended or len(names) != PRODUCT_COUNT:
        raise error
    return len(names)


def validate_server(value):
    match = SERVER.fullmatch(value) if isinstance(value, str) else None
    if not match or not 1 <= int(match[1]) <= 65535 or any(
            not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
            for label in match[2].split(".")):
        raise BridgeError("Use one port@hostname from your floating license administrator.")
    return value


class InstallWarning(BridgeError):
    def __init__(self, path):
        self.log = path
        super().__init__("Installer exited 3. Inspect the script warnings, then run "
                         "./wmb amesim verify and ./wmb amesim probe before any launch.")


class Pilot:
    def __init__(self, home):
        self.session = Session(RECIPE, home)
        self.mac = self.session.runtime
        self.host = Host(self.mac.contents, self.mac.data, RECIPE.name, "local.wmbridge.amesim2604",
                         tuple(RECIPE.roles))
        self.media = self.mac.drive / "AmesimSetup"
        self.sip = self.mac.drive / "Program Files/Siemens/Install"
        self.target = self.mac.drive / "Siemens/AME2604"
        self.ame = self.target / "Amesim"
        self.server_file = self.mac.data / "server.txt"

    def doctor(self):
        yield f"macOS host: {self.host.status()}"
        for label, item in (("setup", self.media / "setup64.exe"), ("Siemens Install", self.sip / "Install.exe"),
                            ("Amesim", self.ame / "win64/AMESim.exe"), ("startup", self.ame / "AMESim.bat"),
                            ("GCC", self.ame / "sys/mingw64/bin/gcc.exe"),
                            ("Python", self.ame / "sys/python/win64/python.exe")):
            yield f"{label}: {'present' if item.is_file() else 'missing'}"
        yield "license server: " + ("configured locally" if self.server_file.is_file() else "unset")
        yield "Booking and checkout require separate verification in License Desk."

    def stage(self, source):
        self.session._check(RECIPE.program, [], OPTIONS)
        self.session.idle()
        entries = {item.filename for item in archive.inventory(source)}
        if not {"setup64.exe", "installation_manual.pdf", "_msidata/releaseList.xml.gz",
                "_msidata/Simcenter Amesim 2604/releaseContent.xml.gz"} <= entries:
            raise BridgeError("Expected the original 2604 installation ZIP with its top-level setup64.exe.")
        return archive.extract(source, self.media)

    def setup(self):
        self.session._check("/AmesimSetup/setup64.exe", [], OPTIONS)
        self.session.idle()
        if self.host.status() == "stock":
            self.host.install()
        if self.host.status() != "installed":
            raise BridgeError("Inspect changes to the private Wine loader before installing.")
        print("Initialize Siemens Install, review privacy preferences and exit at the main screen.")
        p = self.session.run("/AmesimSetup/setup64.exe", [], OPTIONS, JAVA)
        if p.wait() or not (self.sip / "Install.exe").is_file():
            raise BridgeError("Siemens Install initialization failed. Check the private run log.")

    def _installer(self, action, inputs=None):
        # Siemens Install 9.0-014 starts a second console under Wine. Launch the same
        # bundled runtime and entry point in the current console to preserve stdin.
        commands = [r'cd /d "C:\Program Files\Siemens\Install" || exit /b 1',
                    r'set "MSI_SOURCE_DIR=C:\AmesimSetup"', r'set "MSI_START_DIR=C:\AmesimSetup"',
                    rf'set "MSI_TARGET_DIR={ROOT}"', JRE + action, 'exit /b %ERRORLEVEL%']
        if not (self.sip / "JRE/bin/java.exe").is_file():
            raise BridgeError("Run ./wmb amesim setup to initialize Siemens Install first.")
        result = run_batch(self.session, "sip", commands, OPTIONS, inputs=inputs, env=JAVA)
        print(f"Siemens Install exit {result.exit_code}. Local log at {result.path / 'output.txt'}")
        return result

    def install(self, confirm=None):
        """Show the actual Siemens terms to a person in Terminal or the native setup app."""
        if self.target.exists() or self.target.is_symlink() or self.target.parent.is_symlink():
            raise BridgeError("A fresh installation requires an absent target under C:\\Siemens.")
        if not (self.media / "setup64.exe").is_file():
            raise BridgeError("Stage the original 2604 media first.")
        if shutil.disk_usage(self.mac.drive).free < 24 * 1024**3:
            raise BridgeError("Make at least 24 GiB available for this installation and its temporary files.")
        terms = self.sip / "legal/eula.txt"
        if terms.is_symlink() or not terms.is_file():
            raise BridgeError("Siemens terms are missing. Check the original installer.")
        text = terms.read_text(encoding="utf-8-sig").strip()
        if not text:
            raise BridgeError("The installer returned empty terms.")
        if confirm is None:
            if not sys.stdin.isatty():
                raise BridgeError("Review the license agreement in an interactive terminal.")
            print(text)
            approved = input("Do you agree to these terms and want to install 2604? Type yes to proceed. ") == "yes"
        else:
            approved = confirm(text) is True
        if not approved:
            raise BridgeError("Installation canceled.")
        # A companion installer writes a temporary status log directly under C:\Temp.
        temp = self.mac.drive / "Temp"
        if temp.is_symlink() or (temp.exists() and not temp.is_dir()):
            raise BridgeError("Unexpected C:\\Temp path.")
        temp.mkdir(mode=0o700, exist_ok=True)
        result = self._installer(r"-batchall -src C:\AmesimSetup -tgt " + ROOT, b"D\r\nyes\r\n")
        if result.exit_code == 3 and (self.ame / "AMESim.bat").is_file():
            raise InstallWarning(result.path / "output.txt")
        if not result.ok() or not (self.ame / "AMESim.bat").is_file():
            raise BridgeError("Inspect the installer log before attempting another install.")
        print("Check the log for script warnings and run ./wmb amesim verify.")

    def verify(self):
        if not (self.ame / "AMESim.bat").is_file():
            raise BridgeError("No 2604 installation was found at the expected target.")
        result = self._installer("-batchverify " + ROOT)
        if not result.ok():
            raise BridgeError("Siemens verification exited with an error. Inspect its log.")
        log = result.path / "output.txt"
        if log.is_symlink() or not log.is_file():
            raise BridgeError("Verification log is missing or linked.")
        count = verified_products(log.read_text(encoding="cp1252", errors="replace"))
        print(f"Siemens verified all {count} products in the full 2604 installation.")

    def server(self, value):
        value = validate_server(value)
        if self.mac.data.is_symlink():
            raise BridgeError("Unexpected data directory link.")
        self.mac.data.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_bytes(self.server_file, (value + "\n").encode("ascii"))
        print("Saved the server address in your local app settings. No booking was made.")

    def retina(self):
        """Apply and query the measured 2× display configuration inside this prefix."""
        lines = [
            r'reg add "HKCU\Software\Wine\Mac Driver" /v RetinaMode /t REG_SZ /d y /f || exit /b 31',
            r'reg add "HKCU\Control Panel\Desktop" /v LogPixels /t REG_DWORD /d 192 /f || exit /b 32',
            r'reg add "HKCU\Software\Wine\Fonts" /v LogPixels /t REG_DWORD /d 192 /f || exit /b 33',
            r'reg query "HKCU\Software\Wine\Mac Driver" /v RetinaMode || exit /b 34',
            r'reg query "HKCU\Control Panel\Desktop" /v LogPixels || exit /b 35',
            r'reg query "HKCU\Software\Wine\Fonts" /v LogPixels || exit /b 36',
            'exit /b 0',
        ]
        result = run_batch(self.session, "display", lines, OPTIONS)
        text = result.tail(4096)
        if (not result.ok() or not re.search(r"RetinaMode\s+REG_SZ\s+y\b", text, re.I)
                or len(re.findall(r"LogPixels\s+REG_DWORD\s+0x0*c0\b", text, re.I)) != 2):
            raise BridgeError("Retina settings did not verify. See the private display job output.")
        print("Retina display enabled at 192 DPI in the Amesim wrapper.")

    def probe(self):
        lines = BASE + [
            r'call "%AME%\gccvars.bat"',
            r'gcc --version || exit /b 11',
            r'>test.c echo int main^(void^) {return sizeof^(void *^) == 8 ? 0 : 1;}',
            r'gcc test.c -o test.exe || exit /b 12',
            r'test.exe || exit /b 13',
            r'echo compiler-ok',
            r'call "%AME%\python.bat" -c "import struct,sys; print(sys.version); assert struct.calcsize('
            r"'P')==8; print('python-ok')" + '"',
            r'exit /b %ERRORLEVEL%',
        ]
        result = run_batch(self.session, "compiler", lines, OPTIONS)
        text = result.tail(1900)
        print(f"Probe output at {result.path}\n{text}")
        if not result.ok() or not all(mark in text for mark in ("compiler-ok", "python-ok")):
            raise BridgeError("The bundled toolchain did not pass the offline check.")

    def _licensed(self, label, commands, flags=(), files=None):
        """Only for the current user's already confirmed floating-seat window."""
        if self.server_file.is_symlink() or not self.server_file.is_file():
            raise BridgeError("Set the local license server address first with ./wmb amesim server.")
        address = validate_server(self.server_file.read_text().strip())
        if not (self.ame / "win64/AMESim.exe").is_file():
            raise BridgeError("Install and verify Amesim 2604 first.")
        # Read the approved endpoint from ephemeral input. A stale wrapper
        # invocation cannot silently reuse the last launch or checkout.
        lines = BASE + ['set "SPLM_LICENSE_SERVER="', 'set /p "SPLM_LICENSE_SERVER="',
                        'if not defined SPLM_LICENSE_SERVER exit /b 50', *flags, *commands]
        result = run_batch(self.session, label, lines, OPTIONS, inputs=(address + "\r\n").encode("ascii"), files=files)
        print(f"Windows exit {result.exit_code}. Private output at {result.path}")
        if not result.ok():
            raise BridgeError(f"{label} exited with code {result.exit_code}. Check the private log.")
        return result

    def models(self):
        """Keep new work in a private persistent folder outside the replaceable wrapper."""
        self.session._check(RECIPE.program, [], OPTIONS)
        self.session.idle()
        folder = self.mac.data / "Models"
        if self.mac.data.is_symlink() or folder.is_symlink():
            raise BridgeError("Unexpected link at the models destination.")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        link = self.mac.drive / "Models"
        if link.is_symlink() and link.readlink() == folder:
            return folder
        if link.is_symlink() or link.exists():
            raise BridgeError("C:\\Models already exists. Preserved the existing folder.")
        link.symlink_to(folder, target_is_directory=True)
        return folder

    def launch(self):
        print(f"Models folder at {self.models()}", flush=True)
        print("Opening Amesim with the existing reservation. Close Amesim before releasing the seat.", flush=True)
        return self._licensed("client", [r'cd /d C:\Models || exit /b 52',
                                         r'call "%AME%\AMESim.bat"', "exit /b %ERRORLEVEL%"])

    def _trial(self, label, script):
        body = Path(__file__).with_name(script).read_bytes()
        return self._licensed(label, [rf'call "%AME%\python.bat" -u {script}',
                                      "exit /b %ERRORLEVEL%"], files={script: body})

    def _report(self, result, html):
        folder = self.mac.data / "reports" / result.path.name
        if self.mac.data.is_symlink() or folder.parent.is_symlink():
            raise BridgeError("Unexpected link at the reports destination.")
        folder.mkdir(mode=0o700, parents=True)
        for file in [*result.path.glob("*.csv"), result.path / "records.json"]:
            if file.is_symlink() or not file.is_file():
                raise BridgeError("Missing or linked report input.")
            atomic_bytes(folder / file.name, file.read_bytes())
        atomic_bytes(folder / "index.html", html.encode("utf-8"))
        print(f"Results at {folder / 'index.html'}")

    def examples(self):
        from apps.amesim.example_plot import render
        result = self._trial("examples", "examples.py")
        try:
            html = render(result.path)
        except (ValueError, KeyError, TypeError, OSError, ArithmeticError) as exc:
            raise BridgeError(f"Malformed or missing demo output. {exc}") from exc
        self._report(result, html)
        print("Saved and reopened six result sets from four installed examples.")

    def smoke(self):
        from apps.amesim.validation import evaluate, summarize
        from apps.amesim.plot import render

        result = self._trial("smoke", "solver_trial.py")
        try:
            series = evaluate(result.path)
        except (ValueError, OSError, ArithmeticError) as exc:
            raise BridgeError(f"Malformed or missing solver output. {exc}") from exc
        self._report(result, render(series))
        summarize(series)
