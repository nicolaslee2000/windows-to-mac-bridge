# Add a Windows application

**Start locally.** Every folder under apps is ignored unless explicitly selected. Keep the recipe, fixes, tests and observations for a new app together. Place generated builds under dist and private notes under local. See [sharing](sharing.md) only after a deliberate decision to publish.

## 1. Identify a useful test

Record exact versions, architecture, approved source, license, Mac model, OS, required drivers, modules, VPN, network shares and important integrations. Agree on a small non-confidential example, expected output and rollback. Check for existing solutions before writing a new adapter.

Use one wrapper and one data directory per application and major release. A Wine prefix isolates registry and configuration changes while still allowing access to Mac files. Use expendable copies of user input and test with approved software.

## 2. Add a recipe

Create `apps/demo/recipe.json` with the following shape. Replace every example value. Inspect the actual bundle identifier, program path and process names on the target Mac.

~~~json
{
  "slug": "demo",
  "name": "Demo",
  "version": "1.0",
  "wrapper": "Demo Bridge.app",
  "identifier_prefix": "com.sikarugir.DemoBridge",
  "data_dir": "WindowsToMacBridge/demo-1",
  "program": "/windows/system32/cmd.exe",
  "roles": {"cmd.exe": "shell", "demo.exe": "editor"}
}
~~~

Use a lowercase slug with optional internal hyphens, matching the folder. The wrapper lives under ~/Applications/Sikarugir. The data directory is relative to ~/Library/Application Support. The Windows program path is relative to C drive with a leading slash. Include child processes that can keep the session alive. The [recipe validator](../framework/recipe.py) checks types, keys, paths and executable names.

Run ./wmb list and ./wmb doctor demo. The first command works before installation. The second requires a matching, initialized wrapper and target executable. These checks do not start a client or check out a license.

## 3. Add commands without editing the shared CLI

Provide an empty __init__.py and an adapter.py. Implement main(argv, home) returning an exit code, plus an optional doctor(home) yielding redacted read-only diagnostic lines. The CLI imports the selected adapter only. Use the [Amesim adapter](../apps/amesim/adapter.py) as a small example.

~~~python
from pathlib import Path
from framework.recipe import load_recipe
from framework.session import Session

RECIPE = load_recipe(Path(__file__).resolve().parents[2], "demo")

def doctor(home):
    yield "Demo configuration present" if RECIPE.runtime(home).data.is_dir() else "First setup pending"

def main(argv, home):
    if argv == ["--help"]:
        print("Usage: wmb demo check")
        return 0
    if argv != ["check"]:
        return 2
    session = Session(RECIPE, home)
    session.idle()
    return 0
~~~

This minimal command only checks for active processes. Implement a real offline probe next. Use [Session.run](../framework/session.py) for a direct Windows executable or [run_batch](../framework/batch.py) for a cmd.exe recipe. Use only reviewed commands. Let the user handle logins and agreements. Preserve the exact app version, tested runtime and previously working configuration.

## 4. Validate and document

Run a small real workload, save and reopen it, compare against an independent reference, then exit. Check license return separately. Note what is untested. For simulations, document units, solver settings, time grid and acceptance tolerances. For interactive programs, include input, display behavior and responsiveness.

Add tests alongside the adapter. Run python3 -m unittest discover -q from the root. A fresh clone should still pass without credentials, software or license seats. The [project skill](../.agents/skills/windows-mac-bridge/SKILL.md) gives a repeatable procedure for agent-assisted work.
