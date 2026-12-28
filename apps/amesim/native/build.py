#!/usr/bin/env python3
"""Build a portable arm64 launcher or the two intentionally separate setup disks."""
import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile

SRC = Path(__file__).resolve().parent
REPO = SRC.parents[2]
sys.path.insert(0, str(REPO))
from apps.amesim.setup import APP, ZIP, ZIP_HASH, validate_desk, validate_server
from framework.provision import (ENGINE, LITE, OFFICE_HASH, TEMPLATE, digest, fetch,
                                 office_template, publish, require_hash)

VERSION = "1.0.0"
SETUP = "Install Amesim.app"
MODULES = ("apps/__init__.py", "apps/amesim/__init__.py", "apps/amesim/runtime.py",
           "apps/amesim/recipe.json", "apps/amesim/cli.py", "apps/amesim/adapter.py",
           "apps/amesim/setup.py", "framework/__init__.py", "framework/provision.py",
           "framework/archive.py", "framework/cli.py", "framework/host.py", "framework/dispatch.c",
           "framework/core.py", "framework/recipe.py", "framework/batch.py", "framework/session.py",
           "framework/sikarugir.py")
ENTRY = """from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from framework.cli import main
from apps.amesim import adapter
if sys.argv[1:] not in (["list"], ["doctor", "amesim"], ["amesim", "launch", "--booked"]):
    raise SystemExit(64)
raise SystemExit(main())
"""


def run(*args):
    subprocess.run(args, check=True)


def swift(source, target):
    run("/usr/bin/xcrun", "swiftc", "-target", "arm64-apple-macosx14.0", "-warnings-as-errors",
        "-file-prefix-map", str(REPO) + "=.", "-O", SRC / source, "-o", target)


def fresh(path):
    if os.path.lexists(path):
        raise SystemExit(f"Preserving {path}. Choose a new output directory.")


def sign(bundle):
    run("/usr/bin/codesign", "--sign", "-", "--timestamp=none", bundle)
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", bundle)


def skeleton(path, executable, identifier, **extra):
    target = path / "Contents"
    (target / "MacOS").mkdir(parents=True)
    (target / "Resources").mkdir()
    info = dict(CFBundleName=path.stem, CFBundleDisplayName=path.stem,
                CFBundleIdentifier="local.wmbridge." + identifier, CFBundlePackageType="APPL",
                CFBundleVersion="1", CFBundleShortVersionString=VERSION,
                CFBundleExecutable=executable, CFBundleIconFile="Amesim.icns",
                NSHighResolutionCapable=True, LSMinimumSystemVersion="14.0", **extra)
    (target / "Info.plist").write_bytes(plistlib.dumps(info))
    return target / "Resources", target / "MacOS" / executable


def launcher(folder, work, desk=""):
    app = folder / APP
    resources, exe = skeleton(app, "amesim-mac", "amesim-shortcut",
                              **({"WMBDeskURL": validate_desk(desk)} if desk else {}))
    bridge = resources / "bridge"
    for src in MODULES:
        path = REPO / src
        if path.is_symlink() or not path.is_file() or REPO not in path.resolve().parents:
            raise SystemExit("Invalid payload path " + src)
        dest = bridge / src
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    (bridge / "entry.py").write_text(ENTRY)
    swift("main.swift", exe)
    swift("icon.swift", work / "draw")
    run(work / "draw", work / "Amesim.iconset")
    run("/usr/bin/iconutil", "-c", "icns", work / "Amesim.iconset", "-o", resources / "Amesim.icns")
    sign(app)
    run(exe, "--package-check")
    return app


def install_app(folder, work, defaults):
    app = folder / SETUP
    resources, exe = skeleton(app, "setup", "amesim-setup")
    payload = launcher(app / "Contents/Helpers", work)
    shutil.copyfile(payload / "Contents/Resources/Amesim.icns", resources / "Amesim.icns")
    shutil.copyfile(SRC / "worker.py", resources / "worker.py")
    if defaults:
        (resources / "OrgDefaults.plist").write_bytes(plistlib.dumps(defaults))
    swift("setup.swift", exe)
    sign(app)
    run(exe, "--check")


def authorized_media(folder, source, cache):
    require_hash(source, ZIP_HASH)
    cache.mkdir(parents=True, exist_ok=True)
    folder.mkdir()
    original = fetch(TEMPLATE, cache)
    engine = fetch(ENGINE, cache)
    if not os.path.lexists(cache / LITE):
        office_template(original, cache / LITE)
    require_hash(cache / LITE, OFFICE_HASH)
    for path in (engine, cache / LITE, source):
        # A separate file avoids inheriting local ACLs or resource forks from the Mac.
        shutil.copyfile(path, folder / (ZIP if path == source else path.name))


def build(args):
    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=True)
    if args.offline and (out.resolve() == REPO or REPO in out.resolve().parents):
        raise SystemExit("Place offline media outside the checkout.")
    with tempfile.TemporaryDirectory(prefix=".build-", dir=out) as tmp:
        work = Path(tmp)
        if args.launcher:
            fresh(out / APP)
            publish(launcher(work, work, os.getenv("WMB_DESK_URL", "")), out / APP)
            print(out / APP)
            return
        kind = "Offline" if args.offline else "Setup"
        filename = f"Amesim-2604-Mac-{kind}-{VERSION}.dmg"
        target = out / filename
        checksum = out / (filename + ".sha256")
        fresh(target)
        fresh(checksum)
        folder = work / "disk"
        folder.mkdir()
        defaults = {}
        if args.offline:
            defaults = {"desk": validate_desk(os.environ.get("WMB_DESK_URL", "")),
                        "server": validate_server(os.environ.get("WMB_SERVER", ""))}
        install_app(folder, work, defaults)
        if args.offline:
            authorized_media(folder / "Media", args.offline.absolute(), args.cache.absolute())
        for file in ("START-HERE.md", "NOTICES.md"):
            shutil.copyfile(SRC.parent / file, folder / (file[:-3] + ".txt"))
        dmg = work / filename
        run("/usr/bin/hdiutil", "create", "-quiet", "-format", "UDZO", "-imagekey", "zlib-level=2",
            "-fs", "HFS+", "-volname", "Amesim 2604 " + kind, "-srcfolder", folder, dmg)
        run("/usr/bin/hdiutil", "verify", "-quiet", dmg)
        fingerprint = digest(dmg)
        publish(dmg, target)
        with checksum.open("x") as f:
            f.write(f"{fingerprint}  {filename}\n")
        print(target, target.stat().st_size, "bytes", fingerprint)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, nargs="?", default=REPO / "dist")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--launcher", action="store_true", help="build the Finder launcher only")
    mode.add_argument("--offline", type=Path, metavar="AUTHORIZED.zip", help="internal use with licensed media")
    parser.add_argument("--cache", type=Path, default=Path.home() / "Library/Caches/WindowsToMacBridge/runtime")
    build(parser.parse_args())
