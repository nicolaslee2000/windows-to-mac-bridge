"""List local recipes and delegate to an explicitly selected adapter."""
import importlib
import sys
from pathlib import Path

from framework.core import BridgeError
from framework.recipe import load_recipe
from framework.session import Session

USAGE = """usage: wmb COMMAND
  list             show local recipes (version and name)
  doctor SLUG      read-only wrapper, launcher and application checks
  SLUG --help      show commands implemented by an adapter"""


def _list(root):
    for path in sorted(Path(root).glob("apps/*/recipe.json")):
        recipe = load_recipe(root, path.parent.name)
        print(f"{recipe.slug}\t{recipe.version}\t{recipe.name}")
    return 0


def _adapter(root, recipe):
    file = root / "apps" / recipe.slug / "adapter.py"
    if file.is_symlink():
        raise BridgeError("Linked app adapter refused.")
    if not file.is_file():
        return None
    return importlib.import_module(f"apps.{recipe.slug}.adapter")


def _doctor(root, slug, home):
    recipe = load_recipe(root, slug)
    session = Session(recipe, home)
    session._check(recipe.program, [], {})
    rt = session.runtime
    program = rt.drive.joinpath(*recipe.program.strip("/").split("/"))
    print(f"app: {recipe.slug} ({recipe.name}, version {recipe.version})")
    print(f"wrapper: {session.wrapper}")
    print(f"launcher: {rt.launcher}")
    print(f"program: {program}")
    print(f"state: {'running' if session.active() else 'idle'}")
    adapter = _adapter(root, recipe)
    if adapter and hasattr(adapter, "doctor"):
        for line in adapter.doctor(home):
            print(line)
    return 0


def main(argv=None, root=Path(__file__).resolve().parents[1], home=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = Path(root)
    try:
        home = Path(home) if home is not None else Path.home()
        if argv in (["-h"], ["--help"], ["help"]):
            print(USAGE)
            return 0
        if argv == ["list"]:
            return _list(root)
        if argv[:1] == ["doctor"] and len(argv) == 2:
            return _doctor(root, argv[1], home)
        if not argv or argv[0] in ("doctor", "list", "help"):
            print(USAGE, file=sys.stderr)
            return 2
        recipe = load_recipe(root, argv[0])
        adapter = _adapter(root, recipe)
        if not adapter:
            raise BridgeError(f"{recipe.slug} provides a recipe only. Try ./wmb doctor {recipe.slug}.")
        return int(adapter.main(argv[1:], home) or 0)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else int(exc.code is not None)
    except (BridgeError, OSError, ImportError, RuntimeError) as exc:
        print(f"wmb: {exc}", file=sys.stderr)
        return 1
