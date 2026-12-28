"""Command line for the Amesim pilot tool."""
import argparse
import json
import sys
from pathlib import Path

from framework.core import BridgeError

REQUIRED = ("setup64.exe", "installation_manual.pdf", "_msidata/releaseList.xml.gz")


def _server(text):
    port, _, host = text.partition("@")
    ok = len(port) <= 5 and port.isascii() and port.isdigit() and 0 < int(port) < 65536
    if not (ok and host and host.isprintable() and not any(c.isspace() or c == "@" for c in host)):
        raise argparse.ArgumentTypeError("server must look like PORT@HOST")
    return text


def _parser():
    parser = argparse.ArgumentParser(prog="wmb amesim", description="Amesim pilot tool.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("inspect", help="check a vendor ZIP without unpacking it").add_argument("target", type=Path)
    sub.add_parser("stage", help="extract a verified 2604 ZIP into the wrapper").add_argument("target", type=Path)
    for name, text in (("setup", "start the official graphical installer"),
                       ("install", "show the agreement and install"),
                       ("verify", "check the installation"),
                       ("retina", "enable and verify 2x scaling for this wrapper"),
                       ("probe", "compile and run an offline GCC and Python test")):
        sub.add_parser(name, help=text)
    for name in ("launch", "smoke", "examples"):
        sub.add_parser(name, help=f"{name} on a booked session").add_argument(
            "--booked", action="store_true", required=True, help="confirm the session is booked")
    sub.add_parser("server", help="set the license server").add_argument(
        "target", type=_server, metavar="PORT@HOST")
    sub.add_parser("reference-kit", help="package the two checks for an approved Windows host").add_argument(
        "target", type=Path, metavar="NEW.zip")
    cmp = sub.add_parser("compare", help="compare two result files")
    cmp.add_argument("reference", type=Path)
    cmp.add_argument("candidate", type=Path)
    cmp.add_argument("tolerances", type=Path, help="JSON file mapping each signal to [atol, rtol]")
    return parser


def _inspect(path):
    from framework import archive
    infos = archive.inventory(path)
    names = {i.orig_filename for i in infos if not i.orig_filename.endswith("/")}
    print(f"Entries: {len(infos)}")
    print(f"Unpacked bytes: {sum(i.file_size for i in infos)}")
    missing = [n for n in REQUIRED if n not in names]
    if missing:
        print("amesim: missing required files: " + ", ".join(missing), file=sys.stderr)
        return 1
    print("All required files are present.")
    return 0


def _pairs(pairs):
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key in tolerances file")
    return dict(pairs)


def _bad_constant(text):
    raise ValueError(f"unsupported number {text}")


def _compare(ns):
    from apps.amesim import compare
    try:
        with open(ns.tolerances, encoding="utf-8") as fh:
            tolerances = json.load(fh, object_pairs_hook=_pairs, parse_constant=_bad_constant)
        if not isinstance(tolerances, dict):
            raise ValueError("tolerances file must hold a JSON object")
        result = compare.compare(ns.reference, ns.candidate, tolerances)
    except (ValueError, OSError, RecursionError) as exc:
        print(f"amesim: invalid comparison input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["passed"] else 1


def _kit(target):
    """Export only project code and instructions. No local settings or results."""
    import io
    import zipfile
    if target.suffix.lower() != ".zip":
        raise BridgeError("Use a new ZIP path for the reference kit.")
    folder = Path(__file__).parent
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for src, dst in (("WINDOWS.md", "README.md"), ("solver_trial.py", "spring/solver_trial.py"),
                         ("examples.py", "libraries/examples.py")):
            path = folder / src
            if path.is_symlink() or not path.is_file():
                raise BridgeError(f"Missing or linked kit source {src}.")
            archive.writestr(zipfile.ZipInfo(dst), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    try:
        with target.open("xb") as out:
            out.write(buf.getvalue())
    except FileExistsError as exc:
        raise BridgeError("The destination exists. Choose a new ZIP path.") from exc
    print(target)
    return 0


def _run(ns, home):
    from apps.amesim.runtime import Pilot
    pilot = Pilot(home)
    args = [ns.target] if hasattr(ns, "target") else []
    result = getattr(pilot, ns.command)(*args)
    if ns.command == "stage":
        print(result)


def main(argv, home):
    ns = _parser().parse_args(argv)
    try:
        if ns.command == "inspect":
            return _inspect(ns.target)
        if ns.command == "compare":
            return _compare(ns)
        if ns.command == "reference-kit":
            return _kit(ns.target)
        _run(ns, home)
        return 0
    except BridgeError as exc:
        print(f"amesim: {exc}", file=sys.stderr)
        return 1
