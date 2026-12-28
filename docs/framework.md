# Framework

A recipe supplies the application identity, target Windows program and paths. An adapter supplies the operations and success criteria. Python runs on macOS. A Sikarugir launcher starts an isolated Wine prefix, the folder containing the virtual Windows C drive and registry. Rosetta translates Intel Mac code on Apple silicon. The Windows application still runs its own executable and requires its normal licensing.

## From command to result

1. [CLI](../framework/cli.py) lists recipes without importing adapters. Selecting a slug loads its validated [recipe](../framework/recipe.py). Only that app's adapter is imported for its commands or extra diagnostics.
2. [Provisioning](../framework/provision.py) checks pinned upstream archives, prepares a fresh sibling wrapper, starts Wine and verifies real Windows system files before placing it in the user's Applications folder. The pinned build currently targets the 64-bit Windows command interpreter.
3. [Session](../framework/session.py) checks the wrapper identity and program, rejects unexpected links, checks for active processes, locks launch configuration and writes private logs. [Sikarugir](../framework/sikarugir.py) backs up the old property list before changing a launch target.
4. [Batch](../framework/batch.py) runs fixed, reviewed Windows commands in a unique working directory. Check both the macOS launcher and the status written by the Windows command. Avoid interpolating user-controlled paths into Windows commands. Use files for values and verify the resulting data.
5. The [Amesim adapter](../apps/amesim/adapter.py) delegates to its [runtime](../apps/amesim/runtime.py) and [setup](../apps/amesim/setup.py). It handles the vendor installer, license input, Models directory and toolchain. [Validation](../apps/amesim/validation.py) checks a physical result. [Comparison](../apps/amesim/compare.py) applies externally chosen absolute and relative tolerances.

## Other reusable components

| Module | Contract |
|---|---|
| [Archive](../framework/archive.py) | Scan ZIP member paths and collisions, check space, extract to a fresh destination and validate CRCs. Verify the source hash separately. |
| [Host](../framework/host.py) and [dispatcher](../framework/dispatch.c) | Give selected Windows processes a distinct Mac identity. Preserve the original Wine loader and fail on an unrecognized hash. |
| [Core](../framework/core.py) | Atomic writes, process detection and common errors. |
| [Frames](../framework/frames.py) | Summarize process-specific Metal display intervals for a workload that needs rendering measurements. |
| [Standalone Wine experiments](../framework/wine.py) | Separate low-level prefix utilities. This path did not boot the tested engine reliably. Use the Sikarugir path for the validated pilot. |

## Storage and recovery

| Location | Contents |
|---|---|
| apps/SLUG | Source, recipe, tests and reviewed evidence. Local until selected. |
| ~/Applications/Sikarugir/ | One wrapper per product and release. Contains the installed C drive. |
| ~/Library/Application Support/WindowsToMacBridge/ | Per-user models, diagnostics, settings, backups and setup checkpoints. |
| ~/Applications/ | Finder launcher. Keep the corresponding wrapper as well. |

A prefix separates settings. It is not a security sandbox. Windows software can access host files and the network. Only use trusted media. Back up model files independently of the wrapper. Keep temporary jobs, raw data and private addresses off Git.

If an operation fails, close its clients normally. Preserve logs and the last working setup. Check for an outstanding license before retrying. Never substitute a loader, change a global Wine setting or overwrite a model to make a check pass.
