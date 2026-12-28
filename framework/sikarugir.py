"""Reusable Sikarugir wrapper configuration."""
import plistlib
import re
from pathlib import Path

from framework.core import BridgeError, atomic_bytes, stamp

SWITCHES = ("METAL_HUD", "Debug Mode", "Symlinks In User Folder", "D3DMETAL",
            "DXVK", "WINEMSYNC", "WINEESYNC", "Retina Mode")


class Sikarugir:
    def __init__(self, contents, identifier_prefix, data):
        if not isinstance(identifier_prefix, str) or not identifier_prefix.strip():
            raise BridgeError("A non-empty bundle identifier prefix is required.")
        self.identifier_prefix = identifier_prefix
        self.contents = Path(contents)
        self.prefix = self.contents / "SharedSupport/prefix"
        self.drive = self.prefix / "drive_c"
        self.launcher = self.contents / "MacOS/launcher"
        self.plist = self.contents / "Info.plist"
        self.data = Path(data)

    @staticmethod
    def _edits(program, args, options):
        if (not isinstance(program, str) or not re.fullmatch(r"/[A-Za-z0-9/. ()_-]+\.exe", program)
                or ".." in program or re.search(r"//|/-| -", program)):
            raise BridgeError("Expected an absolute POSIX path to an .exe on the C: drive.")
        if (not isinstance(args, (list, tuple))
                or any(not isinstance(a, str) or not re.fullmatch(r"[-a-zA-Z0-9_:/=.]+", a) for a in args)):
            raise BridgeError("Unexpected character in launch options.")
        if not isinstance(options, dict):
            raise BridgeError("Options must be a dict.")
        edits = {"Program Name and Path": program, "Program Flags": " ".join(args)}
        for key, value in options.items():
            if key == "WINEDEBUG":
                if not isinstance(value, str) or not re.fullmatch(r"[-+,a-zA-Z0-9_]*", value):
                    raise BridgeError("Invalid WINEDEBUG value.")
            elif key not in SWITCHES or type(value) is not bool:
                raise BridgeError(f"Unsupported option {key!r}.")
            edits[key] = value
        return edits

    def configure(self, program, args=(), options=None):
        """Update only changed keys; returns the changed key names."""
        edits = self._edits(program, args, {} if options is None else options)
        if self.plist.is_symlink() or not self.plist.is_file():
            raise BridgeError("Info.plist must be a regular file, not a symlink.")
        try:
            data = self.plist.read_bytes()
            config = plistlib.loads(data)
        except Exception as exc:
            raise BridgeError(f"Unreadable Info.plist: {exc}") from exc
        ident = config.get("CFBundleIdentifier") if isinstance(config, dict) else None
        if not isinstance(ident, str) or not ident.startswith(self.identifier_prefix):
            raise BridgeError("Unexpected app bundle. Refusing to edit its launch target.")
        changed = {k: v for k, v in edits.items()
                   if k not in config or type(config[k]) is not type(v) or config[k] != v}
        if not changed:
            return []
        backups = self.data / "backups" / "launcher"
        backups.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_bytes(backups / (stamp() + ".plist"), data)
        config.update(changed)
        atomic_bytes(self.plist, plistlib.dumps(config))
        return sorted(changed)
