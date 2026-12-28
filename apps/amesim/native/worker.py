"""Line-based protocol between the native assistant and the bundled installation code."""
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile

RESOURCES = Path(__file__).resolve().parent
LAUNCHER = RESOURCES.parent / "Helpers/amesim-mac.app"
sys.path.insert(0, str(LAUNCHER / "Contents/Resources/bridge"))

from apps.amesim.setup import Installer, ZIP, check_media, prerequisites
from framework.core import BridgeError


def send(kind, text):
    print(json.dumps({"kind": kind, "text": text}), file=sys.__stdout__, flush=True)


def ask(kind, text):
    send(kind, text)
    return sys.stdin.readline().strip() == "accept-" + kind


def main():
    os.umask(0o077)
    if sys.argv[1:] == ["--check"]:
        prerequisites()
        print("Setup dependencies OK")
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "--check-media":
        check_media(Path(sys.argv[2]) / ZIP, True)
        print("Offline media verified")
        return 0
    if sys.argv[1:]:
        return 64
    options = json.loads(sys.stdin.readline())
    home = Path.home()
    setup = Installer(home, LAUNCHER, lambda message: send("progress", message), ask)
    log = None
    try:
        setup.resume()
        setup.data.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", prefix="install-", suffix=".log",
                                         dir=setup.data, delete=False) as log, contextlib.redirect_stdout(log):
            setup.run(Path(options["media"]), (RESOURCES / "OrgDefaults.plist").is_file(),
                      options["server"], options["desk"])
    except Exception as exc:
        msg = str(exc) if isinstance(exc, (BridgeError, OSError, ValueError)) else type(exc).__name__
        if log is not None:
            msg += "\n\nLocal setup log\n" + log.name
        send("error", msg)
        return 1
    send("done", str(setup.dest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
